"""Phase 7 step 27 — batch import / export operator tests.

Drives the parallel parse+decode and parallel write helpers against
real on-disk NIFs (synthesised in-memory via the Phase 2 round-trip
fixture) so the threading path is actually exercised. ``bpy`` is the
conftest stub; we pass a fake ``bpy`` to :func:`materialise_batch_results`
so the headless suite never touches Blender APIs.
"""

from __future__ import annotations

import io
import os
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from nifblend.bridge.mesh_in import MeshData
from nifblend.bridge.mesh_out import mesh_data_to_bstrishape
from nifblend.format.base import ReadContext
from nifblend.format.generated.blocks import BSTriShape
from nifblend.format.generated.structs import BSStreamHeader, ExportString, Footer, Header
from nifblend.format.versions import pack_version
from nifblend.io import writer as writer_module
from nifblend.io.block_table import BlockTable, write_nif
from nifblend.ops import export_batch as export_batch_mod
from nifblend.ops import import_batch as import_batch_mod
from nifblend.ops.export_batch import (
    BatchExportItem,
    NIFBLEND_OT_export_batch,
    build_tables,
    write_tables,
)
from nifblend.ops.import_batch import (
    BatchFileResult,
    discover_nif_files,
    materialise_batch_results,
    parse_and_decode,
    parse_and_decode_many,
)

# ---- fixtures -------------------------------------------------------------


def _empty_export_string() -> ExportString:
    return ExportString(length=0, value=[])


def _sse_table(blocks: list[BSTriShape]) -> BlockTable:
    h = Header(
        version=pack_version(20, 2, 0, 7),
        endian_type=1,
        user_version=12,
        num_blocks=0,
        bs_header=BSStreamHeader(
            bs_version=100,
            author=_empty_export_string(),
            process_script=_empty_export_string(),
            export_script=_empty_export_string(),
        ),
    )
    ctx = ReadContext(version=h.version, user_version=h.user_version, bs_version=100)
    return BlockTable(header=h, blocks=list(blocks), footer=Footer(), ctx=ctx)


def _triangle(name: str) -> MeshData:
    return MeshData(
        name=name,
        positions=np.array(
            [[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0]],
            dtype=np.float32,
        ),
        triangles=np.array([[0, 1, 2]], dtype=np.uint32),
        normals=np.array([[0.0, 0.0, 1.0]] * 3, dtype=np.float32),
        uv=np.array([[0.0, 0.0], [1.0, 0.0], [0.0, 1.0]], dtype=np.float32),
    )


def _write_nif_to(path: Path, mdata: MeshData) -> None:
    table = _sse_table([mesh_data_to_bstrishape(mdata, full_precision=True)])
    sink = io.BytesIO()
    write_nif(sink, table)
    path.write_bytes(sink.getvalue())


@pytest.fixture
def nif_folder(tmp_path: Path) -> Path:
    """A folder with three valid NIFs and one bogus file."""
    (tmp_path / "sub").mkdir()
    _write_nif_to(tmp_path / "a.nif", _triangle("a_mesh"))
    _write_nif_to(tmp_path / "b.nif", _triangle("b_mesh"))
    _write_nif_to(tmp_path / "sub" / "c.nif", _triangle("c_mesh"))
    (tmp_path / "junk.nif").write_bytes(b"not a real NIF, header will fail")
    (tmp_path / "ignored.txt").write_text("ignore me")
    return tmp_path


# ---- discover_nif_files ---------------------------------------------------


def test_discover_recursive_finds_every_nif(nif_folder: Path) -> None:
    found = discover_nif_files(nif_folder, recursive=True)
    names = sorted(p.name for p in found)
    assert names == ["a.nif", "b.nif", "c.nif", "junk.nif"]


def test_discover_non_recursive_skips_subdirs(nif_folder: Path) -> None:
    found = discover_nif_files(nif_folder, recursive=False)
    names = sorted(p.name for p in found)
    assert names == ["a.nif", "b.nif", "junk.nif"]


