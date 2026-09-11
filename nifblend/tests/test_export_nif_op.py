"""Phase 5 -- ``ops/export_nif.py`` orchestration tests.

Regression coverage extends bare-geometry round-trips to the export
operator's transform, material and shared-armature orchestration:

* Object transform -> NIF translation/rotation/scale
  (``object_transform_to_shape_trs``), verified by round-tripping through
  the *import*-side decomposition (``armature_in.world_matrix_to_trs``)
  so the two directions are proven consistent with each other.
* Sparse ``SkinData`` -> dense per-vertex ``(N, 4)`` arrays
  (``_sparse_skin_to_dense``).
* Armature discovery (``_find_armature``).
* ``build_export_table``: rigid mesh (no material/armature), mesh with a
  material, and mesh with skin + shared armature (two meshes on one
  armature build it exactly once) -- each verified with a real
  ``write_nif`` -> ``read_nif`` byte round-trip.
"""

from __future__ import annotations

import math
import struct
from types import SimpleNamespace
from typing import Any

import numpy as np
import pytest

from nifblend.bridge.mesh_in import MeshData, bstrishape_to_mesh_data
from nifblend.bridge.skin_in import SkinData, bstrishape_skin_to_skin_data
from nifblend.format.generated.blocks import (
    BSLightingShaderProperty,
    BSTriShape,
    NiSkinInstance,
    NiSkinPartition,
    NiTriShape,
)
from nifblend.io import writer as writer_module
from nifblend.io.block_table import read_nif
from nifblend.ops import export_nif as export_nif_mod
from nifblend.ops.export_nif import (
    NIFBLEND_OT_export_nif,
    _euler_xyz_to_matrix3,
    _find_armature,
    _quaternion_to_matrix3,
    _sparse_skin_to_dense,
    build_export_table,
    object_transform_to_shape_trs,
)

# ---------------------------------------------------------------------------
# object_transform_to_shape_trs (round-tripped against the import-side
# decomposition so both directions are proven mutually consistent)
# ---------------------------------------------------------------------------


def test_object_transform_identity() -> None:
    obj = SimpleNamespace(
        location=(0.0, 0.0, 0.0),
        rotation_mode="XYZ",
        rotation_euler=(0.0, 0.0, 0.0),
        scale=(1.0, 1.0, 1.0),
    )
    translation, rotation, scale = object_transform_to_shape_trs(obj)
    assert (translation.x, translation.y, translation.z) == (0.0, 0.0, 0.0)
    assert scale == pytest.approx(1.0)
    assert rotation.m11 == pytest.approx(1.0)
    assert rotation.m22 == pytest.approx(1.0)
    assert rotation.m33 == pytest.approx(1.0)


def test_object_transform_round_trips_through_import_decomposition() -> None:
    from nifblend.bridge.armature_in import world_matrix_to_trs

    obj = SimpleNamespace(
        location=(1.0, 2.0, 3.0),
        rotation_mode="XYZ",
        rotation_euler=(0.3, -0.2, 0.6),
        scale=(2.0, 2.0, 2.0),
    )
    translation, rotation, scale = object_transform_to_shape_trs(obj)

    m = np.eye(4, dtype=np.float32)
    m[0, 0], m[0, 1], m[0, 2] = rotation.m11, rotation.m12, rotation.m13
    m[1, 0], m[1, 1], m[1, 2] = rotation.m21, rotation.m22, rotation.m23
    m[2, 0], m[2, 1], m[2, 2] = rotation.m31, rotation.m32, rotation.m33
    m[:3, :3] *= scale
    m[0, 3], m[1, 3], m[2, 3] = translation.x, translation.y, translation.z

    loc2, euler2, scale2 = world_matrix_to_trs(m)
    assert loc2 == pytest.approx((1.0, 2.0, 3.0))
    assert scale2 == pytest.approx(2.0)
    np.testing.assert_allclose(euler2, (0.3, -0.2, 0.6), atol=1e-4)


