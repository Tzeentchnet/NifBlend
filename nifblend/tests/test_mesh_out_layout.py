"""SSE export layout checks against raw bytes, not the generated reader."""

from __future__ import annotations

import io
import struct

import numpy as np
import pytest

from nifblend.bridge.mesh_in import MeshData
from nifblend.bridge.mesh_out import mesh_data_to_bstrishape
from nifblend.format.base import ReadContext
from nifblend.format.versions import pack_version


def _mesh() -> MeshData:
    return MeshData(
        name="Layout",
        positions=np.array([[70000.25, -2.125, 3], [4, 5, 6], [7, 8, 9]], dtype=np.float32),
        triangles=np.array([[0, 1, 2]], dtype=np.uint32),
    )


def _context(attributes: int = 0) -> ReadContext:
    return ReadContext(
        version=pack_version(20, 2, 0, 7), user_version=12, bs_version=100, args=[attributes]
    )


@pytest.mark.parametrize("full_precision", [False, True])
@pytest.mark.parametrize("options", range(32))
def test_sse_record_bytes_and_descriptor_offsets(options, full_precision):
    data = _mesh()
    if options & 1:
        data.uv = np.tile([0.25, 0.75], (3, 1)).astype(np.float32)
    if options & 2:
        data.normals = np.tile([0, 0, 1], (3, 1)).astype(np.float32)
    if options & 4:
        data.tangents = np.tile([1, 0, 0], (3, 1)).astype(np.float32)
    if options & 8:
        data.vertex_colors = np.tile([1, 0, 0.5, 1], (3, 1)).astype(np.float32)
    if options & 16:
        data.bone_weights = np.tile([0.5, 0.25, 0.125, 0.125], (3, 1)).astype(np.float32)
        data.bone_indices = np.tile([0, 1, 254, 255], (3, 1)).astype(np.uint8)
    data.bitangents = np.tile([0.5, 1, 0], (3, 1)).astype(np.float32)
    shape = mesh_data_to_bstrishape(data, full_precision=full_precision)
    descriptor = shape.vertex_desc
    attributes = 0x001 | (0x400 if full_precision else 0)
    has_tangents = bool(options & 2 and options & 4)
    fourth_component = struct.pack("<f", 0.5) if has_tangents else bytes(4)
    expected_record = struct.pack("<3f", *data.positions[0]) + fourth_component
    expected_offsets = 0
    for enabled, flag, field_name, shift, encoded in (
        (options & 1, 0x002, "uv1_offset", 8, struct.pack("<2e", 0.25, 0.75)),
        (options & 2, 0x008, "normal_offset", 16, bytes([128, 128, 255, 255])),
        (has_tangents, 0x010, "tangent_offset", 20, bytes([255, 128, 128, 128])),
        (options & 8, 0x020, "color_offset", 24, bytes([255, 0, 128, 255])),
        (
            options & 16,
            0x040,
            "skinning_data_offset",
            28,
            struct.pack("<4e4B", 0.5, 0.25, 0.125, 0.125, 0, 1, 254, 255),
        ),
    ):
        offset_words = len(expected_record) // 4 if enabled else 0
        assert getattr(descriptor, field_name) == offset_words
        expected_offsets |= offset_words << shift
        if enabled:
            attributes |= flag
            expected_record += encoded

    stride = len(expected_record)
    assert int(descriptor) == (attributes << 44) | expected_offsets | (stride // 4)
    assert shape.data_size == stride * 3 + 6
    expected_payload = b"".join(
        struct.pack("<3f", *position) + expected_record[12:] for position in data.positions
    ) + struct.pack("<3H", 0, 1, 2)
    payload_stream = io.BytesIO()
    context = _context(attributes)
    for record in shape.vertex_data:
        record.write(payload_stream, context)
    for triangle in shape.triangles:
        triangle.write(payload_stream, context)
    assert payload_stream.getvalue() == expected_payload
    block_stream = io.BytesIO()
    shape.write(block_stream, _context())
    encoded_block = block_stream.getvalue()
    assert encoded_block[-shape.data_size - 4 : -4] == expected_payload
    assert encoded_block[-shape.data_size - 12 : -shape.data_size - 4] == struct.pack(
        "<HHI", 1, 3, len(expected_payload)
    )
    assert encoded_block[-4:] == bytes(4)


@pytest.mark.parametrize("vertex_count", [0, 1])
def test_sse_empty_and_vertex_only_payloads(vertex_count):
    data = MeshData(
        name="Empty",
        positions=np.zeros((vertex_count, 3), dtype=np.float32),
        triangles=np.empty((0, 3), dtype=np.uint32),
    )
    shape = mesh_data_to_bstrishape(data)
    assert shape.vertex_desc.vertex_data_size == 4
    assert shape.data_size == vertex_count * 16
    stream = io.BytesIO()
    shape.write(stream, _context())
    assert stream.getvalue()[-shape.data_size - 12 :] == (
        struct.pack("<HHI", 0, vertex_count, shape.data_size) + bytes(shape.data_size + 4)
    )


@pytest.mark.parametrize("field_name", ["positions", "triangles"])
@pytest.mark.parametrize("count", [65535, 65536])
def test_sse_count_boundaries(field_name, count):
    data = _mesh()
    dtype = np.float32 if field_name == "positions" else np.uint32
    setattr(data, field_name, np.zeros((count, 3), dtype=dtype))
    if count > 65535:
        with pytest.raises(ValueError, match=f"65535 {field_name}"):
            mesh_data_to_bstrishape(data)
    else:
        shape = mesh_data_to_bstrishape(data)
        stream = io.BytesIO()
        shape.write(stream, _context())
        assert shape.num_vertices == len(data.positions)
        assert shape.num_triangles == len(data.triangles)
        assert shape.data_size == len(data.positions) * 16 + len(data.triangles) * 6


@pytest.mark.parametrize(
    ("field_name", "dimensions"),
    [
        ("positions", (3, 2)),
        ("triangles", (1, 4)),
        ("normals", (2, 3)),
        ("tangents", (3, 2)),
        ("bitangents", (4, 3)),
        ("uv", (3, 3)),
        ("vertex_colors", (3, 3)),
        ("bone_weights", (3, 3)),
        ("bone_weights", (3, 5)),
        ("bone_indices", (3, 2)),
    ],
)
def test_sse_rejects_mismatched_arrays(field_name, dimensions):
    data = _mesh()
    setattr(data, field_name, np.zeros(dimensions, dtype=np.float32))
    with pytest.raises(ValueError, match=field_name):
        mesh_data_to_bstrishape(data)


@pytest.mark.parametrize("indices", [[[-1, 1, 2]], [[0, 1, 3]], [[0.5, 1, 2]]])
def test_sse_rejects_invalid_triangle_indices(indices):
    data = _mesh()
    data.triangles = np.array(indices)
    with pytest.raises(ValueError, match="Triangle indices"):
        mesh_data_to_bstrishape(data)


@pytest.mark.parametrize("indices", [[-1, 0, 0, 0], [256, 0, 0, 0], [0.5, 0, 0, 0]])
def test_sse_rejects_invalid_bone_indices(indices):
    data = _mesh()
    data.bone_indices = np.tile(indices, (3, 1))
    with pytest.raises(ValueError, match="Bone indices"):
        mesh_data_to_bstrishape(data)


@pytest.mark.parametrize("field_name", ["bone_weights", "bone_indices"])
def test_sse_missing_skin_counterpart_keeps_fixed_record_size(field_name):
    data = _mesh()
    dtype = np.float32 if field_name == "bone_weights" else np.uint8
    setattr(data, field_name, np.zeros((3, 4), dtype=dtype))
    shape = mesh_data_to_bstrishape(data)
    stream = io.BytesIO()
    shape.vertex_data[0].write(stream, _context(shape.vertex_desc.vertex_attributes))
    assert len(stream.getvalue()) == 28
    assert stream.getvalue()[16:] == bytes(12)
    assert shape.vertex_desc.skinning_data_offset == 4
    assert shape.data_size == 3 * 28 + 6