def test_discover_rejects_non_directory(tmp_path: Path) -> None:
    f = tmp_path / "x.nif"
    f.write_bytes(b"")
    with pytest.raises(NotADirectoryError):
        discover_nif_files(f)


# ---- parse_and_decode -----------------------------------------------------


def test_parse_and_decode_returns_meshdata(nif_folder: Path) -> None:
    res = parse_and_decode(nif_folder / "a.nif")
    assert res.error is None
    assert len(res.meshes) == 1
    # Names round-trip through the BSTriShape string table is a Phase 2.9
    # follow-up; for now the bridge falls back to the block type name.
    assert res.meshes[0].name in {"a_mesh", "BSTriShape"}
    assert res.skipped == []


def test_parse_and_decode_captures_error_on_bad_file(nif_folder: Path) -> None:
    res = parse_and_decode(nif_folder / "junk.nif")
    assert res.error is not None
    assert "read failed" in res.error
    assert res.meshes == []


def test_parse_and_decode_many_preserves_order(nif_folder: Path) -> None:
    paths = [nif_folder / "b.nif", nif_folder / "a.nif", nif_folder / "junk.nif"]
    results = parse_and_decode_many(paths, max_workers=2)
    assert [r.path for r in results] == paths
    assert len(results[0].meshes) == 1
    assert len(results[1].meshes) == 1
    assert results[2].error is not None


def test_parse_and_decode_many_empty_input() -> None:
    assert parse_and_decode_many([]) == []


# ---- materialise_batch_results -------------------------------------------


class _FakeMesh:
    def __init__(self, name: str) -> None:
        self.name = name


class _FakeObj:
    def __init__(self, mesh: _FakeMesh) -> None:
        self.name = mesh.name
        self.data = mesh


class _FakeCollection:
    def __init__(self, name: str = "Scene") -> None:
        self.name = name
        self.objects = SimpleNamespace(linked=[], link=lambda o: self.objects.linked.append(o))
        self.children = SimpleNamespace(linked=[], link=lambda c: self.children.linked.append(c))


class _FakeMeshes:
    def new(self, name: str) -> _FakeMesh:
        return _FakeMesh(name)


class _FakeObjects:
    def __init__(self) -> None:
        self.created = []

    def new(self, name: str, data: _FakeMesh) -> _FakeObj:
        obj = _FakeObj(data)
        self.created.append(obj)
        return obj


class _FakeCollections:
    def __init__(self) -> None:
        self.created: list[_FakeCollection] = []

    def new(self, name: str) -> _FakeCollection:
        c = _FakeCollection(name)
        self.created.append(c)
        return c


def _fake_bpy_for_materialise() -> SimpleNamespace:
    """Build a stand-in for ``bpy`` that satisfies materialise_batch_results.

    Only the surface :func:`mesh_data_to_blender` and
    :func:`materialise_batch_results` actually touch is implemented.
    """
    scene_collection = _FakeCollection("Scene")
    scene = SimpleNamespace(collection=scene_collection)
    fake = SimpleNamespace(
        context=SimpleNamespace(scene=scene),
        data=SimpleNamespace(
            meshes=_FakeMeshes(),
            objects=_FakeObjects(),
            collections=_FakeCollections(),
        ),
    )
    fake.data.user_map = lambda: {
        item: set()
        for kind in ("meshes", "objects", "collections")
        for item in getattr(getattr(fake.data, kind), "created", [])
    }

    def batch_remove(*, ids):
        for collection in [scene_collection, *fake.data.collections.created]:
            collection.objects.linked[:] = [
                obj for obj in collection.objects.linked if obj not in ids
            ]
            collection.children.linked[:] = [
                child for child in collection.children.linked if child not in ids
            ]
        for kind in ("meshes", "objects", "collections"):
            items = getattr(getattr(fake.data, kind), "created", [])
            items[:] = [item for item in items if item not in ids]

    fake.data.batch_remove = batch_remove
    return fake


