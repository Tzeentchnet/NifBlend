"""Batch and cell imports must select the same visible geometry as single import."""

from dataclasses import fields
from types import SimpleNamespace

import numpy as np
import pytest

from nifblend.bridge.mesh_in import MeshData
from nifblend.bridge.mesh_out import mesh_data_to_bstrishape
from nifblend.format.base import ReadContext
from nifblend.format.generated.blocks import (
    BSDynamicTriShape,
    BSSubIndexTriShape,
    BSTriShape,
    NiNode,
    NiTriShape,
    NiTriShapeData,
    RootCollisionNode,
)
from nifblend.format.generated.structs import (
    BSStreamHeader,
    ExportString,
    Footer,
    Header,
    Matrix33,
    NiBound,
    SizedString,
    Triangle,
    Vector3,
    Vector4,
    string,
)
from nifblend.io.block_table import BlockTable, write_nif
from nifblend.ops import import_batch


@pytest.mark.parametrize("shape_type", [BSTriShape, BSDynamicTriShape])
def test_batch_dispatches_packed_shape_to_geometry_decoder(monkeypatch, shape_type):
    shape = shape_type()
    table = object()
    decoded = object()

    def decode(source, source_table):
        assert source is shape
        assert source_table is table
        return decoded

    monkeypatch.setattr(import_batch, "bstrishape_to_mesh_data", decode)
    assert import_batch._decode_block(shape, table) is decoded


@pytest.mark.parametrize("include_visible", [False, True])
def test_batch_excludes_collision_children_but_not_shared_geometry(
    monkeypatch, tmp_path, include_visible
):
    source = tmp_path / "collision.nif"
    source.write_bytes(b"")
    visible = NiTriShape(data=3)
    collision = NiTriShape(data=3)
    collision_root = RootCollisionNode(children=[2, -1, 0xFFFFFFFF, 99, 0])
    table = SimpleNamespace(
        blocks=[collision_root, visible, collision, object()], footer=Footer(roots=[])
    )
    if not include_visible:
        collision_root.children.append(1)
    monkeypatch.setattr(import_batch, "read_nif", lambda _: table)
    seen = []

    def decode(block, source_table):
        assert source_table is table
        seen.append(block)
        return block if isinstance(block, NiTriShape) else None

    monkeypatch.setattr(import_batch, "_decode_block", decode)
    result = import_batch.parse_and_decode(source)
    assert result.error is None
    assert all(block is not collision for block in seen)
    assert any(block is table.blocks[3] for block in seen)
    assert len(result.meshes) == int(include_visible)
    if include_visible:
        assert result.meshes[0] is visible
    assert any("collision" in reason.lower() for reason in result.skipped)


def _packed_shape(shape_type):
    mesh = MeshData(
        name="Packed",
        positions=np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0]], dtype=np.float32),
        triangles=np.array([[0, 1, 2]], dtype=np.uint32),
        normals=np.array([[0, 0, 1]] * 3, dtype=np.float32),
        tangents=np.array([[1, 0, 0]] * 3, dtype=np.float32),
        bitangents=np.array([[0, 1, 0]] * 3, dtype=np.float32),
        uv=np.array([[0.25, 0.25], [0.75, 0.25], [0.25, 0.75]], dtype=np.float32),
    )
    original = mesh_data_to_bstrishape(mesh, full_precision=True)
    shape = shape_type(**{field.name: getattr(original, field.name) for field in fields(original)})
    shape.name = string(index=0xFFFFFFFF)
    if shape_type is BSDynamicTriShape:
        mesh.positions += np.array([25, -10, 7], dtype=np.float32)
        mesh.bitangents[:, 0] = (0.25, -0.5, 0.75)
        shape.vertices = [
            Vector4(*position, bitangent[0])
            for position, bitangent in zip(mesh.positions, mesh.bitangents, strict=True)
        ]
        shape.dynamic_data_size = 16 * len(shape.vertices)
    empty = ExportString(length=0, value=[])
    table = BlockTable(
        header=Header(
            version=0x14020007,
            endian_type=1,
            user_version=12,
            bs_header=BSStreamHeader(
                bs_version=100, author=empty, process_script=empty, export_script=empty
            ),
        ),
        blocks=[shape],
        footer=Footer(num_roots=1, roots=[0]),
        ctx=ReadContext(version=0x14020007, user_version=12, bs_version=100),
    )
    return table, mesh


@pytest.mark.parametrize("shape_type", [BSTriShape, BSSubIndexTriShape, BSDynamicTriShape])
def test_batch_serialized_packed_geometry_preserves_arrays(tmp_path, shape_type):
    table, expected = _packed_shape(shape_type)
    path = tmp_path / "packed.nif"
    with path.open("wb") as stream:
        write_nif(stream, table)
    result = import_batch.parse_and_decode_many([path], max_workers=2)[0]
    assert result.error is None
    assert result.skipped == []
    assert len(result.meshes) == 1
    actual = result.meshes[0]
    for attr in ("positions", "triangles", "uv"):
        np.testing.assert_array_equal(getattr(actual, attr), getattr(expected, attr))
    np.testing.assert_allclose(actual.normals, expected.normals, atol=1 / 127, rtol=0)
    if shape_type is BSDynamicTriShape:
        np.testing.assert_array_equal(actual.bitangents[:, 0], expected.bitangents[:, 0])


