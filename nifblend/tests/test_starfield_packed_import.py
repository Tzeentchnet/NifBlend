"""Strict packed-texture checks preserve the optional loose-NIF import policy."""

from types import SimpleNamespace

import pytest

from nifblend.bridge.material_in import MaterialData
from nifblend.format.versions import GameProfile
from nifblend.ops import import_ba2, import_nif


@pytest.mark.parametrize(
    "case", ["lazy", "packed_normal", "placeholder", "empty", "size", "missing", "no_node"]
)
@pytest.mark.parametrize("required", [False, True])
@pytest.mark.parametrize("import_materials", [False, True])
def test_starfield_packed_texture_validation(monkeypatch, case, required, import_materials):
    image = SimpleNamespace(
        pixels=[0.5] * 4, size=(1, 1), has_data=False, source="FILE", packed_file=None
    )
    if case in {"packed_normal", "placeholder"}:
        image.source = "GENERATED"
        image.packed_file = object() if case == "packed_normal" else None
    elif case == "empty":
        image.pixels = []
    elif case == "size":
        image.size = (0, 0)
    elif case == "missing":
        image = None
    nodes = [] if case == "no_node" else [SimpleNamespace(type="TEX_IMAGE", image=image)]
    material = SimpleNamespace(node_tree=SimpleNamespace(nodes=nodes))
    monkeypatch.setattr(import_nif.bpy, "context", SimpleNamespace(), raising=False)
    monkeypatch.setattr(import_nif, "get_prefs", lambda context: SimpleNamespace())
    monkeypatch.setattr(
        import_nif,
        "bsgeometry_mesh_refs",
        lambda block: [SimpleNamespace(has_mesh=True, mesh_path="")],
    )
    monkeypatch.setattr(import_nif, "walk_bsgeometry_external", lambda *args, **kwargs: ([], []))
    monkeypatch.setattr(
        import_nif, "find_starfield_material_path", lambda *args: "materials/test.mat"
    )
    monkeypatch.setattr(
        import_nif,
        "load_bsgeometry_material",
        lambda *args, **kwargs: (
            MaterialData(name="Test", textures={"diffuse": "color.dds"}),
            None,
        ),
    )
    monkeypatch.setattr(
        import_nif, "ImportSnapshot", lambda *args: SimpleNamespace(rollback=lambda: None)
    )
    monkeypatch.setattr(import_nif, "material_data_to_blender", lambda *args, **kwargs: material)
    monkeypatch.setattr(import_nif, "set_starfield_material_path", lambda *args: None)
    operator = import_nif.NIFBLEND_OT_import_nif()
    operator.starfield_data_root = "staged"
    operator.starfield_import_materials = import_materials
    operator.require_starfield_textures = required
    operator.report = lambda *args: None
    if not import_materials:
        for name in (
            "find_starfield_material_path",
            "load_bsgeometry_material",
            "material_data_to_blender",
        ):
            monkeypatch.setattr(
                import_nif, name, lambda *args, **kwargs: pytest.fail("Materials were disabled")
            )

    def run():
        return operator._import_bsgeometry(
            SimpleNamespace(flags=512),
            0,
            object(),
            GameProfile.STARFIELD,
            SimpleNamespace(),
            lambda *args: None,
            [],
            world_transforms={},
        )

    if import_materials and required and case not in {"lazy", "packed_normal"}:
        with pytest.raises(ValueError, match="Required Starfield texture"):
            run()
    else:
        assert run() == 0


@pytest.mark.parametrize("import_materials", [False, True])
@pytest.mark.parametrize("finished", [False, True])
def test_starfield_packed_operator_material_policy(
    tmp_path, monkeypatch, import_materials, finished
):
    opened = []
    staged = []
    options = []

    def archive(path):
        opened.append(path)
        return object()

    def stage(archives, name, root, **kwargs):
        assert kwargs == {"import_materials": import_materials}
        assert name == "meshes/test.nif"
        staged.append(root)
        return root / name

    def run_import(**kwargs):
        options.append(kwargs)
        return {"FINISHED"} if finished else {"CANCELLED"}

    monkeypatch.setattr(import_ba2, "BA2Archive", archive)
    monkeypatch.setattr(import_ba2, "stage_starfield_model", stage)
    monkeypatch.setattr(
        import_ba2.bpy, "path", SimpleNamespace(abspath=lambda path: path), raising=False
    )
    monkeypatch.setattr(
        import_ba2.bpy.utils, "user_resource", lambda *args, **kwargs: str(tmp_path), raising=False
    )
    monkeypatch.setattr(
        import_ba2.bpy,
        "ops",
        SimpleNamespace(nifblend=SimpleNamespace(import_nif=run_import)),
        raising=False,
    )
    operator = import_ba2.NIFBLEND_OT_import_ba2()
    operator.filepath = "main.ba2"
    operator.texture_archive = "textures.ba2"
    operator.nif_path = "meshes/test.nif"
    operator.import_materials = import_materials
    operator.report = lambda *args: None
    assert operator.execute(SimpleNamespace(mode="OBJECT")) == (
        {"FINISHED"} if finished else {"CANCELLED"}
    )
    assert opened == (["main.ba2", "textures.ba2"] if import_materials else ["main.ba2"])
    assert options[0]["starfield_import_materials"] is import_materials
    assert options[0]["require_starfield_textures"] is import_materials
    assert staged[0].exists() is finished