def test_materialise_creates_one_collection_per_file(nif_folder: Path) -> None:
    results = parse_and_decode_many([nif_folder / "a.nif", nif_folder / "b.nif"], max_workers=2)
    fake = _fake_bpy_for_materialise()
    # mesh_data_to_blender expects a richer mesh API; stub it out.
    fake.data.meshes = SimpleNamespace(new=lambda name: _StubMesh(name))
    imported, errors = materialise_batch_results(results, bpy=fake)
    assert imported == 2
    assert errors == []
    assert [c.name for c in fake.data.collections.created] == ["a", "b"]
    # Each collection received exactly one object.
    assert all(len(c.objects.linked) == 1 for c in fake.data.collections.created)


@pytest.mark.parametrize("collection_per_file", [False, True])
def test_materialise_rolls_back_failed_file_and_continues(monkeypatch, collection_per_file):
    fake = _fake_bpy_for_materialise()
    fake.data.meshes.created = []
    existing = _FakeMesh("Existing orphan")
    fake.data.meshes.created.append(existing)

    def materialise(data, *, bpy):
        mesh = _FakeMesh(data.name)
        bpy.data.meshes.created.append(mesh)
        if data.name == "bad_second":
            raise ValueError("injected second mesh failure")
        return mesh

    monkeypatch.setattr(import_batch_mod, "mesh_data_to_blender", materialise)
    results = [
        BatchFileResult(path=Path("good.nif"), meshes=[_triangle("good")]),
        BatchFileResult(
            path=Path("bad.nif"), meshes=[_triangle("bad_first"), _triangle("bad_second")]
        ),
        BatchFileResult(path=Path("later.nif"), meshes=[_triangle("later")]),
    ]
    count, errors = materialise_batch_results(
        results, bpy=fake, collection_per_file=collection_per_file
    )
    assert count == 2
    assert len(errors) == 1 and "bad.nif" in errors[0]
    assert "injected second mesh failure" in errors[0]
    assert [obj.name for obj in fake.data.objects.created] == ["good", "later"]
    assert fake.data.meshes.created[0] is existing
    assert [mesh.name for mesh in fake.data.meshes.created] == ["Existing orphan", "good", "later"]
    if collection_per_file:
        assert [collection.name for collection in fake.data.collections.created] == [
            "good",
            "later",
        ]
    else:
        assert [obj.name for obj in fake.context.scene.collection.objects.linked] == [
            "good",
            "later",
        ]


@pytest.mark.parametrize("collection_per_file", [False, True])
def test_materialise_preserves_distinct_source_transforms(monkeypatch, collection_per_file):
    fake = _fake_bpy_for_materialise()
    monkeypatch.setattr(
        import_batch_mod, "mesh_data_to_blender", lambda data, **kwargs: _FakeMesh(data.name)
    )
    worlds = [
        np.array([[0, -2, 0, 10], [2, 0, 0, 20], [0, 0, 2, 30], [0, 0, 0, 1]]),
        np.array([[1, 0, 0, -3], [0, 1, 0, 4], [0, 0, 1, 5], [0, 0, 0, 1]]),
    ]
    result = BatchFileResult(
        path=Path("placed.nif"),
        meshes=[_triangle("first"), _triangle("second")],
        world_transforms=worlds,
    )
    count, errors = materialise_batch_results(
        [result], bpy=fake, collection_per_file=collection_per_file
    )
    assert count == 2 and not errors
    for obj, world in zip(fake.data.objects.created, worlds, strict=True):
        np.testing.assert_array_equal(np.array(obj.matrix_world).T, world)


@pytest.mark.parametrize("transform_count", [1, 3])
def test_materialise_rolls_back_misaligned_transforms(monkeypatch, transform_count):
    fake = _fake_bpy_for_materialise()
    monkeypatch.setattr(
        import_batch_mod, "mesh_data_to_blender", lambda data, **kwargs: _FakeMesh(data.name)
    )
    result = BatchFileResult(
        path=Path("misaligned.nif"),
        meshes=[_triangle("first"), _triangle("second")],
        world_transforms=[np.eye(4)] * transform_count,
    )
    count, errors = materialise_batch_results([result], bpy=fake)
    assert count == 0 and len(errors) == 1
    assert "materialisation failed" in errors[0]
    assert fake.data.objects.created == fake.data.collections.created == []


