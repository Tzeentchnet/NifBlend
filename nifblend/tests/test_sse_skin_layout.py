"""SSE partition byte contracts and shared-buffer decoding."""

from __future__ import annotations

import io
import struct
from dataclasses import fields
from types import SimpleNamespace

import numpy as np
import pytest

from nifblend.bridge.armature_out import (
    BoneLimits,
    build_skin_partitions,
    build_sse_skin_partition,
    skin_partitions_to_block,
)
from nifblend.bridge.mesh_in import MeshData, bstrishape_geometry_source, bstrishape_to_mesh_data
from nifblend.bridge.mesh_out import mesh_data_to_bstrishape
from nifblend.bridge.skin_in import SkinData
from nifblend.format.base import ReadContext
from nifblend.format.generated.blocks import (
    BSDismemberSkinInstance,
    BSDynamicTriShape,
    BSTriShape,
    NiSkinInstance,
    NiSkinPartition,
)
from nifblend.format.generated.structs import Vector4
from nifblend.format.versions import pack_version


def _context(bs_version=100):
    return ReadContext(version=pack_version(20, 2, 0, 7), user_version=12, bs_version=bs_version)


def _fixture():
    indices = np.array([[7, 0, 0, 0], [0, 0, 0, 0], [3, 7, 0, 0], [3, 0, 0, 0]], dtype=np.uint8)
    weights = np.array(
        [[1, 0, 0, 0], [1, 0, 0, 0], [0.75, 0.25, 0, 0], [1, 0, 0, 0]], dtype=np.float32
    )
    data = MeshData(
        name="Partition",
        positions=np.array([[0, 0, 0], [5, 5, 5], [1, 0, 0], [0, 1, 0]], dtype=np.float32),
        triangles=np.array([[0, 2, 3]], dtype=np.uint32),
        bone_indices=indices,
        bone_weights=weights,
    )
    vertex_rows, weight_slots = np.nonzero(weights)
    skin = SkinData(
        bone_names=[f"Bone{index}" for index in range(8)],
        vertex_indices=vertex_rows.astype(np.uint32),
        bone_indices=indices[vertex_rows, weight_slots].astype(np.uint32),
        weights=weights[vertex_rows, weight_slots],
    )
    return skin, data, mesh_data_to_bstrishape(data, full_precision=True)


def test_sse_partition_raw_bytes_use_global_triangles_and_local_bone_indices():
    skin, data, shape = _fixture()
    partition = build_sse_skin_partition(skin, shape)
    descriptor = (0x441 << 44) | (4 << 28) | 7
    vertex_bytes = b"".join(
        struct.pack("<3fI4e4B", *position, 0, *weights, *indices)
        for position, weights, indices in zip(
            data.positions, data.bone_weights, data.bone_indices, strict=True
        )
    )
    expected = (
        struct.pack("<IIIQ", 1, 112, 28, descriptor)
        + vertex_bytes
        + struct.pack("<5H", 3, 1, 2, 0, 4)
        + struct.pack("<2H", 3, 7)
        + b"\x01"
        + struct.pack("<3H", 0, 2, 3)
        + b"\x01"
        + struct.pack("<12f", 1, 0, 0, 0, 0.75, 0.25, 0, 0, 1, 0, 0, 0)
        + b"\x01"
        + struct.pack("<3H", 0, 2, 3)
        + b"\x01"
        + struct.pack("<12B", 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0)
        + b"\x00\x00"
        + struct.pack("<Q3H", descriptor, 0, 2, 3)
    )
    stream = io.BytesIO()
    partition.write(stream, _context())
    assert stream.getvalue() == expected
    source = io.BytesIO(expected + b"trailer")
    decoded = NiSkinPartition.read(source, _context())
    assert source.read() == b"trailer"
    assert decoded.data_size == 112
    assert decoded.partitions[0].bone_indices == [[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 0, 0]]
    np.testing.assert_allclose(decoded.partitions[0].vertex_weights, data.bone_weights[[0, 2, 3]])


@pytest.mark.parametrize("instance_type", [NiSkinInstance, BSDismemberSkinInstance])
def test_sse_split_partitions_reference_one_shared_buffer(instance_type):
    vertex_count = 81
    bone_indices = np.zeros((vertex_count, 4), dtype=np.uint8)
    bone_indices[:, 0] = np.arange(vertex_count)
    weights = np.zeros((vertex_count, 4), dtype=np.float32)
    weights[:, 0] = 1
    data = MeshData(
        name="Split",
        positions=np.arange(vertex_count * 3, dtype=np.float32).reshape(-1, 3),
        triangles=np.arange(vertex_count, dtype=np.uint32).reshape(-1, 3),
        bone_indices=bone_indices,
        bone_weights=weights,
    )
    skin = SkinData(
        bone_names=[f"Bone{index}" for index in range(vertex_count)],
        vertex_indices=np.arange(vertex_count, dtype=np.uint32),
        bone_indices=np.arange(vertex_count, dtype=np.uint32),
        weights=np.ones(vertex_count, dtype=np.float32),
    )
    shape = mesh_data_to_bstrishape(data, full_precision=True)
    partition = build_sse_skin_partition(skin, shape)
    stream = io.BytesIO()
    partition.write(stream, _context())
    partition = NiSkinPartition.read(io.BytesIO(stream.getvalue()), _context())
    assert partition.num_partitions == 2
    assert partition.data_size == vertex_count * 28
    assert len(partition.vertex_data) == vertex_count
    for part in partition.partitions:
        assert part.num_bones <= 80
        assert part.num_weights_per_vertex == 4
        np.testing.assert_array_equal(
            np.asarray(part.bones)[np.asarray(part.bone_indices)[:, 0]], part.vertex_map
        )
        assert part.triangles == part.triangles_copy
    last_triangle = partition.partitions[-1].triangles[0]
    assert (last_triangle.v1, last_triangle.v2, last_triangle.v3) == (78, 79, 80)
    shape.skin = 0
    shape.num_vertices = shape.num_triangles = shape.data_size = 0
    shape.vertex_data = []
    shape.triangles = []
    table = SimpleNamespace(ctx=_context(), blocks=[instance_type(skin_partition=1), partition])
    restored = bstrishape_to_mesh_data(shape, table, name="Split")
    np.testing.assert_array_equal(restored.positions, data.positions)
    np.testing.assert_array_equal(restored.triangles, data.triangles)
    np.testing.assert_array_equal(restored.bone_indices, data.bone_indices)
    np.testing.assert_array_equal(restored.bone_weights, data.bone_weights)