def test_object_transform_quaternion_mode() -> None:
    # 90-degree rotation about Z as a quaternion.
    half = math.pi / 4
    obj = SimpleNamespace(
        location=(0.0, 0.0, 0.0),
        rotation_mode="QUATERNION",
        rotation_quaternion=(math.cos(half), 0.0, 0.0, math.sin(half)),
        scale=(1.0, 1.0, 1.0),
    )
    _translation, rotation, _scale = object_transform_to_shape_trs(obj)
    expected = _euler_xyz_to_matrix3(0.0, 0.0, math.pi / 2)
    np.testing.assert_allclose(
        [
            [rotation.m11, rotation.m12, rotation.m13],
            [rotation.m21, rotation.m22, rotation.m23],
            [rotation.m31, rotation.m32, rotation.m33],
        ],
        expected,
        atol=1e-5,
    )


def test_object_transform_missing_attrs_default_to_identity() -> None:
    translation, rotation, scale = object_transform_to_shape_trs(SimpleNamespace())
    assert (translation.x, translation.y, translation.z) == (0.0, 0.0, 0.0)
    assert scale == pytest.approx(1.0)
    assert rotation.m11 == pytest.approx(1.0)


def test_quaternion_to_matrix3_identity() -> None:
    m = _quaternion_to_matrix3(1.0, 0.0, 0.0, 0.0)
    np.testing.assert_allclose(m, np.eye(3), atol=1e-8)


# ---------------------------------------------------------------------------
# _sparse_skin_to_dense
# ---------------------------------------------------------------------------


def test_sparse_skin_to_dense_basic() -> None:
    skin = SkinData(
        bone_names=["A", "B"],
        vertex_indices=np.array([0, 0, 1], dtype=np.uint32),
        bone_indices=np.array([0, 1, 0], dtype=np.uint32),
        weights=np.array([0.5, 0.5, 1.0], dtype=np.float32),
    )
    idx, wt = _sparse_skin_to_dense(skin, num_vertices=2)
    assert idx.shape == (2, 4)
    assert wt.shape == (2, 4)
    assert wt[0].sum() == pytest.approx(1.0)
    assert wt[1, 0] == pytest.approx(1.0)


def test_sparse_skin_to_dense_prunes_beyond_four_and_renormalises() -> None:
    skin = SkinData(
        bone_names=["A", "B", "C", "D", "E"],
        vertex_indices=np.zeros(5, dtype=np.uint32),
        bone_indices=np.array([0, 1, 2, 3, 4], dtype=np.uint32),
        weights=np.array([0.1, 0.5, 0.05, 0.3, 0.05], dtype=np.float32),
    )
    idx, wt = _sparse_skin_to_dense(skin, num_vertices=1)
    assert wt[0].sum() == pytest.approx(1.0)
    # The lowest two weights (0.05, 0.05) get pruned; bone 1 (0.5) survives.
    assert 1 in idx[0].tolist()


def test_sparse_skin_to_dense_empty_skin() -> None:
    idx, wt = _sparse_skin_to_dense(SkinData(), num_vertices=3)
    assert idx.shape == (3, 4)
    assert not wt.any()


# ---------------------------------------------------------------------------
# _find_armature
# ---------------------------------------------------------------------------


def test_find_armature_via_parent() -> None:
    rig = SimpleNamespace(type="ARMATURE")
    obj = SimpleNamespace(parent=rig, modifiers=[])
    assert _find_armature(obj) is rig


def test_find_armature_via_modifier() -> None:
    rig = SimpleNamespace(type="ARMATURE")
    obj = SimpleNamespace(parent=None, modifiers=[SimpleNamespace(type="ARMATURE", object=rig)])
    assert _find_armature(obj) is rig


def test_find_armature_none_when_absent() -> None:
    obj = SimpleNamespace(parent=None, modifiers=[])
    assert _find_armature(obj) is None


# ---------------------------------------------------------------------------
# build_export_table -- end-to-end fixtures
# ---------------------------------------------------------------------------


class _FakeMeshDataHolder:
    """Stand-in for ``bpy.types.Mesh``: carries a pre-built MeshData payload
    plus whatever else ``build_export_table`` reads off ``obj.data``
    directly (materials, per-vertex groups for skin harvesting)."""

    def __init__(
        self,
        payload: MeshData,
        *,
        materials: list[Any] | None = None,
        vertices: list[Any] | None = None,
    ) -> None:
        self.payload = payload
        self.materials = materials or []
        self.vertices = vertices or []


