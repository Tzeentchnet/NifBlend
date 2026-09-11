"""Starfield mesh reload must retain the reference needed for the next reload."""

import json
from types import SimpleNamespace

import numpy as np
import pytest

from nifblend.bridge.games.fallout import ExternalMeshLink, normalise_fo76_slots
from nifblend.bridge.mesh_props import apply_fo76_slots_to_mesh, read_fo76_slots_from_mesh
from nifblend.ops import games_starfield


@pytest.fixture
def reload_state(monkeypatch):
    material = object()

    class FakeMesh(SimpleNamespace):
        __hash__ = object.__hash__

    mesh = FakeMesh(name="Original", users=0, materials=[material], vertices=[], polygons=[])
    links = [
        ExternalMeshLink(
            lod_index=2, mesh_path="meshes/example", num_verts=3, indices_size=3, flags=0x80000000
        )
    ]
    apply_fo76_slots_to_mesh(mesh, normalise_fo76_slots(links))
    mesh.nifblend_shape.starfield_lod_index = 2
    obj = SimpleNamespace(data=mesh, type="MESH", vertex_groups=[])
    context = SimpleNamespace(active_object=obj, mode="OBJECT")
    decoded = SimpleNamespace(
        mesh=SimpleNamespace(positions=[], triangles=[], bone_indices=None, bone_weights=None),
        lod_index=2,
    )
    removed = []
    seen = []

    def decode(ref, **kwargs):
        seen.append(ref)
        return decoded

    monkeypatch.setattr(games_starfield, "get_prefs", lambda _: SimpleNamespace())
    monkeypatch.setattr(games_starfield, "data_root_for", lambda *_: "fixture")
    monkeypatch.setattr(games_starfield, "decode_external_mesh", decode)
    created = []

    def materialise(*_args, **_kwargs):
        replacement = FakeMesh(name="Replacement", users=0, materials=[], vertices=[], polygons=[])
        created.append(replacement)
        return replacement

    monkeypatch.setattr(games_starfield, "mesh_data_to_blender", materialise)
    monkeypatch.setattr(
        games_starfield.bpy,
        "data",
        SimpleNamespace(
            meshes=SimpleNamespace(remove=removed.append),
            objects=SimpleNamespace(
                new=lambda *_: SimpleNamespace(vertex_groups=[]), remove=lambda _: None
            ),
            user_map=lambda: dict.fromkeys(created),
            batch_remove=lambda *, ids: created.__setitem__(
                slice(None), [item for item in created if item not in ids]
            ),
        ),
        raising=False,
    )
    operator = games_starfield.NIFBLEND_OT_starfield_reload_external_mesh()
    reports = []
    operator.report = lambda levels, message: reports.append((levels, message))
    return SimpleNamespace(
        obj=obj,
        context=context,
        operator=operator,
        links=links,
        material=material,
        seen=seen,
        removed=removed,
        reports=reports,
        created=created,
        decoded=decoded,
    )


def test_reload_retains_reference_and_materials_for_second_reload(reload_state):
    state = reload_state
    for _ in range(2):
        assert state.operator.execute(state.context) == {"FINISHED"}
        assert read_fo76_slots_from_mesh(state.obj.data) == state.links
        assert state.obj.data.materials == [state.material]
        assert state.obj.data.nifblend_shape.starfield_lod_index == 2
    assert [ref.lod_index for ref in state.seen] == [2, 2]


@pytest.mark.parametrize("stage", ["geometry", "metadata", "weights"])
def test_reload_failure_retains_original_and_removes_allocations(reload_state, monkeypatch, stage):
    state = reload_state
    original = state.obj.data
    target = {
        "geometry": "mesh_data_to_blender",
        "metadata": "apply_fo76_slots_to_mesh",
        "weights": "apply_skin_to_object",
    }[stage]
    previous = getattr(games_starfield, target)

    def fail(*args, **kwargs):
        previous(*args, **kwargs)
        raise RuntimeError("injected staging failure")

    monkeypatch.setattr(games_starfield, target, fail)
    assert state.operator.execute(state.context) == {"CANCELLED"}
    assert state.obj.data is original
    assert not state.created
    assert original.materials == [state.material]
    assert not state.removed
    assert any("injected staging failure" in message for _, message in state.reports)


@pytest.mark.parametrize("guard", ["edit_mode", "shape_keys", "empty_slot", "negative_slot"])
def test_reload_rejects_unsafe_context_before_decode(reload_state, guard):
    state = reload_state
    original = state.obj.data
    if guard == "edit_mode":
        state.context.mode = "EDIT_MESH"
    elif guard == "shape_keys":
        original.shape_keys = object()
    else:
        original.nifblend_shape.starfield_lod_index = -1 if guard == "negative_slot" else 1
    assert state.operator.execute(state.context) == {"CANCELLED"}
    assert state.obj.data is original
    assert not state.seen and not state.created


def _weighted_state():
    obj = SimpleNamespace(
        vertex_groups=[SimpleNamespace(name=name) for name in ["Custom", "Arm", "Chest"]],
        data=SimpleNamespace(
            nifblend_shape=SimpleNamespace(starfield_bone_names=json.dumps(["Chest", "Arm"])),
            vertices=[
                SimpleNamespace(index=index, groups=[SimpleNamespace(group=0, weight=0.25)])
                for index in range(3)
            ],
            polygons=[SimpleNamespace(vertices=(0, 1, 2))],
            materials=[],
        ),
    )
    mesh = SimpleNamespace(
        positions=np.zeros((3, 3)),
        triangles=np.array([[0, 1, 2]]),
        bone_indices=np.array([[0], [1], [0]], dtype=np.uint16),
        bone_weights=np.array([[1], [0.5], [0.75]], dtype=np.float32),
    )
    return obj, mesh


def test_reload_remaps_palette_by_name_and_retains_custom_weights():
    obj, mesh = _weighted_state()
    skin, same_topology = games_starfield._reload_skin(obj, mesh)
    assert same_topology
    assert skin.bone_names == ["Custom", "Arm", "Chest"]
    np.testing.assert_array_equal(skin.bone_indices, [2, 1, 2, 0, 0, 0])
    np.testing.assert_array_equal(skin.vertex_indices, [0, 1, 2, 0, 1, 2])
    np.testing.assert_array_equal(skin.weights, [1, 0.5, 0.75, 0.25, 0.25, 0.25])


@pytest.mark.parametrize(
    "invalid", ["missing", "duplicate", "json", "type", "renamed", "index", "topology"]
)
def test_reload_rejects_ambiguous_skin_or_topology(invalid):
    obj, mesh = _weighted_state()
    if invalid in ("missing", "duplicate", "json", "type"):
        obj.data.nifblend_shape.starfield_bone_names = {
            "missing": "[]",
            "duplicate": '["Chest", "Chest"]',
            "json": "{",
            "type": '["Chest", 3]',
        }[invalid]
    elif invalid == "renamed":
        obj.vertex_groups[1].name = "Renamed"
    elif invalid == "index":
        mesh.bone_indices[0, 0] = 300
    else:
        mesh.triangles[0] = [2, 1, 0]
    with pytest.raises(ValueError):
        games_starfield._reload_skin(obj, mesh)
