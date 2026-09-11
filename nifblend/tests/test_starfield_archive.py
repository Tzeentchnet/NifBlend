"""Staging contracts independent of local game assets."""

from types import SimpleNamespace

import pytest

from nifblend.bridge.games import starfield_archive as staging
from nifblend.format.generated.blocks import BSGeometry


def test_starfield_archive_dependency_preflight(tmp_path, monkeypatch):
    archive = SimpleNamespace(entries={"meshes/test.nif": None}, read=lambda name: b"")
    table = SimpleNamespace(
        ctx=SimpleNamespace(version=0x14020007, user_version=12, bs_version=173),
        blocks=[BSGeometry(flags=512)],
    )
    monkeypatch.setattr(staging, "read_nif", lambda stream: table)
    monkeypatch.setattr(staging, "compute_world_transforms", lambda table: {0: None})
    monkeypatch.setattr(
        staging, "find_starfield_material_path", lambda *args: "materials/missing.mat"
    )
    with pytest.raises(ValueError, match="Missing packed dependency"):
        staging.stage_starfield_model([archive], "meshes/test.nif", tmp_path / "out")
    assert not (tmp_path / "out").exists()


@pytest.mark.parametrize("material_payload", [None, b"unsupported material"])
def test_starfield_archive_geometry_only_skips_materials(tmp_path, monkeypatch, material_payload):
    payloads = {"meshes/test.nif": b""}
    if material_payload is not None:
        payloads["materials/test.mat"] = material_payload
    requested = []

    def read(name):
        requested.append(name)
        return payloads[name]

    archive = SimpleNamespace(entries=payloads, read=read)
    table = SimpleNamespace(
        ctx=SimpleNamespace(version=0x14020007, user_version=12, bs_version=173),
        blocks=[BSGeometry(flags=512)],
    )
    monkeypatch.setattr(staging, "read_nif", lambda stream: table)
    monkeypatch.setattr(staging, "compute_world_transforms", lambda table: {0: None})
    monkeypatch.setattr(staging, "find_starfield_material_path", lambda *args: "materials/test.mat")
    result = staging.stage_starfield_model(
        [archive], "meshes/test.nif", tmp_path / "out", import_materials=False
    )
    assert result == tmp_path / "out/meshes/test.nif"
    assert requested == ["meshes/test.nif"]
    assert result.read_bytes() == b""
    assert not (tmp_path / "out/materials").exists()


def test_starfield_archive_ambiguous_and_nonempty(tmp_path):
    archive = SimpleNamespace(entries={"meshes/test.nif": None})
    with pytest.raises(ValueError, match="Ambiguous"):
        staging.stage_starfield_model([archive, archive], "meshes/test.nif", tmp_path)
    (tmp_path / "keep.txt").write_text("keep")
    with pytest.raises(ValueError, match="empty"):
        staging.stage_starfield_model([archive], "meshes/test.nif", tmp_path)
    assert (tmp_path / "keep.txt").read_text() == "keep"
