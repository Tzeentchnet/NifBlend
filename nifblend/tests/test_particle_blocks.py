"""Independent particle record layouts, without particle simulation."""

from __future__ import annotations

import io
import struct

import pytest

from nifblend.format.base import ReadContext
from nifblend.io.block_table import _resolve_block_class


def _particle_data_payload(bs_version, present, offsets):
    payload = struct.pack("<iHBBBHIB", 7, 65535, 0, 0, present, 0x1001, 0xFEDCBA98, present)
    payload += struct.pack("<4fBHi", 1, -2, 3, 4, present, 0x4000, -1)
    payload += struct.pack("<BH5BI", present, 17, *([present] * 5), offsets)
    payload += b"".join(struct.pack("<4f", index, 0.25, 0.5, 1) for index in range(offsets))
    payload += struct.pack("<fH3f", 1.5, 0xFFFF, 2, 3, 4)
    if bs_version >= 155:
        payload += struct.pack("<3f", -1, 2, -3)
    return payload + struct.pack("<B", present)


@pytest.mark.parametrize("bs_version", [83, 100, 130, 155])
@pytest.mark.parametrize("present, offsets", [(0, 0), (1, 2)])
def test_particle_data_bethesda_raw_payload(bs_version, present, offsets):
    payload = _particle_data_payload(bs_version, present, offsets)
    context = ReadContext(version=0x14020007, user_version=12, bs_version=bs_version)
    source = io.BytesIO(payload + b"TAIL")
    decoded = _resolve_block_class("NiPSysData").read(source, context)
    assert decoded.bs_max_vertices == 65535
    assert decoded.num_vertices == 0
    assert decoded.vertices == []
    assert decoded.normals == []
    assert len(decoded.radii) == 0
    assert len(decoded.rotation_speeds) == 0
    assert decoded.num_active == 17
    assert decoded.num_subtexture_offsets == offsets
    assert len(decoded.subtexture_offsets) == offsets
    assert decoded.aspect_flags == 0xFFFF
    assert decoded.has_rotation_speeds == bool(present)
    if bs_version >= 155:
        assert (decoded.unknown_vector.x, decoded.unknown_vector.y, decoded.unknown_vector.z) == (
            -1,
            2,
            -3,
        )
    assert source.read() == b"TAIL"
    output = io.BytesIO()
    decoded.write(output, context)
    assert output.getvalue() == payload


@pytest.mark.parametrize("bs_version", [83, 155])
def test_particle_data_rejects_every_truncated_prefix(bs_version):
    payload = _particle_data_payload(bs_version, 1, 2)
    context = ReadContext(version=0x14020007, user_version=12, bs_version=bs_version)
    for length in range(len(payload)):
        with pytest.raises((struct.error, EOFError)):
            _resolve_block_class("NiPSysData").read(io.BytesIO(payload[:length]), context)


def _particle_system_payload(bs_version, modifiers):
    payload = struct.pack(
        "<IIiI3f9ffi", 0xFFFFFFFF, 0, -1, 0x8000E, 1, 2, 3, 0, -1, 0, 1, 0, 0, 0, 0, 1, 2, -1
    )
    if bs_version >= 100:
        payload += struct.pack("<4f", 1, 2, 3, 4)
        if bs_version == 155:
            payload += struct.pack("<6f", -1, -2, -3, 4, 5, 6)
        payload += struct.pack("<i", -1)
    else:
        payload += struct.pack("<iiIiB", 7, -1, 0, -1, 0)
    payload += struct.pack("<ii", 8, -1)
    if bs_version >= 100:
        payload += struct.pack("<Q", 0xF000000000000000)
    payload += struct.pack("<4H", 1, 2, 3, 4)
    if bs_version >= 100:
        payload += struct.pack("<i", 7)
    payload += struct.pack("<BI", 1, len(modifiers))
    return payload + struct.pack(f"<{len(modifiers)}i", *modifiers)


@pytest.mark.parametrize("bs_version", [83, 100, 130, 155])
@pytest.mark.parametrize("modifiers", [[], [1, -1, 3]])
def test_particle_system_raw_layout(bs_version, modifiers):
    payload = _particle_system_payload(bs_version, modifiers)
    context = ReadContext(version=0x14020007, user_version=12, bs_version=bs_version)
    source = io.BytesIO(payload + b"TAIL")
    decoded = _resolve_block_class("NiParticleSystem").read(source, context)
    assert decoded.data == 7
    assert decoded.shader_property == 8
    assert decoded.alpha_property == -1
    assert decoded.world_space is True
    assert decoded.modifiers == modifiers
    assert decoded.far_begin == 1
    assert decoded.near_end == 4
    if bs_version >= 100:
        assert decoded.vertex_desc & 0xFFFFFFFFFFFFFFFF == 0xF000000000000000
        assert decoded.bounding_sphere.radius == 4
    if bs_version == 155:
        assert list(decoded.bound_min_max) == [-1, -2, -3, 4, 5, 6]
    assert source.read() == b"TAIL"
    output = io.BytesIO()
    decoded.write(output, context)
    assert output.getvalue() == payload
    for length in range(len(payload)):
        with pytest.raises((struct.error, EOFError)):
            _resolve_block_class("NiParticleSystem").read(io.BytesIO(payload[:length]), context)