@pytest.fixture
def batch_operator(monkeypatch):
    fake = _fake_bpy_for_materialise()
    fake.data.meshes.created = [_FakeMesh("Existing orphan")]
    existing = fake.data.meshes.created[0]
    calls = []

    def materialise(data, *, bpy):
        calls.append(data.name)
        mesh = _FakeMesh(data.name)
        bpy.data.meshes.created.append(mesh)
        if data.name == "bad_second":
            raise ValueError("injected second mesh failure")
        return mesh

    results = [
        BatchFileResult(path=Path("good.nif"), meshes=[_triangle("good")]),
        BatchFileResult(
            path=Path("bad.nif"), meshes=[_triangle("bad_first"), _triangle("bad_second")]
        ),
        BatchFileResult(path=Path("later.nif"), meshes=[_triangle("later")]),
    ]
    monkeypatch.setattr(import_batch_mod.bpy, "data", fake.data, raising=False)
    monkeypatch.setattr(import_batch_mod.bpy, "context", fake.context, raising=False)
    monkeypatch.setattr(import_batch_mod, "mesh_data_to_blender", materialise)
    monkeypatch.setattr(
        import_batch_mod,
        "discover_nif_files",
        lambda *args, **kwargs: [res.path for res in results],
    )
    monkeypatch.setattr(import_batch_mod, "parse_and_decode_many", lambda *args, **kwargs: results)
    operator = import_batch_mod.NIFBLEND_OT_import_batch()
    operator.directory = "fixture"
    operator.recursive = False
    operator.collection_per_file = True
    operator.max_workers = 0
    reports = []
    operator.report = lambda levels, message: reports.append((levels, message))
    return SimpleNamespace(
        fake=fake,
        operator=operator,
        reports=reports,
        results=results,
        existing=existing,
        calls=calls,
    )


def test_batch_operator_preserves_successes_and_reports_failed_file(batch_operator):
    state = batch_operator
    assert state.operator.execute(state.fake.context) == {"FINISHED"}
    assert [obj.name for obj in state.fake.data.objects.created] == ["good", "later"]
    assert any(levels == {"WARNING"} and "bad.nif" in message for levels, message in state.reports)
    assert any(
        levels == {"INFO"} and "Imported 2 mesh(es)" in message for levels, message in state.reports
    )


def test_batch_all_failed_cancels_without_residue(batch_operator):
    state = batch_operator
    state.results[:] = [state.results[1]]
    assert state.operator.execute(state.fake.context) == {"CANCELLED"}
    assert state.fake.data.meshes.created == [state.existing]
    assert state.fake.data.objects.created == state.fake.data.collections.created == []
    assert not any("Imported" in message for _, message in state.reports)


@pytest.mark.parametrize("persistent", [False, True])
def test_batch_cleanup_failure_aborts_and_attempts_outer_rollback(
    batch_operator, monkeypatch, persistent
):
    state = batch_operator
    original = state.fake.data.batch_remove
    cleanup_calls = 0

    def fail_cleanup(*, ids):
        nonlocal cleanup_calls
        cleanup_calls += 1
        if persistent or cleanup_calls == 1:
            raise RuntimeError("injected cleanup failure")
        original(ids=ids)

    monkeypatch.setattr(state.fake.data, "batch_remove", fail_cleanup)
    assert state.operator.execute(state.fake.context) == {"CANCELLED"}
    assert cleanup_calls == 2
    assert "later" not in state.calls
    assert any(
        "injected cleanup failure" in message and "injected second mesh failure" in message
        for _, message in state.reports
    )
    if persistent:
        assert any("partial data" in message for _, message in state.reports)
    else:
        assert state.fake.data.meshes.created == [state.existing]
        assert state.fake.data.objects.created == state.fake.data.collections.created == []