@pytest.fixture(autouse=True)
def _patch_mesh_data_from_blender(monkeypatch: pytest.MonkeyPatch) -> None:
    def _fake(data: Any, *, name: str | None = None) -> MeshData:
        if isinstance(data, _FakeMeshDataHolder):
            return data.payload
        raise AssertionError("expected a _FakeMeshDataHolder in tests")

    monkeypatch.setattr(export_nif_mod, "mesh_data_from_blender", _fake)


def _triangle_mesh_data(name: str) -> MeshData:
    return MeshData(
        name=name,
        positions=np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0]], dtype=np.float32),
        triangles=np.array([[0, 1, 2]], dtype=np.uint32),
    )


def _fake_object(
    name: str,
    *,
    materials: list[Any] | None = None,
    vertices: list[Any] | None = None,
    parent: Any = None,
    vertex_groups: list[Any] | None = None,
    location: tuple[float, float, float] = (0.0, 0.0, 0.0),
) -> SimpleNamespace:
    return SimpleNamespace(
        type="MESH",
        name=name,
        data=_FakeMeshDataHolder(_triangle_mesh_data(name), materials=materials, vertices=vertices),
        location=location,
        rotation_mode="XYZ",
        rotation_euler=(0.0, 0.0, 0.0),
        scale=(1.0, 1.0, 1.0),
        parent=parent,
        modifiers=[],
        vertex_groups=vertex_groups or [],
    )


def test_build_export_table_rigid_mesh_single_block() -> None:
    obj = _fake_object("Rock", location=(5.0, 0.0, 0.0))
    table = build_export_table([obj])
    assert len(table.blocks) == 1
    assert isinstance(table.blocks[0], NiTriShape) is False  # BSTriShape, not classic
    assert table.footer.roots == [0]


@pytest.mark.parametrize("existing", [False, True])
@pytest.mark.parametrize("phase", ["build", "serialize", "replace"])
def test_execute_nif_failure_preserves_destination(tmp_path, monkeypatch, existing, phase):
    path = tmp_path / "out.nif"
    context = SimpleNamespace(selected_objects=[_fake_object("Rock")])
    operator = NIFBLEND_OT_export_nif()
    operator.filepath = str(path)
    reports = []
    operator.report = lambda level, message: reports.append((level, message))
    if existing:
        assert operator.execute(context) == {"FINISHED"}
    original = path.read_bytes() if existing else None
    reports.clear()

    def fail_build(*args, **kwargs):
        raise ValueError("injected build failure")

    def fail_serialization(stream, table):
        stream.write(b"partial output")
        raise struct.error("injected serialization failure")

    def fail_replace(*args):
        raise OSError("injected replacement failure")

    if phase == "build":
        monkeypatch.setattr(export_nif_mod, "build_export_table", fail_build)
    elif phase == "serialize":
        monkeypatch.setattr(export_nif_mod, "write_nif", fail_serialization)
    else:
        monkeypatch.setattr(writer_module.os, "replace", fail_replace)
    assert operator.execute(context) == {"CANCELLED"}
    assert any(level == {"ERROR"} and "injected" in message for level, message in reports)
    assert (path.read_bytes() if path.exists() else None) == original
    assert list(tmp_path.iterdir()) == ([path] if existing else [])


def test_build_export_table_non_mesh_objects_are_skipped() -> None:
    not_mesh = SimpleNamespace(type="EMPTY", name="Helper")
    obj = _fake_object("Rock")
    table = build_export_table([not_mesh, obj])
    assert len(table.blocks) == 1


def test_build_export_table_writes_and_rereads_transform(tmp_path: Any) -> None:
    import io

    from nifblend.io.block_table import write_nif

    obj = _fake_object("Rock", location=(5.0, 2.0, 1.0))
    table = build_export_table([obj])
    sink = io.BytesIO()
    write_nif(sink, table)
    parsed = read_nif(io.BytesIO(sink.getvalue()))
    shape = parsed.blocks[0]
    assert shape.translation.x == pytest.approx(5.0)
    assert shape.translation.y == pytest.approx(2.0)
    assert shape.translation.z == pytest.approx(1.0)


