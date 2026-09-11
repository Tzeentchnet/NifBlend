"""Phase 8j: cell-importer mesh-instancing test.

The headline win over NifCity is that a 50-row CSV that references
**one** ``.nif`` file produces exactly **one** ``bpy.data.meshes``
datablock and 50 objects that all share it (when
``instance_duplicates=True``). With the toggle off, every row gets its
own mesh datablock, reusing the decoded template for the first row.
"""

from __future__ import annotations

import math
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import bpy
import pytest

import nifblend.ops.import_cell as import_cell_mod
from nifblend.ops.import_batch import BatchFileResult
from nifblend.ops.import_cell import NIFBLEND_OT_import_cell

# ---- fake bpy data layer ------------------------------------------------


class _FakeCollection:
    def __init__(self, name: str) -> None:
        self.name = name
        self.linked_objects: list[Any] = []
        self.children_collections: list[_FakeCollection] = []
        self.objects = SimpleNamespace(link=self.linked_objects.append)
        self.children = SimpleNamespace(link=self.children_collections.append)


class _FakeMesh:
    """Stand-in for a ``bpy.types.Mesh`` datablock created by the bridge."""

    _counter = 0

    def __init__(self, name: str, registry=None) -> None:
        type(self)._counter += 1
        self.name = name
        self.id = type(self)._counter
        self.registry = registry
        if registry is not None:
            registry.append(self)

    def copy(self) -> _FakeMesh:
        return _FakeMesh(f"{self.name}.copy{type(self)._counter}", self.registry)


class _FakeObject:
    def __init__(self, name: str, data: Any) -> None:
        self.name = name
        self.data = data
        self.location = (0.0, 0.0, 0.0)
        self.rotation_mode = "XYZ"
        self.rotation_euler = (0.0, 0.0, 0.0)
        self.scale = (1.0, 1.0, 1.0)


