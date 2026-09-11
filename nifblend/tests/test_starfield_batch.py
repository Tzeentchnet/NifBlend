"""Starfield folder import uses the external decoder without worker-side RNA."""

import threading
from types import SimpleNamespace

import numpy as np
import pytest

from nifblend.bridge.external_assets import PrefsExternalAssetResolver
from nifblend.bridge.games.starfield import decode_external_mesh
from nifblend.bridge.mesh_in import bsgeometry_mesh_refs
from nifblend.format.base import ReadContext
from nifblend.format.generated.blocks import BSGeometry, BSSkinInstance, NiNode, SkinAttach
from nifblend.format.generated.structs import Footer, Matrix33, SizedString, Vector3
from nifblend.format.starfield_mesh import StarfieldMeshData, write_starfield_mesh
from nifblend.ops import import_batch


@pytest.fixture
def starfield_folder(tmp_path, monkeypatch):
    source = StarfieldMeshData(
        magic=2,
        scale=2,
        num_weights_per_vertex=2,
        positions=np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0]], dtype=np.float32),
        triangles=np.array([[0, 1, 2]], dtype=np.uint32),
        uv=np.array([[0, 0], [1, 0], [0, 1]], dtype=np.float32),
        normals=np.array([[0, 0, 1]] * 3, dtype=np.float32),
        bone_indices=np.array([[0, 1]] * 3, dtype=np.uint16),
        bone_weights=np.array([[1, 0], [0.5, 0.5], [0, 1]], dtype=np.float32),
    )
    for name in ("first", "third"):
        with (tmp_path / f"{name}.mesh").open("wb") as stream:
            write_starfield_mesh(stream, source)
    slots = []
    for name in ("first", "", "third", ""):
        slots.append(
            SimpleNamespace(
                has_mesh=int(bool(name)),
                mesh=SimpleNamespace(
                    mesh_path=SizedString(value=list(name.encode())),
                    num_verts=3,
                    indices_size=3,
                    flags=0x80000000,
                ),
            )
        )
    shape = BSGeometry(
        meshes=slots,
        skin=2,
        extra_data_list=[3],
        translation=Vector3(2, 3, 4),
        rotation=Matrix33(m11=1, m22=1, m33=1),
        scale=2,
    )
    table = SimpleNamespace(
        blocks=[
            NiNode(
                children=[1],
                translation=Vector3(10, 20, 30),
                rotation=Matrix33(m12=-1, m21=1, m33=1),
                scale=1,
            ),
            shape,
            BSSkinInstance(bones=[-1, -1]),
            SkinAttach(bones=[SizedString(value=list(name)) for name in (b"Chest", b"Arm")]),
        ],
        footer=Footer(roots=[0]),
        ctx=ReadContext(version=0x14020007, user_version=12, bs_version=175),
    )
    path = tmp_path / "external.nif"
    path.write_bytes(b"")
    monkeypatch.setattr(import_batch, "read_nif", lambda _: table)
    return SimpleNamespace(path=path, root=tmp_path, table=table, shape=shape)


def test_starfield_batch_decodes_slots_placement_and_skin_on_workers(starfield_folder, monkeypatch):
    state = starfield_folder
    original = import_batch.walk_bsgeometry_external
    threads = []

    def decode(*args, **kwargs):
        threads.append(threading.get_ident())
        return original(*args, **kwargs)

    monkeypatch.setattr(import_batch, "walk_bsgeometry_external", decode)
    result = import_batch.parse_and_decode_many(
        [state.path], max_workers=2, starfield_data=str(state.root)
    )[0]
    assert threads and all(thread != threading.get_ident() for thread in threads)
    assert result.error is None
    assert len(result.meshes) == 2
    assert [item.lod_index for item in result.starfield_meshes.values()] == [0, 2]
    refs = bsgeometry_mesh_refs(state.shape)
    expected = decode_external_mesh(refs[0], resolver=PrefsExternalAssetResolver(str(state.root)))
    for index, (mesh, world) in enumerate(result.iter_meshes()):
        for attr in ("positions", "triangles", "uv", "normals", "bone_indices", "bone_weights"):
            np.testing.assert_array_equal(getattr(mesh, attr), getattr(expected.mesh, attr))
        np.testing.assert_array_equal(
            world, [[0, -2, 0, 7], [2, 0, 0, 22], [0, 0, 2, 34], [0, 0, 0, 1]]
        )
        metadata = result.starfield_meshes[index]
        assert metadata.refs == refs
        assert metadata.bone_names == ["Chest", "Arm"]
        assert metadata.version == (0x14020007, 12, 175)
        np.testing.assert_array_equal(metadata.skin.bone_indices, [0, 0, 1, 1])
        np.testing.assert_array_equal(metadata.skin.vertex_indices, [0, 1, 1, 2])
    assert any("materials and external skeletons" in reason for reason in result.skipped)