def test_build_export_table_with_material_sets_shader_property() -> None:
    mat = SimpleNamespace(name="Mat", use_nodes=False, blend_method="OPAQUE")
    obj = _fake_object("Rock", materials=[mat])
    table = build_export_table([obj])
    assert len(table.blocks) == 2  # shader property + shape
    shape = table.blocks[-1]
    assert shape.shader_property == 0
    assert isinstance(table.blocks[0], BSLightingShaderProperty)


class _FakeBone:
    def __init__(self, name: str, parent: Any = None) -> None:
        self.name = name
        self.parent = parent
        self.children: list[_FakeBone] = []
        self.nifblend = SimpleNamespace(
            has_bind_matrix=True,
            bind_matrix=tuple(np.eye(4, dtype=np.float32).reshape(-1).tolist()),
        )


class _FakeVertex:
    def __init__(self, index: int, groups: list[SimpleNamespace]) -> None:
        self.index = index
        self.groups = groups


def _fake_armature(name: str, bone_names: list[str]) -> SimpleNamespace:
    bones = [_FakeBone(bone_names[0])]
    for n in bone_names[1:]:
        bones.append(_FakeBone(n, parent=bones[0]))
        bones[0].children.append(bones[-1])
    return SimpleNamespace(type="ARMATURE", name=name, data=SimpleNamespace(bones=bones))


def test_build_export_table_skinned_mesh_builds_armature_and_skin() -> None:
    rig = _fake_armature("Rig", ["Root"])
    vg = SimpleNamespace(name="Root")
    vertices = [
        _FakeVertex(0, [SimpleNamespace(group=0, weight=1.0)]),
        _FakeVertex(1, [SimpleNamespace(group=0, weight=1.0)]),
        _FakeVertex(2, [SimpleNamespace(group=0, weight=1.0)]),
    ]
    obj = _fake_object("Rock", parent=rig, vertex_groups=[vg], vertices=vertices)

    table = build_export_table([obj])

    shape = table.blocks[-1]
    assert shape.skin != -1
    skin_inst = table.blocks[shape.skin]
    assert isinstance(skin_inst, NiSkinInstance)
    assert skin_inst.skeleton_root != -1
    assert skin_inst.skin_partition >= 0
    partition = table.blocks[skin_inst.skin_partition]
    assert isinstance(partition, NiSkinPartition)
    assert partition.num_partitions == 1
    assert partition.vertex_size == 28
    assert partition.data_size == 3 * 28
    assert len(partition.vertex_data) == 3
    assert partition.vertex_desc == shape.vertex_desc
    assert partition.partitions[0].vertex_desc == shape.vertex_desc
    assert len(partition.partitions[0].triangles_copy) == 1
    assert shape.num_vertices == shape.num_triangles == shape.data_size == 0
    assert shape.vertex_data == shape.triangles == []
    assert len(table.blocks) == 5