@pytest.mark.parametrize("invalid_field", ["dynamic_data_size", "num_vertices", "vertices"])
def test_batch_reports_invalid_dynamic_data_without_importing_it(
    tmp_path, monkeypatch, invalid_field
):
    table, _ = _packed_shape(BSDynamicTriShape)
    shape = table.blocks[0]
    if invalid_field == "vertices":
        shape.vertices.pop()
    else:
        setattr(shape, invalid_field, getattr(shape, invalid_field) + 1)
    valid_table, expected = _packed_shape(BSTriShape)
    table.blocks.extend(valid_table.blocks)
    path = tmp_path / "invalid_dynamic.nif"
    path.write_bytes(b"")
    monkeypatch.setattr(import_batch, "read_nif", lambda _: table)
    result = import_batch.parse_and_decode(path)
    assert result.error is None
    assert len(result.meshes) == 1
    np.testing.assert_array_equal(result.meshes[0].positions, expected.positions)
    assert len(result.skipped) == 1
    assert "BSDynamicTriShape (decode failed: Inconsistent dynamic" in result.skipped[0]


@pytest.mark.parametrize("shape_type", [BSTriShape, BSSubIndexTriShape, BSDynamicTriShape])
@pytest.mark.parametrize("rooted", [False, True])
def test_batch_preserves_source_world_transforms(tmp_path, shape_type, rooted):
    table, expected = _packed_shape(shape_type)
    shape = table.blocks[0]
    shape.translation = Vector3(3, 4, 5)
    shape.rotation = Matrix33(m11=1, m23=-1, m32=1)
    shape.scale = 0.5
    table.blocks.insert(
        0,
        NiNode(
            name=string(index=0xFFFFFFFF),
            translation=Vector3(10, 20, 30),
            rotation=Matrix33(m12=-1, m21=1, m33=1),
            scale=2,
            num_children=int(rooted),
            children=[1] if rooted else [],
        ),
    )
    source = tmp_path / "transformed.nif"
    with source.open("wb") as stream:
        write_nif(stream, table)
    result = import_batch.parse_and_decode(source)
    assert result.error is None
    assert len(result.meshes) == 1
    np.testing.assert_array_equal(result.meshes[0].positions, expected.positions)
    np.testing.assert_array_equal(result.meshes[0].triangles, expected.triangles)
    if rooted:
        np.testing.assert_array_equal(
            result.world_transforms[0],
            [[0, 0, 1, 2], [1, 0, 0, 26], [0, 1, 0, 40], [0, 0, 0, 1]],
        )
    else:
        assert result.world_transforms == [None]


@pytest.mark.parametrize("collision_only", [False, True])
def test_batch_serialized_morrowind_collision_scope(tmp_path, collision_only):
    def node_fields(name):
        payload = name.encode("ascii")
        return dict(
            name=string(string=SizedString(length=len(payload), value=list(payload))),
            translation=Vector3(),
            rotation=Matrix33(m11=1, m22=1, m33=1),
            scale=1,
            velocity=Vector3(),
        )

    blocks = [
        NiNode(
            **node_fields("Scene"),
            num_children=1 if collision_only else 2,
            children=[1] if collision_only else [1, 5],
        ),
        RootCollisionNode(**node_fields("Collision"), num_children=1, children=[2]),
        NiNode(**node_fields("Nested"), num_children=1, children=[3]),
        NiTriShape(**node_fields("Hidden"), data=4, skin_instance=-1),
        NiTriShapeData(
            bounding_sphere=NiBound(center=Vector3(), radius=2),
            num_vertices=3,
            has_vertices=True,
            vertices=[Vector3(0, 0, 0), Vector3(1, 0, 0), Vector3(0, 1, 0)],
            num_triangles=1,
            num_triangle_points=3,
            has_triangles=True,
            triangles=[Triangle(0, 1, 2)],
        ),
    ]
    if not collision_only:
        blocks.append(NiTriShape(**node_fields("Visible"), data=4, skin_instance=-1))
    table = BlockTable(
        header=Header(version=0x04000002),
        blocks=blocks,
        footer=Footer(num_roots=1, roots=[0]),
        ctx=ReadContext(version=0x04000002),
    )
    path = tmp_path / "morrowind.nif"
    with path.open("wb") as stream:
        write_nif(stream, table)
    result = import_batch.parse_and_decode_many([path], max_workers=2)[0]
    assert result.error is None
    assert len(result.meshes) == (0 if collision_only else 1)
    assert sum("Morrowind collision subtree" in reason for reason in result.skipped) == 3
    if not collision_only:
        assert result.meshes[0].name == "Visible"
        np.testing.assert_array_equal(result.meshes[0].positions, [[0, 0, 0], [1, 0, 0], [0, 1, 0]])
        np.testing.assert_array_equal(result.meshes[0].triangles, [[0, 1, 2]])
