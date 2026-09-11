"""Independent binary fixtures for particle animation controllers."""

from __future__ import annotations

import io
import struct

import pytest

from nifblend.format.base import ReadContext
from nifblend.io.block_table import _resolve_block_class


@pytest.mark.parametrize(
    "version, bs_version",
    [
        (0x0A010068, 0),
        (0x0A01006C, 0),
        (0x14020007, 83),
        (0x14020007, 100),
        (0x14020007, 130),
        (0x14020007, 155),
    ],
)
@pytest.mark.parametrize("next_ref, target_ref, flags", [(-1, -1, 0), (0, 0, 76), (3, 7, 0xFFFF)])
def test_particle_update_controller_raw_payload(version, bs_version, next_ref, target_ref, flags):
    context = ReadContext(
        version=version, user_version=12 if bs_version else 0, bs_version=bs_version
    )
    payload = struct.pack("<iH4fi", next_ref, flags, 1.5, -0.25, 2, 8, target_ref)
    source = io.BytesIO(payload + b"TAIL")

    decoded = _resolve_block_class("NiPSysUpdateCtlr").read(source, context)

    assert decoded.next_controller == next_ref
    assert decoded.flags & 0xFFFF == flags
    assert decoded.frequency == 1.5
    assert decoded.phase == -0.25
    assert decoded.start_time == 2
    assert decoded.stop_time == 8
    assert decoded.target == target_ref
    assert source.read() == b"TAIL"
    output = io.BytesIO()
    decoded.write(output, context)
    assert output.getvalue() == payload


@pytest.mark.parametrize("length", [0, 3, 5, 9, 21, 22, 25])
def test_particle_update_controller_rejects_short_payload(length):
    context = ReadContext(version=0x14020007, user_version=12, bs_version=155)
    payload = struct.pack("<iH4fi", -1, 76, 1.5, -0.25, 2, 8, 2)
    with pytest.raises(struct.error):
        _resolve_block_class("NiPSysUpdateCtlr").read(io.BytesIO(payload[:length]), context)


@pytest.mark.parametrize("bs_version", [83, 100, 130, 155])
@pytest.mark.parametrize(
    "block_name", ["NiPSysEmitterCtlr", "NiPSysGravityStrengthCtlr", "NiPSysModifierActiveCtlr"]
)
@pytest.mark.parametrize(
    "name_index, interpolator_ref, visibility_ref",
    [(3, 7, 8), (0xFFFFFFFF, -1, -1), (0, 0, 0)],
)
def test_particle_modifier_controller_raw_payload(
    bs_version, block_name, name_index, interpolator_ref, visibility_ref
):
    context = ReadContext(version=0x14020007, user_version=12, bs_version=bs_version)
    payload = struct.pack("<iH4fiiI", -1, 76, 1.5, -0.25, 2, 8, 2, interpolator_ref, name_index)
    if block_name == "NiPSysEmitterCtlr":
        payload += struct.pack("<i", visibility_ref)
    source = io.BytesIO(payload + b"TAIL")

    decoded = _resolve_block_class(block_name).read(source, context)

    assert decoded.next_controller == -1
    assert decoded.flags & 0xFFFF == 76
    assert decoded.frequency == 1.5
    assert decoded.phase == -0.25
    assert decoded.start_time == 2
    assert decoded.stop_time == 8
    assert decoded.target == 2
    assert decoded.interpolator == interpolator_ref
    assert decoded.modifier_name.index == name_index
    if block_name == "NiPSysEmitterCtlr":
        assert decoded.visibility_interpolator == visibility_ref
    assert source.read() == b"TAIL"
    output = io.BytesIO()
    decoded.write(output, context)
    assert output.getvalue() == payload


@pytest.mark.parametrize("length", [30, 33, 34, 37])
def test_particle_emitter_controller_rejects_short_payload(length):
    context = ReadContext(version=0x14020007, user_version=12, bs_version=155)
    payload = struct.pack("<iH4fiiIi", -1, 76, 1.5, -0.25, 2, 8, 2, 7, 3, 8)
    with pytest.raises(struct.error):
        _resolve_block_class("NiPSysEmitterCtlr").read(io.BytesIO(payload[:length]), context)


@pytest.mark.parametrize("length", [26, 29, 30, 33])
@pytest.mark.parametrize("block_name", ["NiPSysGravityStrengthCtlr", "NiPSysModifierActiveCtlr"])
def test_particle_modifier_controller_rejects_short_payload(length, block_name):
    context = ReadContext(version=0x14020007, user_version=12, bs_version=155)
    payload = struct.pack("<iH4fiiI", -1, 76, 1.5, -0.25, 2, 8, 2, 7, 3)
    with pytest.raises(struct.error):
        _resolve_block_class(block_name).read(io.BytesIO(payload[:length]), context)


