"""Phase 9e tests: Starfield ``.mat`` JSON decoder."""

from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

import pytest

from nifblend.bridge.external_assets import StaticExternalAssetResolver
from nifblend.bridge.games.starfield_material import (
    StarfieldMaterialError,
    decode_starfield_material,
    get_starfield_extras,
    load_starfield_material,
    starfield_material_textures,
)
from nifblend.bridge.material_in import material_data_to_blender

from .test_material_in import _make_fake_bpy


def _payload() -> dict:
    return {
        "Type": "Material",
        "Name": "TestMaterial",
        "BaseColor": [0.8, 0.4, 0.2],
        "EmissiveColor": [0.1, 0.0, 0.0],
        "EmissiveIntensity": 2.5,
        "Roughness": 0.25,
        "Metalness": 0.75,
        "Textures": {
            "BaseColor": "textures/foo_base.dds",
            "Normal": "textures/foo_normal.dds",
            "Emissive": "textures/foo_em.dds",
            "Custom": "textures/foo_custom.dds",
        },
        "UnknownKey": [1, 2, 3],
    }


def test_decode_minimal_payload_uses_defaults() -> None:
    data = decode_starfield_material({})
    assert data.origin == "StarfieldMaterial"
    assert data.name == "StarfieldMaterial"
    assert data.base_color == (1.0, 1.0, 1.0, 1.0)
    assert data.smoothness == 0.5  # 1 - default roughness 0.5
    assert data.textures == {}


def test_decode_full_payload_maps_channels() -> None:
    data = decode_starfield_material(_payload())
    assert data.name == "TestMaterial"
    assert data.base_color[:3] == (0.8, 0.4, 0.2)
    assert data.emissive_color == (0.1, 0.0, 0.0)
    assert data.emissive_multiple == pytest.approx(2.5)
    assert data.smoothness == pytest.approx(0.75)
    assert data.specular_strength == pytest.approx(0.75)
    # Channel map: BaseColor->diffuse, Normal->normal, Emissive->glow.
    assert data.textures["diffuse"] == "textures/foo_base.dds"
    assert data.textures["normal"] == "textures/foo_normal.dds"
    assert data.textures["glow"] == "textures/foo_em.dds"
    # Unknown channel falls through verbatim under its lowercased key.
    assert data.textures["custom"] == "textures/foo_custom.dds"


def test_decode_preserves_unknown_keys_as_extras() -> None:
    data = decode_starfield_material(_payload())
    extras = get_starfield_extras(data)
    assert "UnknownKey" in extras
    assert extras["UnknownKey"] == [1, 2, 3]
    # Known keys are NOT in extras.
    assert "BaseColor" not in extras
    assert "Textures" not in extras


def test_decode_rejects_non_dict_payload() -> None:
    with pytest.raises(StarfieldMaterialError, match="JSON object"):
        decode_starfield_material([1, 2, 3])  # type: ignore[arg-type]


def test_decode_clamps_smoothness_for_degenerate_roughness() -> None:
    data = decode_starfield_material({"Roughness": 2.0})
    assert data.smoothness == 0.0
    data = decode_starfield_material({"Roughness": -1.0})
    assert data.smoothness == 1.0


def test_decode_drops_non_string_texture_paths() -> None:
    data = decode_starfield_material(
        {"Textures": {"BaseColor": "ok.dds", "Normal": 42, "Emissive": ""}}
    )
    assert data.textures == {"diffuse": "ok.dds"}


def test_starfield_material_textures_yields_pairs() -> None:
    data = decode_starfield_material(
        {"Textures": {"BaseColor": "a.dds", "Normal": "b.dds"}}
    )
    pairs = dict(starfield_material_textures(data))
    assert pairs == {"diffuse": "a.dds", "normal": "b.dds"}


def test_load_via_resolver_round_trips(tmp_path: Path) -> None:
    mat_path = tmp_path / "materials" / "foo.mat"
    mat_path.parent.mkdir(parents=True)
    mat_path.write_text(json.dumps(_payload()), encoding="utf-8")
    resolver = StaticExternalAssetResolver(
        meshes={},
        materials={"materials/foo.mat": mat_path},
    )
    data = load_starfield_material("materials/foo.mat", resolver=resolver)
    assert data.name == "foo"
    assert data.textures["diffuse"] == "textures/foo_base.dds"


