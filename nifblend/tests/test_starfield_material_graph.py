"""Bounded single-layer graph decoding without redistributed game assets."""

from copy import deepcopy
from pathlib import Path

import pytest

from nifblend.bridge.games.starfield_material import (
    StarfieldMaterialError,
    decode_starfield_material,
)

from .test_material_in import _make_fake_bpy


def test_starfield_texture_resolver_path_is_converted_for_blender(monkeypatch):
    from nifblend.bridge.material_in import MaterialData, material_data_to_blender

    bpy = _make_fake_bpy()
    original_load = bpy.data.images.load
    observed = []

    def require_string(filepath, **kwargs):
        assert isinstance(filepath, str)
        observed.append(filepath)
        return original_load(filepath, **kwargs)

    monkeypatch.setattr(bpy.data.images, "load", require_string)
    material_data_to_blender(
        MaterialData(name="Paths", textures={"diffuse": "textures/test.dds"}),
        bpy=bpy,
        resolve_texture=lambda path: Path("resolved") / "test.dds",
    )
    assert observed == [str(Path("resolved") / "test.dds")]


def graph():
    def component(kind, data, index=0):
        return {"Type": "BSMaterial::" + kind, "Index": index, "Data": data}

    return {
        "Version": 1,
        "Objects": [
            {
                "Parent": "Data/Materials/Layered/ShaderModels/1LayerStandard.mat",
                "Components": [component("LayerID", {"ID": "layer"})],
            },
            {
                "ID": "layer",
                "Components": [
                    component("MaterialID", {"ID": "material"}),
                    component("UVStreamID", {"ID": "uv"}),
                ],
            },
            {"ID": "material", "Components": [component("TextureSetID", {"ID": "textures"})]},
            {
                "ID": "textures",
                "Components": [
                    component("MRTextureFile", {"FileName": "Data/Textures/test/color.dds"}),
                    component("MRTextureFile", {"FileName": "Data/Textures/test/normal.dds"}, 1),
                    component("MRTextureFile", {"FileName": "Data/Textures/test/rough.dds"}, 3),
                ],
            },
            {"ID": "uv"},
        ],
        "Summary": {"Textures": {"Wrong": "unused.dds"}},
    }


def test_starfield_material_graph_follows_ids_not_summary_or_order():
    payload = graph()
    payload["Objects"][1:] = reversed(payload["Objects"][1:])
    original = deepcopy(payload)
    result = decode_starfield_material(payload, name="Synthetic")
    assert result.textures == {
        "diffuse": "textures/test/color.dds",
        "normal": "textures/test/normal.dds",
        "roughness": "textures/test/rough.dds",
    }
    assert result.name == "Synthetic"
    assert result.starfield_extras["import_warnings"]
    result.starfield_extras["Objects"].clear()
    assert payload == original


@pytest.mark.parametrize("case", ["multilayer", "missing", "duplicate", "unsafe", "uv", "unknown"])
def test_starfield_material_graph_rejects_unsupported(case):
    payload = graph()
    objects = payload["Objects"]
    if case == "multilayer":
        objects[0]["Parent"] = "Data/Materials/Layered/ShaderModels/3LayerStandard.mat"
    elif case == "missing":
        objects[0]["Components"][0]["Data"]["ID"] = "missing"
    elif case == "duplicate":
        objects.append(deepcopy(objects[1]))
    elif case == "unsafe":
        objects[3]["Components"][0]["Data"]["FileName"] = "Data/Textures/../bad.dds"
    elif case == "uv":
        objects[4]["Components"] = [{"Type": "offset"}]
    else:
        objects[3]["Components"][0]["Index"] = 10
    with pytest.raises(StarfieldMaterialError):
        decode_starfield_material(payload)


@pytest.mark.parametrize("case", ["null", "mapping", "kind", "index", "boolean", "uv_null"])
def test_starfield_material_graph_malformed_components_raise_domain_error(case):
    payload = graph()
    root = payload["Objects"][0]
    if case == "null":
        root["Components"] = None
    elif case == "mapping":
        root["Components"] = {}
    elif case == "kind":
        root["Components"][0]["Type"] = []
    elif case == "index":
        root["Components"][0]["Index"] = []
    elif case == "boolean":
        root["Components"][0]["Index"] = False
    else:
        payload["Objects"][4]["Components"] = None
    with pytest.raises(StarfieldMaterialError):
        decode_starfield_material(payload)