@pytest.mark.parametrize("stage", ["discovery", "parse", "inventory"])
def test_batch_setup_errors_cancel_cleanly(batch_operator, monkeypatch, stage):
    state = batch_operator

    def fail(*args, **kwargs):
        raise ValueError("injected setup failure")

    owner, name = {
        "discovery": (import_batch_mod, "discover_nif_files"),
        "parse": (import_batch_mod, "parse_and_decode_many"),
        "inventory": (state.fake.data, "user_map"),
    }[stage]
    monkeypatch.setattr(owner, name, fail)
    assert state.operator.execute(state.fake.context) == {"CANCELLED"}
    assert state.fake.data.meshes.created == [state.existing]
    assert not state.calls
    assert any("injected setup failure" in message for _, message in state.reports)


def test_batch_edit_mode_rejected_before_discovery(batch_operator, monkeypatch):
    state = batch_operator
    state.fake.context.mode = "EDIT_MESH"

    def unexpected_discovery(*args, **kwargs):
        pytest.fail("Must reject before discovery")

    monkeypatch.setattr(import_batch_mod, "discover_nif_files", unexpected_discovery)
    assert state.operator.execute(state.fake.context) == {"CANCELLED"}
    with pytest.raises(RuntimeError, match="Object Mode"):
        materialise_batch_results(state.results, bpy=state.fake)
    assert state.fake.context.mode == "EDIT_MESH"
    assert not state.calls


def test_materialise_aggregates_errors(nif_folder: Path) -> None:
    results = parse_and_decode_many([nif_folder / "junk.nif"])
    fake = _fake_bpy_for_materialise()
    fake.data.meshes = SimpleNamespace(new=lambda name: _StubMesh(name))
    imported, errors = materialise_batch_results(results, bpy=fake)
    assert imported == 0
    assert len(errors) == 1
    assert "junk.nif" in errors[0]


# ---- export side: build_tables + write_tables ----------------------------


class _StubMesh:
    """Stand-in for ``bpy.types.Mesh`` that exposes ``mesh_data_to_blender``'s API."""

    def __init__(self, name: str) -> None:
        self.name = name
        self.uv_layers = SimpleNamespace(
            new=lambda **kw: SimpleNamespace(
                data=SimpleNamespace(foreach_set=lambda *a, **kw: None)
            )
        )
        self.color_attributes = SimpleNamespace(
            new=lambda **kw: SimpleNamespace(
                data=SimpleNamespace(foreach_set=lambda *a, **kw: None)
            )
        )

    def from_pydata(self, *_a, **_kw) -> None: ...
    def normals_split_custom_set(self, *_a, **_kw) -> None: ...
    def update(self) -> None: ...


def test_build_tables_emits_one_per_selected_mesh(tmp_path: Path) -> None:
    a = SimpleNamespace(
        type="MESH",
        name="alpha",
        data=_make_export_meshdata("alpha"),
    )
    b = SimpleNamespace(
        type="MESH",
        name="beta",
        data=_make_export_meshdata("beta"),
    )
    not_mesh = SimpleNamespace(type="ARMATURE", name="rig", data=None)
    items = build_tables([a, not_mesh, b], tmp_path)
    assert [i.path.name for i in items] == ["alpha.nif", "beta.nif"]
    assert all(isinstance(i.table, BlockTable) for i in items)
    assert all(len(i.table.blocks) == 1 for i in items)


def test_write_tables_writes_files_in_parallel(tmp_path: Path) -> None:
    a = SimpleNamespace(type="MESH", name="alpha", data=_make_export_meshdata("alpha"))
    b = SimpleNamespace(type="MESH", name="beta", data=_make_export_meshdata("beta"))
    items = build_tables([a, b], tmp_path)
    results = write_tables(items, max_workers=2)
    assert all(r.error is None for r in results)
    assert all(r.bytes_written > 0 for r in results)
    assert (tmp_path / "alpha.nif").is_file()
    assert (tmp_path / "beta.nif").is_file()
    # Round-trip the freshly-written files through the import side.
    re_results = parse_and_decode_many(
        [tmp_path / "alpha.nif", tmp_path / "beta.nif"], max_workers=2
    )
    # Two single-mesh files round-tripped successfully; name preservation
    # through the string table is a known Phase 2.9 follow-up.
    assert all(len(r.meshes) == 1 for r in re_results)
    assert all(r.error is None for r in re_results)


