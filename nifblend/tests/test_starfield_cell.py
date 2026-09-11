"""Starfield cell placements retain sidecar metadata and shared named weights."""

import copy
import json
from types import SimpleNamespace

import bpy
import pytest

from nifblend.bridge.mesh_in import BSGeometryMeshRef
from nifblend.bridge.mesh_props import read_fo76_slots_from_mesh
from nifblend.bridge.skin_in import SkinData
from nifblend.ops import import_cell
from nifblend.ops.import_batch import BatchFileResult, StarfieldMeshMetadata

from .test_import_cell_op import _ctx, _write_cell_csv
from .test_import_cell_op import fake_bpy as fake_bpy


def test_starfield_cell_passes_explicit_decoder_options(tmp_path, monkeypatch, fake_bpy):
    source = tmp_path / "sample.nif"
    source.write_bytes(b"")
    csv = tmp_path / "cell.csv"
    _write_cell_csv(csv, source.name, 2)
    seen = []

    def decode(paths, **kwargs):
        seen.append(kwargs)
        return [BatchFileResult(path=source)]

    monkeypatch.setattr(
        import_cell,
        "get_prefs",
        lambda _: SimpleNamespace(starfield_data=str(tmp_path), texture_resolution_mode="STRICT"),
        raising=False,
    )
    monkeypatch.setattr(import_cell, "parse_and_decode_many", decode)
    operator = import_cell.NIFBLEND_OT_import_cell()
    operator.filepath = str(csv)
    operator.mesh_root = str(tmp_path)
    operator.exclude_prefixes = ""
    operator.worker_count = 2
    operator.report = lambda *_: None
    assert operator.execute(_ctx()) == {"CANCELLED"}
    assert seen == [
        {"max_workers": 2, "starfield_data": str(tmp_path), "resolution_mode": "STRICT"}
    ]
    assert not fake_bpy.objects and not fake_bpy.meshes and not fake_bpy.collections


@pytest.fixture
def starfield_cell(tmp_path, monkeypatch, fake_bpy):
    source = tmp_path / "sample.nif"
    source.write_bytes(b"")
    csv = tmp_path / "cell.csv"
    _write_cell_csv(csv, source.name, 3)
    refs = [
        BSGeometryMeshRef(lod_index=slot, has_mesh=slot in (0, 2), mesh_path=f"lod{slot}")
        for slot in range(4)
    ]
    result = BatchFileResult(path=source, meshes=[object(), object()])
    for index, lod in enumerate((0, 2)):
        result.starfield_meshes[index] = StarfieldMeshMetadata(
            refs,
            lod,
            ["Chest", "Arm"],
            SkinData(bone_names=["Chest", "Arm"]),
            (0x14020007, 12, 175),
        )
    monkeypatch.setattr(import_cell, "get_prefs", lambda _: None)
    monkeypatch.setattr(import_cell, "parse_and_decode_many", lambda *_args, **_kwargs: [result])

    def materialise(data, *, smooth_faces=False):
        index = result.meshes.index(data)
        assert smooth_faces == (index in result.starfield_meshes)
        mesh = bpy.data.meshes.new("Starfield")

        def copy_mesh():
            replacement = bpy.data.meshes.new("StarfieldCopy")
            if hasattr(mesh, "nifblend_shape"):
                replacement.nifblend_shape = copy.deepcopy(mesh.nifblend_shape)
            return replacement

        mesh.copy = copy_mesh
        return mesh

    monkeypatch.setattr(import_cell, "mesh_data_to_blender", materialise)
    original_new = bpy.data.objects.new

    def new_object(name, mesh):
        obj = original_new(name, mesh)

        def copy_object():
            replacement = original_new(name, obj.data)
            replacement.nifblend = copy.deepcopy(obj.nifblend)
            replacement.vertex_groups = list(obj.vertex_groups)
            return replacement

        obj.copy = copy_object
        return obj

    monkeypatch.setattr(bpy.data.objects, "new", new_object)
    skins = []

    def apply_skin(skin, obj):
        skins.append(obj)
        obj.vertex_groups = list(skin.bone_names)

    monkeypatch.setattr(import_cell, "apply_skin_to_object", apply_skin)
    operator = import_cell.NIFBLEND_OT_import_cell()
    operator.filepath = str(csv)
    operator.mesh_root = str(tmp_path)
    operator.exclude_prefixes = ""
    operator.worker_count = 2
    operator.normalize_location = False
    operator.instance_duplicates = True
    reports = []
    operator.report = lambda levels, text: reports.append((levels, text))
    context = _ctx()
    existing = bpy.data.meshes.new("Existing orphan")
    return SimpleNamespace(
        operator=operator,
        context=context,
        data=fake_bpy,
        result=result,
        source=source,
        refs=refs,
        skins=skins,
        reports=reports,
        existing=existing,
    )


