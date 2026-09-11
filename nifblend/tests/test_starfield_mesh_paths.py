"""Loose and packed geometry share exact-path and namespace resolution rules."""

from types import SimpleNamespace

import pytest

from nifblend.bridge.external_assets import PrefsExternalAssetResolver, mesh_path_candidates
from nifblend.bridge.games import starfield_archive as staging
from nifblend.format.generated.blocks import BSGeometry


@pytest.mark.parametrize("mode", ["STRICT", "CASE_INSENSITIVE", "FUZZY_LOOSEN_ROOT"])
@pytest.mark.parametrize(
    "reference",
    [
        "swaliens/mask",
        "swaliens/mask.mesh",
        "Data\\geometries\\swaliens\\mask.mesh",
        "geometries/swaliens/mask",
    ],
)
def test_starfield_geometry_namespace(tmp_path, reference, mode):
    target = tmp_path / "geometries/swaliens/mask.mesh"
    target.parent.mkdir(parents=True)
    target.write_bytes(b"mesh")
    resolver = PrefsExternalAssetResolver(data_root=str(tmp_path), mode=mode)
    assert resolver.resolve_mesh(reference) == target
    assert resolver.resolve_material("swaliens/mask") is None
    assert resolver.resolve_texture("swaliens/mask") is None


@pytest.mark.parametrize("direct", ["swaliens/mask", "swaliens/mask.mesh"])
def test_starfield_direct_path_precedes_namespace(tmp_path, direct):
    canonical = tmp_path / "geometries/swaliens/mask.mesh"
    canonical.parent.mkdir(parents=True)
    canonical.write_bytes(b"canonical")
    target = tmp_path / direct
    target.parent.mkdir(parents=True)
    target.write_bytes(b"direct")
    resolver = PrefsExternalAssetResolver(data_root=str(tmp_path))
    assert resolver.resolve_mesh("swaliens/mask") == target


def test_starfield_extra_geometry_root(tmp_path):
    target = tmp_path / "extra/Geometries/SWAliens/Mask.mesh"
    target.parent.mkdir(parents=True)
    target.write_bytes(b"mesh")
    resolver = PrefsExternalAssetResolver(
        data_root=str(tmp_path / "missing"),
        mode="FUZZY_LOOSEN_ROOT",
        extra_roots=(str(tmp_path / "extra"),),
    )
    assert resolver.resolve_mesh("swaliens/mask") == target


@pytest.mark.parametrize(
    "reference", ["", "../mask", "swaliens/../../mask", "C:\\mask", "swaliens/mask:stream"]
)
def test_starfield_mesh_candidates_reject_unsafe(reference):
    assert mesh_path_candidates(reference) == ()


@pytest.mark.parametrize(
    "reference,expected",
    [
        ("swaliens/mask", ("swaliens/mask", "swaliens/mask.mesh", "geometries/swaliens/mask.mesh")),
        ("swaliens/mask.mesh", ("swaliens/mask.mesh", "geometries/swaliens/mask.mesh")),
        (
            "Data\\geometries\\swaliens\\mask",
            ("geometries/swaliens/mask", "geometries/swaliens/mask.mesh"),
        ),
        ("geometries/swaliens/mask.mesh", ("geometries/swaliens/mask.mesh",)),
        ("swaliens/mask.nif", ("swaliens/mask.nif",)),
    ],
)
def test_starfield_mesh_candidate_order(reference, expected):
    assert mesh_path_candidates(reference) == expected


def test_starfield_mesh_does_not_substitute_basename(tmp_path):
    target = tmp_path / "geometries/unrelated/mask.mesh"
    target.parent.mkdir(parents=True)
    target.write_bytes(b"wrong model")
    resolver = PrefsExternalAssetResolver(data_root=str(tmp_path), mode="FUZZY_LOOSEN_ROOT")
    assert resolver.resolve_mesh("swaliens/mask") is None


@pytest.mark.parametrize(
    "reference", ["../mask", "C:\\mask", "swaliens/mask:stream", "swaliens/missing"]
)
def test_starfield_archive_invalid_or_missing_geometry_publishes_nothing(
    tmp_path, monkeypatch, reference
):
    payloads = {"meshes/test.nif": b"", "geometries/swaliens/mask.mesh": b"valid first dependency"}
    table = SimpleNamespace(
        ctx=SimpleNamespace(version=0x14020007, user_version=12, bs_version=173),
        blocks=[BSGeometry(flags=14)],
    )
    monkeypatch.setattr(staging, "read_nif", lambda stream: table)
    monkeypatch.setattr(staging, "compute_world_transforms", lambda table: {0: None})
    monkeypatch.setattr(
        staging,
        "bsgeometry_mesh_refs",
        lambda block: [
            SimpleNamespace(has_mesh=True, mesh_path="swaliens/mask"),
            SimpleNamespace(has_mesh=True, mesh_path=reference),
        ],
    )
    archive = SimpleNamespace(entries=payloads, read=payloads.__getitem__)
    with pytest.raises(ValueError):
        staging.stage_starfield_model(
            [archive], "meshes/test.nif", tmp_path, import_materials=False
        )
    assert not any(tmp_path.iterdir())


@pytest.mark.parametrize("direct", [None, "swaliens/mask", "swaliens/mask.mesh"])
def test_starfield_archive_stages_canonical_or_preferred_direct_path(tmp_path, monkeypatch, direct):
    payloads = {"meshes/test.nif": b"", "geometries/swaliens/mask.mesh": b"canonical"}
    if direct:
        payloads[direct] = b"direct"
    table = SimpleNamespace(
        ctx=SimpleNamespace(version=0x14020007, user_version=12, bs_version=173),
        blocks=[BSGeometry(flags=14)],
    )
    monkeypatch.setattr(staging, "read_nif", lambda stream: table)
    monkeypatch.setattr(staging, "compute_world_transforms", lambda table: {0: None})
    monkeypatch.setattr(
        staging,
        "bsgeometry_mesh_refs",
        lambda block: [SimpleNamespace(has_mesh=True, mesh_path="SWAliens\\Mask")],
    )
    archive = SimpleNamespace(entries=payloads, read=payloads.__getitem__)
    staging.stage_starfield_model([archive], "meshes/test.nif", tmp_path, import_materials=False)
    expected = direct or "geometries/swaliens/mask.mesh"
    resolver = PrefsExternalAssetResolver(data_root=str(tmp_path))
    assert resolver.resolve_mesh("swaliens/mask") == tmp_path / expected
    assert (tmp_path / expected).read_bytes() == payloads[expected]
    assert sorted(
        path.relative_to(tmp_path).as_posix() for path in tmp_path.rglob("*") if path.is_file()
    ) == sorted(["meshes/test.nif", expected])