@pytest.mark.parametrize("stamped", [False, True])
@pytest.mark.parametrize("via_modifier", [False, True])
def test_sse_skin_bind_transforms_cancel_exported_rest_pose(stamped, via_modifier):
    import io

    from nifblend.bridge.armature_in import compute_world_transforms, node_local_matrix
    from nifblend.io.block_table import write_nif

    rig = _fake_armature("Rig", ["Root", "Child"])
    rig.matrix_world = np.array(
        [[1.5, 0, 0, 7], [0, 1.5, 0, -3], [0, 0, 1.5, 2], [0, 0, 0, 1]], dtype=np.float64
    )
    root_rest = np.array(
        [[0, -1, 0, 3], [1, 0, 0, 2], [0, 0, 1, 0], [0, 0, 0, 1]], dtype=np.float64
    )
    child_local = np.array(
        [[1, 0, 0, 0], [0, 0, -1, 2], [0, 1, 0, 0], [0, 0, 0, 1]], dtype=np.float64
    )
    rest_matrices = [root_rest, root_rest @ child_local]
    for bone, rest, local in zip(
        rig.data.bones, rest_matrices, [root_rest, child_local], strict=True
    ):
        bone.matrix_local = rest
        bone.nifblend.has_bind_matrix = stamped
        bone.nifblend.bind_matrix = tuple(local.reshape(-1))
    obj = _fake_object(
        "Bound",
        parent=None if via_modifier else rig,
        vertex_groups=[SimpleNamespace(name="Root"), SimpleNamespace(name="Child")],
        vertices=[
            _FakeVertex(index, [SimpleNamespace(group=index % 2, weight=1.0)]) for index in range(3)
        ],
    )
    if via_modifier:
        obj.modifiers = [SimpleNamespace(type="ARMATURE", object=rig)]
    obj.matrix_world = np.array(
        [[0.75, 0, 0, -2], [0, 0, -0.75, 4], [0, 0.75, 0, 6], [0, 0, 0, 1]], dtype=np.float64
    )
    sink = io.BytesIO()
    write_nif(sink, build_export_table([obj]))
    table = read_nif(io.BytesIO(sink.getvalue()))
    shape = table.blocks[-1]
    instance = table.blocks[shape.skin]
    skin_data = table.blocks[instance.data]
    partition = table.blocks[instance.skin_partition]
    positions = np.array(
        [[vertex.vertex.x, vertex.vertex.y, vertex.vertex.z] for vertex in partition.vertex_data]
    )
    world = compute_world_transforms(table)
    np.testing.assert_allclose(world[len(table.blocks) - 1], obj.matrix_world, atol=1e-5)
    global_to_skin = node_local_matrix(skin_data.skin_transform)
    np.testing.assert_allclose(global_to_skin, np.linalg.inv(obj.matrix_world), atol=1e-5)
    for bone_ref, bone_data, rest in zip(
        instance.bones, skin_data.bone_list, rest_matrices, strict=True
    ):
        bone_world = rig.matrix_world @ rest
        np.testing.assert_allclose(world[bone_ref], bone_world, atol=1e-5)
        skin_to_bone = node_local_matrix(bone_data.skin_transform)
        np.testing.assert_allclose(
            skin_to_bone, np.linalg.solve(bone_world, obj.matrix_world), atol=1e-5
        )
        np.testing.assert_allclose(
            global_to_skin @ world[bone_ref] @ skin_to_bone, np.eye(4), atol=1e-5
        )
        influenced = positions[[entry.index for entry in bone_data.vertex_weights]]
        bone_positions = influenced @ skin_to_bone[:3, :3].T + skin_to_bone[:3, 3]
        lower, upper = bone_positions.min(axis=0), bone_positions.max(axis=0)
        bound = bone_data.bounding_sphere
        center = np.array([bound.center.x, bound.center.y, bound.center.z])
        np.testing.assert_allclose(center, (lower + upper) / 2, atol=1e-6)
        assert bound.radius == pytest.approx(np.linalg.norm((upper - lower) / 2), abs=1e-6)
        assert np.all(np.linalg.norm(bone_positions - center, axis=1) <= bound.radius + 1e-6)


@pytest.mark.parametrize("invalid_target", ["mesh", "armature", "bone", "multiple_roots"])
def test_invalid_skin_bind_preserves_existing_export(tmp_path, invalid_target):
    rig = _fake_armature("Rig", ["Root", "Child"])
    obj = _fake_object(
        "Bound",
        parent=rig,
        vertex_groups=[SimpleNamespace(name="Root")],
        vertices=[_FakeVertex(index, [SimpleNamespace(group=0, weight=1.0)]) for index in range(3)],
    )
    operator = NIFBLEND_OT_export_nif()
    destination = tmp_path / "bound.nif"
    operator.filepath = str(destination)
    reports = []
    operator.report = lambda level, message: reports.append((level, message))
    context = SimpleNamespace(selected_objects=[obj])
    assert operator.execute(context) == {"FINISHED"}
    original = destination.read_bytes()
    if invalid_target == "mesh":
        obj.matrix_world = np.diag([1, 2, 1, 1])
    elif invalid_target == "armature":
        rig.matrix_world = np.diag([1, 2, 1, 1])
    elif invalid_target == "bone":
        rig.data.bones[0].nifblend.bind_matrix = tuple(np.diag([1, 2, 1, 1]).reshape(-1))
    else:
        rig.data.bones[0].children = []
        rig.data.bones[1].parent = None
    assert operator.execute(context) == {"CANCELLED"}
    expected_message = (
        "single root bone" if invalid_target == "multiple_roots" else "positive uniform scale"
    )
    assert any(expected_message in message for _level, message in reports)
    assert destination.read_bytes() == original
    assert list(tmp_path.iterdir()) == [destination]