@pytest.mark.parametrize("failure", ["missing", "corrupt", "traversal"])
def test_starfield_batch_retains_good_lod_after_sidecar_failure(starfield_folder, failure):
    state = starfield_folder
    if failure == "missing":
        (state.root / "first.mesh").unlink()
    elif failure == "corrupt":
        (state.root / "first.mesh").write_bytes(b"invalid sidecar")
    else:
        state.shape.meshes[0].mesh.mesh_path.value = list(b"../first.mesh")
    result = import_batch.parse_and_decode(state.path, starfield_data=str(state.root))
    assert result.error is None
    assert len(result.meshes) == len(result.world_transforms) == 1
    assert list(result.starfield_meshes) == [0]
    assert result.starfield_meshes[0].lod_index == 2
    assert any("unresolved" in reason or "failed to decode" in reason for reason in result.skipped)


@pytest.mark.parametrize(
    "invalid", ["non_starfield", "empty", "duplicate_palette", "missing_palette"]
)
def test_starfield_batch_rejects_unsupported_or_ambiguous_sources(starfield_folder, invalid):
    state = starfield_folder
    if invalid == "non_starfield":
        state.table.ctx.bs_version = 155
    elif invalid == "empty":
        state.shape.meshes = []
    elif invalid == "duplicate_palette":
        state.table.blocks[3].bones *= 2
    else:
        state.shape.skin = -1
    result = import_batch.parse_and_decode(state.path, starfield_data=str(state.root))
    assert not result.meshes and not result.starfield_meshes
    assert result.skipped


def test_starfield_batch_reports_unconfigured_data_root(tmp_path, monkeypatch):
    path = tmp_path / "external.nif"
    path.write_bytes(b"")
    table = SimpleNamespace(
        blocks=[BSGeometry()],
        footer=Footer(roots=[]),
        ctx=ReadContext(version=0x14020007, user_version=12, bs_version=175),
    )
    monkeypatch.setattr(import_batch, "read_nif", lambda _: table)
    result = import_batch.parse_and_decode(path)
    assert result.error is None
    assert not result.meshes
    assert any("Starfield Data root is not configured" in reason for reason in result.skipped)


def test_starfield_batch_metadata_stays_aligned_with_inline_geometry(starfield_folder, monkeypatch):
    state = starfield_folder
    inline = object()
    decoded = object()
    state.table.blocks.append(inline)
    state.table.blocks.append(state.shape)
    monkeypatch.setattr(
        import_batch, "_decode_block", lambda block, _: decoded if block is inline else None
    )
    result = import_batch.parse_and_decode(state.path, starfield_data=str(state.root))
    assert len(result.meshes) == 5
    assert result.meshes[2] is decoded
    assert list(result.starfield_meshes) == [0, 1, 3, 4]
    assert [item.lod_index for item in result.starfield_meshes.values()] == [0, 2, 0, 2]
    assert result.world_transforms[2:] == [None, None, None]


@pytest.mark.parametrize("failure", ["missing", "corrupt"])
def test_starfield_batch_all_failed_sidecars_leave_no_geometry(starfield_folder, failure):
    state = starfield_folder
    for name in ("first.mesh", "third.mesh"):
        if failure == "missing":
            (state.root / name).unlink()
        else:
            (state.root / name).write_bytes(b"invalid")
    result = import_batch.parse_and_decode(state.path, starfield_data=str(state.root))
    assert not result.meshes and not result.world_transforms and not result.starfield_meshes
    assert len(result.skipped) >= 2


def test_starfield_folder_snapshots_preferences_before_worker_decode(starfield_folder, monkeypatch):
    state = starfield_folder
    main_thread = threading.get_ident()
    accesses = []

    class Preferences:
        @property
        def starfield_data(self):
            accesses.append(threading.get_ident())
            return str(state.root)

        @property
        def texture_resolution_mode(self):
            accesses.append(threading.get_ident())
            return "STRICT"

    monkeypatch.setattr(import_batch, "get_prefs", lambda _: Preferences())
    results = []

    def materialise(decoded, **kwargs):
        assert threading.get_ident() == main_thread
        results.extend(decoded)
        return sum(len(result.meshes) for result in decoded), []

    monkeypatch.setattr(import_batch, "materialise_batch_results", materialise)
    operator = import_batch.NIFBLEND_OT_import_batch()
    operator.directory = str(state.root)
    operator.recursive = False
    operator.max_workers = 2
    operator.collection_per_file = True
    operator.report = lambda *_: None
    assert operator._execute(SimpleNamespace()) == {"FINISHED"}
    assert accesses and set(accesses) == {main_thread}
    assert len(results) == 1 and len(results[0].meshes) == 2