def test_load_unresolved_path_raises() -> None:
    resolver = StaticExternalAssetResolver(meshes={}, materials={})
    with pytest.raises(StarfieldMaterialError, match="unresolved"):
        load_starfield_material("missing.mat", resolver=resolver)


def test_load_empty_path_raises() -> None:
    resolver = StaticExternalAssetResolver(meshes={}, materials={})
    with pytest.raises(StarfieldMaterialError, match="empty material path"):
        load_starfield_material("", resolver=resolver)


def test_load_malformed_json_raises(tmp_path: Path) -> None:
    bad = tmp_path / "bad.mat"
    bad.write_text("not json", encoding="utf-8")
    resolver = StaticExternalAssetResolver(
        meshes={}, materials={"bad.mat": bad}
    )
    with pytest.raises(StarfieldMaterialError, match="failed to read"):
        load_starfield_material("bad.mat", resolver=resolver)


def test_zero_values_override_lower_priority_aliases():
    data = decode_starfield_material(
        {
            "Roughness": 0,
            "roughness": 0.8,
            "Metalness": 0,
            "Metallic": 0.9,
            "EmissiveIntensity": 0,
            "emissive_intensity": 3,
        }
    )
    assert data.smoothness == 1
    assert data.specular_strength == 0
    assert data.emissive_multiple == 0


def test_pbr_textures_have_explicit_channels():
    data = decode_starfield_material({"Textures": {"Roughness": "r.dds", "Metallic": "m.dds"}})
    assert data.textures == {"roughness": "r.dds", "metallic": "m.dds"}


def test_extras_belong_to_material_data_and_survive_copy():
    data = decode_starfield_material({"Custom": {"Value": [1, 2]}})
    clone = deepcopy(data)
    assert get_starfield_extras(clone) == {"Custom": {"Value": [1, 2]}}
    assert get_starfield_extras(decode_starfield_material({})) == {}


@pytest.mark.parametrize(
    "field", ["Roughness", "Metalness", "EmissiveIntensity", "BaseColor", "EmissiveColor"]
)
@pytest.mark.parametrize("invalid", [float("nan"), float("inf"), "invalid"])
def test_invalid_material_values_raise_domain_error(field, invalid):
    value = [0, 0, invalid] if "Color" in field else invalid
    with pytest.raises(StarfieldMaterialError):
        decode_starfield_material({field: value})


def test_invalid_alpha_raises_domain_error():
    with pytest.raises(StarfieldMaterialError):
        decode_starfield_material({"BaseColor": [1, 1, 1, "invalid"]})


def test_binary_material_is_reported_as_unsupported(tmp_path):
    path = tmp_path / "binary.mat"
    path.write_bytes(b"\xff\xfe\x00\x80")
    resolver = StaticExternalAssetResolver(meshes={}, materials={"binary.mat": path})
    with pytest.raises(StarfieldMaterialError, match="failed to read"):
        load_starfield_material("binary.mat", resolver=resolver)


@pytest.mark.parametrize("color_space", ["sRGB", "Non-Color"])
def test_pbr_textures_connect_without_changing_shared_images(color_space):
    bpy = _make_fake_bpy()
    image = bpy.data.images.new(name="shared.dds", width=1, height=1)
    image.colorspace_settings.name = color_space
    data = decode_starfield_material(
        {"Textures": {"BaseColor": "shared.dds", "Roughness": "shared.dds", "Metallic": "shared.dds"}}
    )
    material = material_data_to_blender(data, bpy=bpy)
    bsdf = material.node_tree.nodes.of_kind("ShaderNodeBsdfPrincipled")[0]
    assert bsdf.inputs["Base Color"].linked_from.owner.image is image
    for name in ("Roughness", "Metallic"):
        selected = bsdf.inputs[name].linked_from.owner.image
        assert selected.colorspace_settings.name == "Non-Color"
        assert (selected is image) == (color_space == "Non-Color")
    assert image.colorspace_settings.name == color_space