@pytest.mark.parametrize("invalid", ["nan", "infinity", "radius_overflow"])
def test_invalid_skin_bounds_preserve_existing_export(tmp_path, invalid):
    rig = _fake_armature("Rig", ["Root"])
    obj = _fake_object(
        "Bound",
        parent=rig,
        vertex_groups=[SimpleNamespace(name="Root")],
        vertices=[_FakeVertex(index, [SimpleNamespace(group=0, weight=1.0)]) for index in range(3)],
    )
    operator = NIFBLEND_OT_export_nif()
    destination = tmp_path / "bound.nif"
    operator.filepath = str(destination)
    reports = []
    operator.report = lambda level, message: reports.append((level, message))
    context = SimpleNamespace(selected_objects=[obj])
    assert operator.execute(context) == {"FINISHED"}
    original = destination.read_bytes()
    if invalid == "radius_overflow":
        obj.data.payload.positions[:] = [[-3e38, -3e38, -3e38], [3e38, 3e38, 3e38], [0, 0, 0]]
        message = "Bone bounds must be finite and representable as float32"
    else:
        obj.data.payload.positions[0, 0] = np.nan if invalid == "nan" else np.inf
        message = "Skin positions must be a finite Nx3 array"
    assert operator.execute(context) == {"CANCELLED"}
    assert any(message in report for _level, report in reports)
    assert destination.read_bytes() == original
    assert list(tmp_path.iterdir()) == [destination]


def test_build_export_table_shared_armature_built_once() -> None:
    rig = _fake_armature("Rig", ["Root"])
    vg = SimpleNamespace(name="Root")
    vertices = [_FakeVertex(i, [SimpleNamespace(group=0, weight=1.0)]) for i in range(3)]
    obj_a = _fake_object("A", parent=rig, vertex_groups=[vg], vertices=vertices)
    obj_b = _fake_object("B", parent=rig, vertex_groups=[vg], vertices=vertices)

    table = build_export_table([obj_a, obj_b])

    root_nodes = [
        b for b in table.blocks if getattr(b, "name", None) is not None and hasattr(b, "children")
    ]
    # Exactly one NiNode (the shared armature root) even though two shapes
    # reference it.
    assert len(root_nodes) == 1
    assert len(root_nodes[0].children) == 2  # both shapes parented under it


def test_sse_export_skin_representations_agree_after_pruning():
    rig = _fake_armature("Rig", [f"Bone{index}" for index in range(5)])
    weights = [0.4, 0.3, 0.2, 0.06, 0.04]
    vertices = [
        _FakeVertex(
            vertex,
            [SimpleNamespace(group=group, weight=weight) for group, weight in enumerate(weights)],
        )
        for vertex in range(3)
    ]
    obj = _fake_object(
        "Pruned",
        parent=rig,
        vertices=vertices,
        vertex_groups=[SimpleNamespace(name=bone.name) for bone in rig.data.bones],
    )
    table = build_export_table([obj])
    shape = table.blocks[-1]
    instance = table.blocks[shape.skin]
    partition = table.blocks[instance.skin_partition]
    skin_data = table.blocks[instance.data]
    expected = np.array(weights[:4]) / sum(weights[:4])
    np.testing.assert_allclose(partition.vertex_data[0].bone_weights, expected, atol=1e-6)
    np.testing.assert_allclose(partition.partitions[0].vertex_weights[0], expected, atol=1e-6)
    np.testing.assert_allclose(
        [bone.vertex_weights[0].weight for bone in skin_data.bone_list[:4]], expected, atol=1e-6
    )
    assert skin_data.bone_list[4].vertex_weights == []
    unused_bound = skin_data.bone_list[4].bounding_sphere
    assert (
        unused_bound.center.x,
        unused_bound.center.y,
        unused_bound.center.z,
        unused_bound.radius,
    ) == (0, 0, 0, 0)
    for bone in skin_data.bone_list[:4]:
        bound = bone.bounding_sphere
        assert (bound.center.x, bound.center.y, bound.center.z) == (0.5, 0.5, 0)
        assert bound.radius == pytest.approx(np.sqrt(0.5))