@pytest.mark.parametrize("instances", [False, True])
@pytest.mark.parametrize("normalize", [False, True])
def test_starfield_cell_uses_weighted_templates_once(starfield_cell, instances, normalize):
    state = starfield_cell
    state.operator.instance_duplicates = instances
    state.operator.normalize_location = normalize
    assert state.operator.execute(state.context) == {"FINISHED"}
    objects = state.data.collections[0].linked_objects
    assert len(objects) == len(state.data.objects) == 6
    assert len(state.skins) == 2
    assert len(state.data.meshes) == (3 if instances else 7)
    for lod in (0, 2):
        placed = [obj for obj in objects if obj.data.nifblend_shape.starfield_lod_index == lod]
        assert len(placed) == 3
        assert len({obj.data for obj in placed}) == (1 if instances else 3)
        assert [obj.location for obj in placed] == [
            ((row - int(normalize)) * 10.0, (row - int(normalize)) * 5.0, row - int(normalize))
            for row in range(3)
        ]
    for obj in objects:
        assert obj.vertex_groups == ["Chest", "Arm"]
        assert json.loads(obj.data.nifblend_shape.starfield_bone_names) == ["Chest", "Arm"]
        assert [link.lod_index for link in read_fo76_slots_from_mesh(obj.data)] == [0, 2]
        assert obj.nifblend.game_profile == "starfield"
        assert obj.nifblend.source_path == str(state.source)
        assert obj.nifblend.block_origin == "BSGeometry"


@pytest.mark.parametrize("instances", [False, True])
@pytest.mark.parametrize("stage", ["metadata", "skin", "placement"])
def test_starfield_cell_failure_removes_templates_and_placements(
    starfield_cell, monkeypatch, instances, stage
):
    state = starfield_cell
    state.operator.instance_duplicates = instances
    if stage in ("metadata", "skin"):
        target = "apply_fo76_slots_to_mesh" if stage == "metadata" else "apply_skin_to_object"
        original = getattr(import_cell, target)
        calls = 0

        def fail(*args, **kwargs):
            nonlocal calls
            original(*args, **kwargs)
            calls += 1
            if calls == 2:
                raise RuntimeError("injected Starfield cell failure")

        monkeypatch.setattr(import_cell, target, fail)
    else:
        new_collection = bpy.data.collections.new

        def collection_with_failure(name):
            collection = new_collection(name)

            def fail_link(obj):
                collection.linked_objects.append(obj)
                if len(collection.linked_objects) == 3:
                    raise RuntimeError("injected Starfield cell failure")

            collection.objects.link = fail_link
            return collection

        monkeypatch.setattr(bpy.data.collections, "new", collection_with_failure)
    assert state.operator.execute(state.context) == {"CANCELLED"}
    assert not state.data.objects and not state.data.collections
    assert state.data.meshes == [state.existing]
    assert any("injected Starfield cell failure" in text for _, text in state.reports)


@pytest.mark.parametrize("instances", [False, True])
def test_starfield_cell_can_mix_inline_and_external_geometry(starfield_cell, instances):
    state = starfield_cell
    state.operator.instance_duplicates = instances
    state.result.meshes.append(object())
    assert state.operator.execute(state.context) == {"FINISHED"}
    objects = state.data.collections[0].linked_objects
    assert len(objects) == 9 and len(state.skins) == 2
    assert len(state.data.meshes) == (4 if instances else 10)
    assert sum(hasattr(obj, "nifblend") for obj in objects) == 6


def test_starfield_cell_keeps_good_lod_and_reports_bad_slot(starfield_cell):
    state = starfield_cell
    state.result.meshes.pop()
    state.result.starfield_meshes.pop(1)
    state.result.skipped.append("BSGeometry (unresolved mesh path: 'lod2')")
    assert state.operator.execute(state.context) == {"FINISHED"}
    assert len(state.data.objects) == 3 and len(state.skins) == 1
    assert sum("unresolved mesh path" in text for _, text in state.reports) == 1


@pytest.mark.parametrize("error", [None, "read failed: broken NIF"])
def test_starfield_cell_no_decoded_geometry_keeps_existing_data(starfield_cell, error):
    state = starfield_cell
    state.result.meshes.clear()
    state.result.starfield_meshes.clear()
    state.result.error = error
    assert state.operator.execute(state.context) == {"CANCELLED"}
    assert state.data.meshes == [state.existing]
    assert not state.data.objects and not state.data.collections and not state.skins