def test_write_tables_creates_output_dir(tmp_path: Path) -> None:
    nested = tmp_path / "deeply" / "nested"
    a = SimpleNamespace(type="MESH", name="alpha", data=_make_export_meshdata("alpha"))
    items = build_tables([a], nested)
    results = write_tables(items)
    assert results[0].error is None
    assert (nested / "alpha.nif").is_file()


def test_write_tables_empty_input_returns_empty_list() -> None:
    assert write_tables([]) == []


@pytest.mark.parametrize("existing", [False, True])
def test_write_tables_serialization_failure_preserves_destination(tmp_path: Path, existing: bool):
    path = tmp_path / "existing.nif"
    if existing:
        _write_nif_to(path, _triangle("original"))
    original = path.read_bytes() if existing else None
    shape = mesh_data_to_bstrishape(_triangle("replacement"), full_precision=True)
    shape.num_vertices = 65536
    results = write_tables([BatchExportItem(path=path, table=_sse_table([shape]))])
    assert results[0].error is not None
    assert "write failed" in results[0].error
    assert results[0].bytes_written == 0
    assert (path.read_bytes() if path.exists() else None) == original
    assert list(tmp_path.iterdir()) == ([path] if existing else [])


@pytest.mark.parametrize("existing", [False, True])
def test_write_tables_replacement_failure_preserves_destination(tmp_path, monkeypatch, existing):
    path = tmp_path / "out.nif"
    if existing:
        _write_nif_to(path, _triangle("original"))
    original = path.read_bytes() if existing else None
    table = _sse_table([mesh_data_to_bstrishape(_triangle("replacement"), full_precision=True)])

    def fail_replace(*args):
        raise OSError("injected replacement failure")

    monkeypatch.setattr(writer_module.os, "replace", fail_replace)
    result = write_tables([BatchExportItem(path, table)])[0]
    assert "injected replacement failure" in result.error
    assert result.bytes_written == 0
    assert (path.read_bytes() if path.exists() else None) == original
    assert list(tmp_path.iterdir()) == ([path] if existing else [])


def test_write_tables_no_overwrite_preserves_existing_file(tmp_path):
    path = tmp_path / "out.nif"
    _write_nif_to(path, _triangle("original"))
    original = path.read_bytes()
    table = _sse_table([mesh_data_to_bstrishape(_triangle("replacement"), full_precision=True)])
    result = write_tables([BatchExportItem(path, table)], overwrite=False)[0]
    assert result.error is not None
    assert result.bytes_written == 0
    assert path.read_bytes() == original
    assert list(tmp_path.iterdir()) == [path]


@pytest.mark.parametrize("alias", ["same", "relative", "case"])
def test_write_tables_rejects_duplicate_destinations(tmp_path, monkeypatch, alias):
    if alias == "case" and os.path.normcase("OUT.NIF") != os.path.normcase("out.nif"):
        pytest.skip("case-insensitive path normalization is platform-specific")
    path = tmp_path / "out.nif"
    other = tmp_path / "other.nif"
    _write_nif_to(path, _triangle("original"))
    original = path.read_bytes()
    monkeypatch.chdir(tmp_path)
    duplicate = {"same": path, "relative": Path("out.nif"), "case": tmp_path / "OUT.NIF"}[alias]
    items = [
        BatchExportItem(
            target, _sse_table([mesh_data_to_bstrishape(_triangle("mesh"), full_precision=True)])
        )
        for target in (path, other, duplicate)
    ]
    results = write_tables(items, max_workers=3)
    assert [result.path for result in results] == [item.path for item in items]
    for index in (0, 2):
        assert "duplicate destination" in results[index].error
        assert results[index].bytes_written == 0
    assert results[1].error is None
    assert results[1].bytes_written == other.stat().st_size
    assert path.read_bytes() == original
    assert set(tmp_path.iterdir()) == {path, other}