@pytest.mark.parametrize("bone_index", [255, 256])
def test_sse_dense_bone_index_boundary(bone_index):
    skin = SkinData(
        bone_names=[f"Bone{index}" for index in range(bone_index + 1)],
        vertex_indices=np.array([0], dtype=np.uint32),
        bone_indices=np.array([bone_index], dtype=np.uint32),
        weights=np.ones(1, dtype=np.float32),
    )
    if bone_index == 256:
        with pytest.raises(ValueError, match=r"0\.\.255"):
            _sparse_skin_to_dense(skin, 1)
    else:
        indices, weights = _sparse_skin_to_dense(skin, 1)
        assert indices[0, 0] == 255
        assert weights[0, 0] == 1


def test_build_export_table_full_round_trip_with_skin_and_material(tmp_path: Any) -> None:
    import io

    from nifblend.io.block_table import write_nif

    rig = _fake_armature("Rig", ["Root"])
    vg = SimpleNamespace(name="Root")
    vertices = [_FakeVertex(i, [SimpleNamespace(group=0, weight=1.0)]) for i in range(3)]
    mat = SimpleNamespace(name="Mat", use_nodes=False, blend_method="OPAQUE")
    obj = _fake_object(
        "Rock",
        parent=rig,
        vertex_groups=[vg],
        vertices=vertices,
        materials=[mat],
        location=(1.0, 0.0, 0.0),
    )

    table = build_export_table([obj])
    sink = io.BytesIO()
    write_nif(sink, table)
    parsed = read_nif(io.BytesIO(sink.getvalue()))

    shape = next(block for block in parsed.blocks if isinstance(block, BSTriShape))
    assert shape.translation.x == pytest.approx(1.0)
    assert shape.shader_property != -1
    assert shape.skin != -1
    skin_inst = parsed.blocks[shape.skin]
    assert skin_inst.skeleton_root != -1
    restored_mesh = bstrishape_to_mesh_data(shape, parsed)
    np.testing.assert_array_equal(restored_mesh.positions, obj.data.payload.positions)
    np.testing.assert_array_equal(restored_mesh.triangles, obj.data.payload.triangles)
    restored_skin = bstrishape_skin_to_skin_data(parsed, shape)
    assert restored_skin.bone_names == ["Root"]
    np.testing.assert_array_equal(restored_skin.vertex_indices, [0, 1, 2])
    np.testing.assert_array_equal(restored_skin.weights, [1, 1, 1])


# ---------------------------------------------------------------------------
# operator-level execute()
# ---------------------------------------------------------------------------


def test_execute_rejects_no_mesh_selection() -> None:
    op = NIFBLEND_OT_export_nif()
    reports: list[tuple[set[str], str]] = []
    op.report = lambda level, msg: reports.append((level, msg))  # type: ignore[assignment]
    ctx = SimpleNamespace(selected_objects=[])
    assert op.execute(ctx) == {"CANCELLED"}
    assert any("Select at least one mesh" in msg for _, msg in reports)


def test_execute_happy_path_writes_file(tmp_path: Any) -> None:
    obj = _fake_object("Rock")
    op = NIFBLEND_OT_export_nif()
    op.filepath = str(tmp_path / "rock.nif")
    reports: list[tuple[set[str], str]] = []
    op.report = lambda level, msg: reports.append((level, msg))  # type: ignore[assignment]
    ctx = SimpleNamespace(selected_objects=[obj])

    assert op.execute(ctx) == {"FINISHED"}
    assert (tmp_path / "rock.nif").exists()
    assert any("Exported 1 mesh" in msg for _, msg in reports)