@pytest.mark.parametrize(
    "version, manager_controlled, has_interpolators, indexed_name",
    [
        (0x0A010067, None, False, False),
        (0x0A010068, False, True, False),
        (0x0A010068, True, True, False),
        (0x0A01006C, False, True, False),
        (0x0A01006C, True, True, False),
        (0x0A01006D, None, True, False),
        (0x14000005, None, True, False),
        (0x14010003, None, True, True),
    ],
)
@pytest.mark.parametrize(
    "block_name", ["NiPSysEmitterCtlr", "NiPSysGravityStrengthCtlr", "NiPSysModifierActiveCtlr"]
)
@pytest.mark.parametrize("modifier_name, data_ref", [("Emitter", 7), ("", -1)])
def test_particle_modifier_controller_version_layout(
    version,
    manager_controlled,
    has_interpolators,
    indexed_name,
    block_name,
    modifier_name,
    data_ref,
):
    context = ReadContext(version=version)
    payload = struct.pack("<iH4fi", -1, 76, 1.5, -0.25, 2, 8, 2)
    if manager_controlled is not None:
        payload += struct.pack("<B", manager_controlled)
    if has_interpolators:
        payload += struct.pack("<i", 9)
    name_index = 3 if modifier_name else 0xFFFFFFFF
    if indexed_name:
        payload += struct.pack("<I", name_index)
    else:
        name_bytes = modifier_name.encode("ascii")
        payload += struct.pack("<I", len(name_bytes)) + name_bytes
    if not has_interpolators or block_name == "NiPSysEmitterCtlr":
        payload += struct.pack("<i", data_ref)
    source = io.BytesIO(payload + b"TAIL")

    decoded = _resolve_block_class(block_name).read(source, context)

    assert decoded.manager_controlled is bool(manager_controlled)
    if indexed_name:
        assert decoded.modifier_name.index == name_index
    else:
        assert decoded.modifier_name.string.length == len(name_bytes)
        assert bytes(decoded.modifier_name.string.value) == name_bytes
    if has_interpolators:
        assert decoded.interpolator == 9
        if block_name == "NiPSysEmitterCtlr":
            assert decoded.visibility_interpolator == data_ref
    else:
        assert decoded.data == data_ref
    assert source.read() == b"TAIL"
    output = io.BytesIO()
    decoded.write(output, context)
    assert output.getvalue() == payload


@pytest.mark.parametrize("has_birth_keys", [False, True])
@pytest.mark.parametrize("has_active_keys", [False, True])
def test_particle_emitter_data_raw_payload(has_birth_keys, has_active_keys):
    context = ReadContext(version=0x0A010067)
    context.push_template("Vector3")
    context.push_arg(3)
    birth_samples = [(0.25, 1.5), (2, 3.25)] if has_birth_keys else []
    active_samples = [(0.25, 1), (1, 0), (2, 255)] if has_active_keys else []
    payload = struct.pack("<I", len(birth_samples))
    if birth_samples:
        payload += struct.pack("<I", 2)
        for time, value in birth_samples:
            payload += struct.pack("<4f", time, value, 0.5, -0.25)
    payload += struct.pack("<I", len(active_samples))
    for time, value in active_samples:
        payload += struct.pack("<fB", time, value)
    source = io.BytesIO(payload + b"TAIL")

    decoded = _resolve_block_class("NiPSysEmitterCtlrData").read(source, context)

    assert decoded.birth_rate_keys.num_keys == len(birth_samples)
    assert [(key.time, key.value) for key in decoded.birth_rate_keys.keys] == birth_samples
    if birth_samples:
        assert decoded.birth_rate_keys.interpolation == 2
    for key in decoded.birth_rate_keys.keys:
        assert (key.forward, key.backward) == (0.5, -0.25)
    assert decoded.num_active_keys == len(active_samples)
    assert [(key.time, key.value) for key in decoded.active_keys] == active_samples
    assert (context.template, context.arg) == ("Vector3", 3)
    assert source.read() == b"TAIL"
    output = io.BytesIO()
    decoded.write(output, context)
    assert output.getvalue() == payload
    assert (context.template, context.arg) == ("Vector3", 3)


@pytest.mark.parametrize("version", [0x04000002, 0x0A010067])
@pytest.mark.parametrize("has_keys", [False, True])
def test_visibility_data_raw_keys(version, has_keys):
    context = ReadContext(version=version)
    context.push_template("Vector3")
    context.push_arg(3)
    samples = [(0.25, 0), (1, 1), (2, 2), (4, 255)] if has_keys else []
    payload = struct.pack("<I", len(samples))
    for time, value in samples:
        payload += struct.pack("<fB", time, value)
    source = io.BytesIO(payload + b"TAIL")

    decoded = _resolve_block_class("NiVisData").read(source, context)

    assert decoded.num_keys == len(samples)
    assert [(key.time, key.value) for key in decoded.keys] == samples
    assert all(type(key.value) is int for key in decoded.keys)
    assert source.read() == b"TAIL"
    assert (context.template, context.arg) == ("Vector3", 3)
    output = io.BytesIO()
    decoded.write(output, context)
    assert output.getvalue() == payload
    assert (context.template, context.arg) == ("Vector3", 3)


@pytest.mark.parametrize(
    "payload",
    [
        b"",
        struct.pack("<I", 1),
        struct.pack("<If", 1, 0.25),
        struct.pack("<IfB", 2, 0.25, 1),
    ],
)
def test_visibility_data_rejects_truncated_keys(payload):
    context = ReadContext(version=0x0A010067)
    context.push_template("Vector3")
    context.push_arg(3)
    with pytest.raises(struct.error):
        _resolve_block_class("NiVisData").read(io.BytesIO(payload), context)
    assert (context.template, context.arg) == ("Vector3", 3)


@pytest.mark.parametrize(
    "payload",
    [
        struct.pack("<I", 0),
        struct.pack("<II", 0, 1) + b"\x00\x00\x00",
        struct.pack("<IIf", 0, 1, 0.25),
        struct.pack("<II3f", 1, 2, 0.25, 1.5, 0.5),
    ],
)
def test_particle_emitter_data_rejects_truncated_keys(payload):
    context = ReadContext(version=0x0A010067)
    context.push_template("Vector3")
    context.push_arg(3)
    with pytest.raises(struct.error):
        _resolve_block_class("NiPSysEmitterCtlrData").read(io.BytesIO(payload), context)
    assert (context.template, context.arg) == ("Vector3", 3)