@pytest.mark.parametrize("partitioned", [False, True])
def test_dynamic_shape_uses_separate_positions_and_bitangent_x(partitioned):
    skin, data, base_shape = _fixture()
    shape = BSDynamicTriShape(
        **{field.name: getattr(base_shape, field.name) for field in fields(base_shape)}
    )
    dynamic_positions = data.positions + np.array([10, 20, 30], dtype=np.float32)
    dynamic_bitangent_x = np.array([0.25, 0.5, 0.75, 1], dtype=np.float32)
    shape.vertices = [
        Vector4(*position, bitangent_x)
        for position, bitangent_x in zip(dynamic_positions, dynamic_bitangent_x, strict=True)
    ]
    shape.dynamic_data_size = len(shape.vertices) * 16
    source = shape
    table = None
    if partitioned:
        source = build_sse_skin_partition(skin, base_shape)
        shape.skin = 0
        shape.num_triangles = shape.data_size = 0
        shape.vertex_data = []
        shape.triangles = []
        table = SimpleNamespace(
            ctx=_context(), blocks=[BSDismemberSkinInstance(skin_partition=1), source]
        )
    source.vertex_desc.vertex_attributes |= 0x18
    restored = bstrishape_to_mesh_data(shape, table, name="Dynamic")
    np.testing.assert_array_equal(restored.positions, dynamic_positions)
    np.testing.assert_array_equal(restored.bitangents[:, 0], dynamic_bitangent_x)
    np.testing.assert_array_equal(restored.triangles, data.triangles)
    np.testing.assert_array_equal(restored.bone_weights, data.bone_weights)
    np.testing.assert_array_equal(restored.bone_indices, data.bone_indices)
    np.testing.assert_array_equal(
        [(vertex.vertex.x, vertex.vertex.y, vertex.vertex.z) for vertex in source.vertex_data],
        data.positions,
    )
    assert all(vertex.bitangent_x == 0 for vertex in source.vertex_data)


@pytest.mark.parametrize("vertex_count, data_size", [(0, 0), (3, 48), (5, 80), (4, 63)])
def test_dynamic_shape_rejects_inconsistent_vertex_arrays(vertex_count, data_size):
    _, _, base_shape = _fixture()
    shape = BSDynamicTriShape(
        **{field.name: getattr(base_shape, field.name) for field in fields(base_shape)}
    )
    shape.vertices = [Vector4() for _ in range(vertex_count)]
    shape.dynamic_data_size = data_size
    with pytest.raises(ValueError, match="dynamic vertex"):
        bstrishape_to_mesh_data(shape, name="Invalid")


def test_classic_partition_wrapper_serializes_weight_rows():
    skin, data, _ = _fixture()
    parts = build_skin_partitions(
        skin,
        data.triangles,
        len(data.positions),
        limits=BoneLimits(max_bones_per_partition=80, max_weights_per_vertex=4),
    )
    block = skin_partitions_to_block(parts, num_weights_per_vertex=4)
    stream = io.BytesIO()
    block.write(stream, _context(83))
    stream.seek(0)
    decoded = NiSkinPartition.read(stream, _context(83))
    np.testing.assert_allclose(decoded.partitions[0].vertex_weights, parts[0].vertex_weights)
    np.testing.assert_array_equal(decoded.partitions[0].bone_indices, parts[0].bone_indices)
    assert stream.read() == b""


def test_sse_partition_rejects_unset_precision_flag():
    skin, data, _ = _fixture()
    with pytest.raises(ValueError, match="full-precision"):
        build_sse_skin_partition(skin, mesh_data_to_bstrishape(data))


@pytest.mark.parametrize("bad_reference", [-1, 0xFFFFFFFF, 2])
def test_sse_partition_resolution_rejects_missing_partition(bad_reference):
    shape = BSTriShape(skin=0)
    table = SimpleNamespace(ctx=_context(), blocks=[NiSkinInstance(skin_partition=bad_reference)])
    with pytest.raises(ValueError, match="skin partition"):
        bstrishape_geometry_source(shape, table)


@pytest.mark.parametrize("bs_version", [83, 130])
def test_partition_resolution_leaves_other_versions_unchanged(bs_version):
    shape = BSTriShape(skin=0)
    table = SimpleNamespace(ctx=_context(bs_version), blocks=[])
    assert bstrishape_geometry_source(shape, table) is shape