def test_execute_batch_no_overwrite_detects_file_created_during_serialization(
    tmp_path, monkeypatch
):
    path = tmp_path / "mesh.nif"
    original_writer = export_batch_mod.write_nif

    def write_with_competitor(stream, table):
        path.write_bytes(b"concurrent output")
        original_writer(stream, table)

    monkeypatch.setattr(export_batch_mod, "write_nif", write_with_competitor)
    operator = NIFBLEND_OT_export_batch()
    operator.directory = str(tmp_path)
    operator.overwrite = False
    operator.max_workers = 2
    reports = []
    operator.report = lambda level, message: reports.append((level, message))
    context = SimpleNamespace(
        selected_objects=[
            SimpleNamespace(type="MESH", name="mesh", data=_make_export_meshdata("mesh"))
        ]
    )
    assert operator.execute(context) == {"CANCELLED"}
    assert any("write failed" in message for _, message in reports)
    assert path.read_bytes() == b"concurrent output"
    assert list(tmp_path.iterdir()) == [path]


def test_execute_batch_build_failure_preserves_destination(tmp_path, monkeypatch):
    path = tmp_path / "mesh.nif"
    _write_nif_to(path, _triangle("original"))
    original = path.read_bytes()

    def fail_build(*args, **kwargs):
        raise ValueError("injected build failure")

    monkeypatch.setattr(export_batch_mod, "build_tables", fail_build)
    operator = NIFBLEND_OT_export_batch()
    operator.directory = str(tmp_path)
    operator.overwrite = True
    operator.max_workers = 2
    reports = []
    operator.report = lambda level, message: reports.append((level, message))
    context = SimpleNamespace(selected_objects=[SimpleNamespace(type="MESH", name="mesh")])
    assert operator.execute(context) == {"CANCELLED"}
    assert any(level == {"ERROR"} and "injected" in message for level, message in reports)
    assert path.read_bytes() == original
    assert list(tmp_path.iterdir()) == [path]


# ---- export-side helpers --------------------------------------------------


def _make_export_meshdata(name: str) -> SimpleNamespace:
    """Build a fake ``bpy.types.Mesh`` matching what ``mesh_data_from_blender`` reads.

    The export bridge consumes the mesh through the public ``foreach_get``
    API; rather than mock all of that, we pre-build a real ``MeshData``
    here and substitute the Blender side with a wrapper that returns it.

    The simpler and less brittle path: drive ``build_tables`` with a real
    mesh-shaped object whose ``data`` attribute is a sentinel carrying the
    ``MeshData`` directly. We rebind the bridge entry point on the
    ``export_nif`` module for the test.
    """
    return _PreBuiltMeshData(_triangle(name))


class _PreBuiltMeshData:
    """Carries a MeshData payload that ``mesh_data_from_blender`` won't touch.

    ``build_tables`` -> ``build_export_table`` calls
    ``mesh_data_from_blender(obj.data, name=obj.name)``; we replace
    ``mesh_data_from_blender`` in ``nifblend.ops.export_nif`` (the module
    ``build_export_table`` looks it up from) below to pull the payload back
    out instead of running the full bridge (which would require a real bpy
    mesh).
    """

    def __init__(self, mdata: MeshData) -> None:
        self.payload = mdata


@pytest.fixture(autouse=True)
def _patch_mesh_data_from_blender(monkeypatch: pytest.MonkeyPatch) -> None:
    """Route ``mesh_data_from_blender`` through the pre-built MeshData payload."""
    from nifblend.bridge import mesh_out
    from nifblend.ops import export_nif

    def _fake(data: object, *, name: str | None = None) -> MeshData:
        if isinstance(data, _PreBuiltMeshData):
            return data.payload
        return mesh_out.mesh_data_from_blender(data, name=name)

    monkeypatch.setattr(export_nif, "mesh_data_from_blender", _fake)