@pytest.fixture
def fake_bpy(monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    """Wire the minimum ``bpy.data`` surface the cell importer touches."""

    created_collections: list[_FakeCollection] = []
    created_objects: list[_FakeObject] = []
    created_meshes: list[_FakeMesh] = []
    roots = []

    def _new_collection(name: str) -> _FakeCollection:
        coll = _FakeCollection(name)
        created_collections.append(coll)
        return coll

    def _new_object(name: str, data: Any) -> _FakeObject:
        obj = _FakeObject(name, data)
        created_objects.append(obj)
        return obj

    def batch_remove(*, ids):
        for collection in [*roots, *created_collections]:
            collection.linked_objects[:] = [
                obj for obj in collection.linked_objects if obj not in ids
            ]
            collection.children_collections[:] = [
                child for child in collection.children_collections if child not in ids
            ]
        for items in (created_collections, created_objects, created_meshes):
            items[:] = [item for item in items if item not in ids]

    monkeypatch.setattr(
        bpy,
        "data",
        SimpleNamespace(
            collections=SimpleNamespace(new=_new_collection),
            objects=SimpleNamespace(new=_new_object),
            meshes=SimpleNamespace(new=lambda name: _FakeMesh(name, created_meshes)),
            user_map=lambda: {
                item: set() for item in [*created_collections, *created_objects, *created_meshes]
            },
            batch_remove=batch_remove,
            roots=roots,
        ),
        raising=False,
    )
    return SimpleNamespace(
        collections=created_collections, objects=created_objects, meshes=created_meshes
    )


def _ctx() -> SimpleNamespace:
    scene_collection = _FakeCollection("Scene")
    bpy.data.roots.append(scene_collection)
    scene = SimpleNamespace(collection=scene_collection)
    return SimpleNamespace(scene=scene, collection=scene_collection)


def _write_cell_csv(path: Path, model_relpath: str, rows: int) -> None:
    lines = ["# model,x,y,z,rx,ry,rz,scale"]
    for i in range(rows):
        lines.append(f"{model_relpath},{i * 10.0},{i * 5.0},{i},0,0,0,1.0")
    path.write_text("\n".join(lines), encoding="utf-8")


def _patch_parse_and_decode(monkeypatch: pytest.MonkeyPatch, full_path: Path) -> list[_FakeMesh]:
    """Return a list that records every mesh datablock the bridge produced."""
    produced: list[_FakeMesh] = []

    fake_mesh_data = object()  # opaque marker -- bridge stub returns a fresh _FakeMesh

    def _fake_parse_many(paths: list[Path], *, max_workers: int | None = None):
        return [BatchFileResult(path=Path(p), meshes=[fake_mesh_data]) for p in paths]

    def _fake_mesh_data_to_blender(_mdata: Any) -> _FakeMesh:
        m = bpy.data.meshes.new(full_path.stem)
        produced.append(m)
        return m

    monkeypatch.setattr(import_cell_mod, "parse_and_decode_many", _fake_parse_many)
    monkeypatch.setattr(import_cell_mod, "mesh_data_to_blender", _fake_mesh_data_to_blender)
    return produced


# ---- the headline test --------------------------------------------------


def test_50_rows_one_nif_produces_one_mesh_and_50_objects(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    fake_bpy: SimpleNamespace,
) -> None:
    mesh_root = tmp_path / "Meshes"
    mesh_root.mkdir()
    nif_relpath = "stone.nif"
    nif_full = mesh_root / nif_relpath
    nif_full.write_bytes(b"\x00")  # Path.exists() must return True

    csv_path = tmp_path / "cell.csv"
    _write_cell_csv(csv_path, nif_relpath, rows=50)

    produced_meshes = _patch_parse_and_decode(monkeypatch, nif_full)

    op = NIFBLEND_OT_import_cell()
    op.filepath = str(csv_path)
    op.mesh_root = str(mesh_root)
    op.normalize_location = False
    op.instance_duplicates = True
    op.exclude_prefixes = ""
    op.worker_count = 0
    op.report = lambda *_a, **_kw: None

    assert op.execute(_ctx()) == {"FINISHED"}

    # One unique path → one decode → one Blender mesh datablock.
    assert len(produced_meshes) == 1
    # 50 rows → 50 objects.
    assert len(fake_bpy.objects) == 50
    # All objects share the same mesh data (the headline NifCity fix).
    shared = produced_meshes[0]
    assert all(obj.data is shared for obj in fake_bpy.objects)
    # All 50 went into the cell collection nested under the scene.
    cell_coll = fake_bpy.collections[0]
    assert len(cell_coll.linked_objects) == 50


def test_instance_duplicates_off_copies_per_row(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    fake_bpy: SimpleNamespace,
) -> None:
    mesh_root = tmp_path / "Meshes"
    mesh_root.mkdir()
    nif_full = mesh_root / "stone.nif"
    nif_full.write_bytes(b"\x00")
    csv_path = tmp_path / "cell.csv"
    _write_cell_csv(csv_path, "stone.nif", rows=4)

    _patch_parse_and_decode(monkeypatch, nif_full)

    op = NIFBLEND_OT_import_cell()
    op.filepath = str(csv_path)
    op.mesh_root = str(mesh_root)
    op.normalize_location = False
    op.instance_duplicates = False
    op.exclude_prefixes = ""
    op.worker_count = 0
    op.report = lambda *_a, **_kw: None
    op.execute(_ctx())

    # 4 objects → 4 distinct mesh datablocks (no sharing).
    data_ids = {id(o.data) for o in fake_bpy.objects}
    assert len(fake_bpy.objects) == 4
    assert len(data_ids) == 4
    assert len(fake_bpy.meshes) == 4


@pytest.mark.parametrize("rotation", [(0, 0, 90), (360, -720, 450)])
def test_cell_reduces_full_turns_before_blender_storage(tmp_path, monkeypatch, fake_bpy, rotation):
    source = tmp_path / "stone.nif"
    source.write_bytes(b"\x00")
    csv_path = tmp_path / "cell.csv"
    angles = ",".join(str(angle) for angle in rotation)
    csv_path.write_text(
        f"# model,x,y,z,rx,ry,rz,scale\nstone.nif,10,20,30,{angles},2\n", encoding="utf-8"
    )
    _patch_parse_and_decode(monkeypatch, source)
    operator = NIFBLEND_OT_import_cell()
    operator.filepath = str(csv_path)
    operator.mesh_root = str(tmp_path)
    operator.normalize_location = False
    operator.instance_duplicates = True
    operator.exclude_prefixes = ""
    operator.worker_count = 0
    operator.report = lambda *_args: None
    assert operator.execute(_ctx()) == {"FINISHED"}
    assert fake_bpy.objects[0].rotation_euler == pytest.approx((0, 0, -math.pi / 2), abs=1e-12)


def test_marker_and_fx_rows_are_skipped(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    fake_bpy: SimpleNamespace,
) -> None:
    mesh_root = tmp_path / "Meshes"
    mesh_root.mkdir()
    keep = mesh_root / "stone.nif"
    keep.write_bytes(b"\x00")
    marker = mesh_root / "marker_arrow.nif"
    marker.write_bytes(b"\x00")
    fx = mesh_root / "fx_smoke.nif"
    fx.write_bytes(b"\x00")

    csv_path = tmp_path / "cell.csv"
    csv_path.write_text(
        "\n".join(
            [
                "# model,x,y,z,rx,ry,rz,scale",
                "stone.nif,0,0,0,0,0,0,1",
                "marker_arrow.nif,1,1,1,0,0,0,1",
                "fx_smoke.nif,2,2,2,0,0,0,1",
                "stone.nif,3,3,3,0,0,0,1",
            ]
        ),
        encoding="utf-8",
    )

    _patch_parse_and_decode(monkeypatch, keep)

    op = NIFBLEND_OT_import_cell()
    op.filepath = str(csv_path)
    op.mesh_root = str(mesh_root)
    op.normalize_location = False
    op.instance_duplicates = True
    op.exclude_prefixes = "marker,fx"
    op.worker_count = 0
    op.report = lambda *_a, **_kw: None
    op.execute(_ctx())

    # Only the two ``stone.nif`` rows survive the prefix filter.
    assert len(fake_bpy.objects) == 2


def test_missing_mesh_root_returns_cancelled(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    fake_bpy: SimpleNamespace,
) -> None:
    mesh_root = tmp_path / "Meshes"
    mesh_root.mkdir()  # empty -- no .nif files exist
    csv_path = tmp_path / "cell.csv"
    _write_cell_csv(csv_path, "ghost.nif", rows=3)

    _patch_parse_and_decode(monkeypatch, mesh_root / "ghost.nif")

    op = NIFBLEND_OT_import_cell()
    op.filepath = str(csv_path)
    op.mesh_root = str(mesh_root)
    op.normalize_location = False
    op.instance_duplicates = True
    op.exclude_prefixes = ""
    op.worker_count = 0
    op.report = lambda *_a, **_kw: None
    assert op.execute(_ctx()) == {"CANCELLED"}
    assert fake_bpy.objects == []


def test_traversal_model_path_is_rejected(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    fake_bpy: SimpleNamespace,
) -> None:
    """A `model` column that escapes ``mesh_root`` via ``..`` must not resolve.

    CWE-22 regression test: without the containment check, ``mesh_root /
    "../secret.nif"`` would resolve to a real file sitting just outside
    the configured mesh root and the importer would happily parse it.
    """
    mesh_root = tmp_path / "Meshes"
    mesh_root.mkdir()
    secret = tmp_path / "secret.nif"
    secret.write_bytes(b"\x00")  # exists on disk, but outside mesh_root

    csv_path = tmp_path / "cell.csv"
    _write_cell_csv(csv_path, "../secret.nif", rows=1)

    _patch_parse_and_decode(monkeypatch, secret)

    op = NIFBLEND_OT_import_cell()
    op.filepath = str(csv_path)
    op.mesh_root = str(mesh_root)
    op.normalize_location = False
    op.instance_duplicates = True
    op.exclude_prefixes = ""
    op.worker_count = 0
    op.report = lambda *_a, **_kw: None
    assert op.execute(_ctx()) == {"CANCELLED"}
    assert fake_bpy.objects == []


def test_normalize_location_subtracts_centroid(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    fake_bpy: SimpleNamespace,
) -> None:
    mesh_root = tmp_path / "Meshes"
    mesh_root.mkdir()
    nif_full = mesh_root / "stone.nif"
    nif_full.write_bytes(b"\x00")
    csv_path = tmp_path / "cell.csv"
    csv_path.write_text(
        "\n".join(
            [
                "# model,x,y,z,rx,ry,rz,scale",
                "stone.nif,100,200,300,0,0,0,1",
                "stone.nif,200,300,400,0,0,0,1",
            ]
        ),
        encoding="utf-8",
    )

    _patch_parse_and_decode(monkeypatch, nif_full)

    op = NIFBLEND_OT_import_cell()
    op.filepath = str(csv_path)
    op.mesh_root = str(mesh_root)
    op.normalize_location = True
    op.instance_duplicates = True
    op.exclude_prefixes = ""
    op.worker_count = 0
    op.report = lambda *_a, **_kw: None
    op.execute(_ctx())

    # Centroid is (150, 250, 350); both rows should be re-centred symmetrically.
    locs = [o.location for o in fake_bpy.objects]
    assert locs == [(-50.0, -50.0, -50.0), (50.0, 50.0, 50.0)]


@pytest.fixture
def cell_import(tmp_path, monkeypatch, fake_bpy):
    mesh_path = tmp_path / "stone.nif"
    mesh_path.write_bytes(b"")
    csv_path = tmp_path / "cell.csv"
    _write_cell_csv(csv_path, "stone.nif", rows=3)
    _patch_parse_and_decode(monkeypatch, mesh_path)
    operator = NIFBLEND_OT_import_cell()
    operator.filepath = str(csv_path)
    operator.mesh_root = str(tmp_path)
    operator.normalize_location = False
    operator.instance_duplicates = True
    operator.exclude_prefixes = ""
    operator.worker_count = 0
    reports = []
    operator.report = lambda levels, message: reports.append((levels, message))
    context = _ctx()
    existing_mesh = bpy.data.meshes.new("Existing orphan")
    return SimpleNamespace(
        operator=operator,
        context=context,
        reports=reports,
        data=fake_bpy,
        existing_mesh=existing_mesh,
        path=mesh_path,
    )


@pytest.mark.parametrize("instance_duplicates", [False, True])
@pytest.mark.parametrize("stage", ["mesh", "object", "link"])
def test_cell_failure_rolls_back_all_allocations(
    cell_import, monkeypatch, instance_duplicates, stage
):
    state = cell_import
    state.operator.instance_duplicates = instance_duplicates

    def fail_mesh(*args):
        bpy.data.meshes.new("Partial mesh")
        raise ValueError("injected cell failure")

    new_object = bpy.data.objects.new
    calls = 0

    def fail_object(name, data):
        nonlocal calls
        obj = new_object(name, data)
        calls += 1
        if calls == 2:
            raise ValueError("injected cell failure")
        return obj

    def fail_link(obj):
        nonlocal calls
        calls += 1
        state.data.collections[-1].linked_objects.append(obj)
        if calls == 2:
            raise ValueError("injected cell failure")

    if stage == "mesh":
        monkeypatch.setattr(import_cell_mod, "mesh_data_to_blender", fail_mesh)
    elif stage == "object":
        monkeypatch.setattr(bpy.data.objects, "new", fail_object)
    else:
        new_collection = bpy.data.collections.new

        def collection_with_failure(name):
            collection = new_collection(name)
            collection.objects.link = fail_link
            return collection

        monkeypatch.setattr(bpy.data.collections, "new", collection_with_failure)
    assert state.operator.execute(state.context) == {"CANCELLED"}
    assert state.data.meshes == [state.existing_mesh]
    assert state.data.objects == state.data.collections == []
    assert state.context.scene.collection.children_collections == []
    assert any(
        levels == {"ERROR"} and "injected cell failure" in message
        for levels, message in state.reports
    )
    assert not any("Imported" in message for _, message in state.reports)


@pytest.mark.parametrize("decode_error", [None, "bad NIF"])
def test_cell_without_decodable_geometry_cancels_without_data(
    cell_import, monkeypatch, decode_error
):
    state = cell_import
    monkeypatch.setattr(
        import_cell_mod,
        "parse_and_decode_many",
        lambda *args, **kwargs: [BatchFileResult(path=state.path, error=decode_error)],
    )
    assert state.operator.execute(state.context) == {"CANCELLED"}
    assert state.data.meshes == [state.existing_mesh]
    assert state.data.objects == state.data.collections == []
    assert not any("Imported" in message for _, message in state.reports)


def test_cell_rejects_edit_mode_before_reading(cell_import, monkeypatch):
    state = cell_import
    state.context.mode = "EDIT_MESH"

    def unexpected_read(*args):
        pytest.fail("Must reject before reading CSV")

    monkeypatch.setattr(import_cell_mod, "parse_cell_csv", unexpected_read)
    assert state.operator.execute(state.context) == {"CANCELLED"}
    assert state.context.mode == "EDIT_MESH"
    assert state.data.meshes == [state.existing_mesh]


@pytest.mark.parametrize("instance_duplicates", [False, True])
def test_multishape_cell_uses_all_templates_without_orphans(
    cell_import, monkeypatch, instance_duplicates
):
    state = cell_import
    state.operator.instance_duplicates = instance_duplicates
    monkeypatch.setattr(
        import_cell_mod,
        "parse_and_decode_many",
        lambda *args, **kwargs: [BatchFileResult(path=state.path, meshes=[object(), object()])],
    )
    assert state.operator.execute(state.context) == {"FINISHED"}
    assert len(state.data.objects) == 6
    created = set(state.data.meshes) - {state.existing_mesh}
    assert len(created) == (2 if instance_duplicates else 6)
    assert created == {obj.data for obj in state.data.objects}


def test_cell_cleanup_error_preserves_original_report(cell_import, monkeypatch):
    state = cell_import

    def fail_mesh(*args):
        bpy.data.meshes.new("Partial mesh")
        raise ValueError("injected materialization failure")

    def fail_cleanup(*, ids):
        raise RuntimeError("injected cleanup failure")

    monkeypatch.setattr(import_cell_mod, "mesh_data_to_blender", fail_mesh)
    monkeypatch.setattr(bpy.data, "batch_remove", fail_cleanup)
    assert state.operator.execute(state.context) == {"CANCELLED"}
    errors = [message for levels, message in state.reports if levels == {"ERROR"}]
    assert len(errors) == 2
    assert "cleanup failure" in errors[0] and "partial data" in errors[0]
    assert "materialization failure" in errors[1]


@pytest.mark.parametrize("stage", ["parse", "inventory"])
def test_cell_setup_error_leaves_scene_untouched(cell_import, monkeypatch, stage):
    state = cell_import

    def fail(*args, **kwargs):
        raise ValueError("injected setup failure")

    owner, name = (
        (import_cell_mod, "parse_and_decode_many") if stage == "parse" else (bpy.data, "user_map")
    )
    monkeypatch.setattr(owner, name, fail)
    assert state.operator.execute(state.context) == {"CANCELLED"}
    assert state.data.meshes == [state.existing_mesh]
    assert state.data.objects == state.data.collections == []
    assert any("injected setup failure" in message for _, message in state.reports)


@pytest.mark.parametrize("has_mesh", [False, True])
@pytest.mark.parametrize(
    "reason",
    [
        "NiTriShape (Morrowind collision subtree)",
        "BSDynamicTriShape (decode failed: Inconsistent dynamic vertex array size or attribute count)",
    ],
)
def test_cell_reports_decode_skips_once_per_file(cell_import, monkeypatch, has_mesh, reason):
    state = cell_import
    monkeypatch.setattr(
        import_cell_mod,
        "parse_and_decode_many",
        lambda *args, **kwargs: [
            BatchFileResult(
                path=state.path, meshes=[object()] if has_mesh else [], skipped=[reason]
            )
        ],
    )
    assert state.operator.execute(state.context) == ({"FINISHED"} if has_mesh else {"CANCELLED"})
    warnings = [message for levels, message in state.reports if levels == {"WARNING"}]
    assert sum("stone.nif" in message and reason in message for message in warnings) == 1
    assert len(state.data.objects) == (3 if has_mesh else 0)
    if not has_mesh:
        assert state.data.meshes == [state.existing_mesh]
        assert state.data.collections == []
