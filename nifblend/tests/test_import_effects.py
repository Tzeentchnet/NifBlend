"""Material dispatch and explicit limits for particle-bearing scene imports."""

from types import SimpleNamespace

import pytest

from nifblend.format.base import ReadContext
from nifblend.format.generated.blocks import (
    BSLightingShaderProperty,
    NiAlphaProperty,
    NiBillboardNode,
    NiControllerManager,
    NiParticleSystem,
    NiTriShape,
    NiTriStrips,
)
from nifblend.format.generated.structs import Footer, string
from nifblend.ops import import_nif


@pytest.mark.parametrize("shape_type", [NiTriShape, NiTriStrips])
@pytest.mark.parametrize("bs_version", [83, 100, 130, 155])
def test_classic_shape_uses_versioned_shader_refs(monkeypatch, shape_type, bs_version):
    shader = BSLightingShaderProperty()
    alpha = NiAlphaProperty()
    table = SimpleNamespace(
        blocks=[shader, alpha],
        ctx=ReadContext(version=0x14020007, user_version=12, bs_version=bs_version),
    )
    calls = []

    def material_spy(block, source_table, **kwargs):
        assert block is shader
        assert source_table is table
        calls.append(kwargs["alpha"])
        return object()

    monkeypatch.setattr(import_nif, "import_material", material_spy)
    cache = {}
    shape = shape_type(shader_property=0, alpha_property=1)
    first = import_nif._resolve_shape_material(shape, table, resolve_texture=None, cache=cache)
    assert (
        import_nif._resolve_shape_material(shape, table, resolve_texture=None, cache=cache) is first
    )
    shape.alpha_property = -1
    second = import_nif._resolve_shape_material(shape, table, resolve_texture=None, cache=cache)
    assert first is not second
    assert calls == [alpha, None]


@pytest.mark.parametrize("shape_type", [NiTriShape, NiTriStrips])
@pytest.mark.parametrize(
    "version, bs_version", [(0x14000005, 83), (0x14020007, 34), (0x04000002, 0)]
)
def test_old_classic_shape_does_not_use_default_shader_zero(
    monkeypatch, shape_type, version, bs_version
):
    table = SimpleNamespace(
        blocks=[BSLightingShaderProperty()], ctx=ReadContext(version=version, bs_version=bs_version)
    )

    def unexpected_material(*args, **kwargs):
        raise AssertionError("Unserialized shader ref must not resolve to block zero")

    monkeypatch.setattr(import_nif, "import_material", unexpected_material)
    assert (
        import_nif._resolve_shape_material(shape_type(), table, resolve_texture=None, cache={})
        is None
    )


@pytest.mark.parametrize("include_effects", [False, True])
def test_effect_only_import_cancels_with_explicit_warnings(monkeypatch, tmp_path, include_effects):
    blocks = (
        [
            NiParticleSystem(),
            NiParticleSystem(),
            NiControllerManager(),
            NiBillboardNode(),
            BSLightingShaderProperty(name=string(index=0)),
        ]
        if include_effects
        else []
    )
    table = SimpleNamespace(
        blocks=blocks,
        footer=Footer(roots=[]),
        ctx=ReadContext(
            version=0x14020007,
            user_version=12,
            bs_version=155,
            strings=[b"Materials\\Example.BGSM"],
        ),
    )
    monkeypatch.setattr(import_nif, "read_nif", lambda source: table)
    monkeypatch.setattr(import_nif, "get_prefs", lambda context: None)
    monkeypatch.setattr(import_nif.bpy, "context", SimpleNamespace(), raising=False)
    monkeypatch.setattr(import_nif.bpy, "data", SimpleNamespace(user_map=lambda: {}), raising=False)
    path = tmp_path / "effects.nif"
    path.write_bytes(b"")
    operator = import_nif.NIFBLEND_OT_import_nif()
    operator.filepath = str(path)
    reports = []
    operator.report = lambda level, message: reports.append((level, message))

    def reject_object(obj):
        raise AssertionError("Particle records are not visible mesh objects")

    context = SimpleNamespace(
        collection=SimpleNamespace(objects=SimpleNamespace(link=reject_object))
    )
    assert operator.execute(context) == {"CANCELLED"}
    for fragment in ("Skipped 2 particle", "scene animation", "camera-facing", "External shader"):
        assert (
            any(level == {"WARNING"} and fragment in message for level, message in reports)
            == include_effects
        )
    assert any("No geometry" in message for _, message in reports)
    assert not any(level == {"ERROR"} for level, _ in reports)