_MODIFIERS = [
    "NiPSysAgeDeathModifier",
    "NiPSysSpawnModifier",
    "NiPSysCylinderEmitter",
    "NiPSysSphereEmitter",
    "NiPSysRotationModifier",
    "NiPSysGravityModifier",
    "NiPSysBombModifier",
    "NiPSysDragModifier",
    "NiPSysPositionModifier",
    "NiPSysBoundUpdateModifier",
    "BSPSysLODModifier",
    "BSPSysSimpleColorModifier",
    "BSPSysSubTexModifier",
    "BSPSysScaleModifier",
]


def _modifier_body(name, bs_version):
    if name == "NiPSysAgeDeathModifier":
        return struct.pack("<Bi", 1, -1), {"spawn_on_death": True, "spawn_modifier": -1}
    if name == "NiPSysSpawnModifier":
        return struct.pack("<HfHH4f", 2, 0.5, 1, 4, 0.25, 0.5, 3, 1), {
            "max_num_to_spawn": 4,
            "life_span": 3,
        }
    if name in {"NiPSysCylinderEmitter", "NiPSysSphereEmitter"}:
        payload = struct.pack("<14fi", *range(1, 15), -1) + struct.pack("<f", 17)
        if name == "NiPSysCylinderEmitter":
            payload += struct.pack("<f", 19)
        return payload, {"speed": 1, "life_span_variation": 14, "emitter_object": -1, "radius": 17}
    if name == "NiPSysRotationModifier":
        payload = struct.pack("<2f", 1, 2)
        if bs_version >= 155:
            payload += struct.pack("<4fB", 3, 4, 5, 6, 255)
        return payload + struct.pack("<2fBB3f", 7, 8, 1, 0, 0, 1, 0), {
            "rotation_angle": 7,
            "random_axis": False,
        }
    if name == "NiPSysGravityModifier":
        return struct.pack("<i5fI2fB", -1, 0, 0, 1, 0.25, 2, 0xFFFFFFFF, 3, 4, 1), {
            "force_type": 0xFFFFFFFF,
            "world_aligned": True,
        }
    if name == "NiPSysBombModifier":
        return struct.pack("<i5f2I", -1, 0, 1, 0, 0.5, 2, 0xFFFFFFFF, 2), {
            "decay_type": 0xFFFFFFFF,
            "symmetry_type": 2,
        }
    if name == "NiPSysDragModifier":
        return struct.pack("<i6f", -1, 1, 0, 0, 0.25, 2, 3), {"drag_object": -1, "range_falloff": 3}
    if name == "NiPSysPositionModifier":
        return b"", {}
    if name == "NiPSysBoundUpdateModifier":
        return struct.pack("<H", 65535), {"update_skip": 65535}
    if name == "BSPSysLODModifier":
        return struct.pack("<4f", 1, 2, 3, 4), {"end_size": 4}
    if name == "BSPSysSimpleColorModifier":
        payload = struct.pack("<18f", *range(1, 19))
        if bs_version >= 155:
            payload += struct.pack("<26H", *range(26))
        return payload, {"color_2_start_percent": 6}
    if name == "BSPSysSubTexModifier":
        return struct.pack("<7f", *range(1, 8)), {"frame_count_fudge": 7}
    if name == "BSPSysScaleModifier":
        return struct.pack("<I3f", 3, 0, 0.5, 1), {"num_scales": 3}
    raise AssertionError(name)


@pytest.mark.parametrize("name", _MODIFIERS)
@pytest.mark.parametrize("bs_version", [83, 155])
@pytest.mark.parametrize("active", [False, True])
def test_particle_modifier_raw_payload(name, bs_version, active):
    body, expected = _modifier_body(name, bs_version)
    payload = struct.pack("<IIiB", 0xFFFFFFFF, 0xFEDCBA98, -1, active) + body
    context = ReadContext(version=0x14020007, user_version=12, bs_version=bs_version)
    source = io.BytesIO(payload + b"TAIL")
    decoded = _resolve_block_class(name).read(source, context)
    assert decoded.name.index == 0xFFFFFFFF
    assert decoded.order == 0xFEDCBA98
    assert decoded.target == -1
    assert decoded.active == active
    for field, value in expected.items():
        assert getattr(decoded, field) == value
    assert source.read() == b"TAIL"
    output = io.BytesIO()
    decoded.write(output, context)
    assert output.getvalue() == payload
    for length in range(len(payload)):
        with pytest.raises((struct.error, EOFError)):
            _resolve_block_class(name).read(io.BytesIO(payload[:length]), context)
