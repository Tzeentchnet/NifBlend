"""Independent wire fixtures for vector animation records."""

from __future__ import annotations

import io
import struct

import pytest

from nifblend.format.base import ReadContext
from nifblend.io.block_table import _resolve_block_class


@pytest.mark.parametrize("bs_version", [83, 100, 130, 155])
@pytest.mark.parametrize(
    "value, data_ref",
    [
        ((1.25, -2.5, 3.75), 7),
        ((0, 0, 0), -1),
        ((-float.fromhex("0x1.fffffep+127"),) * 3, -1),
    ],
)
def test_point3_interpolator_raw_payload(bs_version, value, data_ref):
    context = ReadContext(version=0x14020007, user_version=12, bs_version=bs_version)
    payload = struct.pack("<3fi", *value, data_ref)
    source = io.BytesIO(payload + b"TAIL")

    decoded = _resolve_block_class("NiPoint3Interpolator").read(source, context)

    assert (decoded.value.x, decoded.value.y, decoded.value.z) == value
    assert decoded.data == data_ref
    assert source.read() == b"TAIL"
    output = io.BytesIO()
    decoded.write(output, context)
    assert output.getvalue() == payload


def _position_keys_payload(interpolation):
    samples = [] if interpolation == 0 else [(0.25, (1, -2, 3)), (2, (-4, 5, -6))]
    payload = struct.pack("<I", len(samples))
    if samples:
        payload += struct.pack("<I", interpolation)
    for time, value in samples:
        payload += struct.pack("<4f", time, *value)
        if interpolation == 2:
            payload += struct.pack("<6f", 0.5, -0.25, 0.125, -1, 2, -3)
        elif interpolation == 3:
            payload += struct.pack("<3f", 0.125, 0.25, 0.5)
    return payload, samples


@pytest.mark.parametrize("bs_version", [83, 155])
@pytest.mark.parametrize("interpolation", [0, 1, 2, 3, 5])
def test_position_data_raw_keys(bs_version, interpolation):
    context = ReadContext(
        version=0x14020007,
        user_version=12,
        bs_version=bs_version,
        args=[99],
        templates=["float"],
    )
    payload, samples = _position_keys_payload(interpolation)
    source = io.BytesIO(payload + b"TAIL")

    decoded = _resolve_block_class("NiPosData").read(source, context)

    assert decoded.data.num_keys == len(samples)
    assert [
        (key.time, (key.value.x, key.value.y, key.value.z)) for key in decoded.data.keys
    ] == samples
    if samples:
        assert decoded.data.interpolation == interpolation
    for key in decoded.data.keys:
        if interpolation == 2:
            assert (key.forward.x, key.forward.y, key.forward.z) == (0.5, -0.25, 0.125)
            assert (key.backward.x, key.backward.y, key.backward.z) == (-1, 2, -3)
        elif interpolation == 3:
            assert (key.tbc.t, key.tbc.b, key.tbc.c) == (0.125, 0.25, 0.5)
    assert context.args == [99]
    assert context.templates == ["float"]
    assert source.read() == b"TAIL"
    output = io.BytesIO()
    decoded.write(output, context)
    assert output.getvalue() == payload
    assert context.args == [99]
    assert context.templates == ["float"]


@pytest.mark.parametrize("length", [0, 3, 7, 11, 12, 15])
def test_point3_interpolator_rejects_short_payload(length):
    context = ReadContext(version=0x14020007, user_version=12, bs_version=155)
    payload = struct.pack("<3fi", 1, -2, 3, -1)
    with pytest.raises(struct.error):
        _resolve_block_class("NiPoint3Interpolator").read(io.BytesIO(payload[:length]), context)


@pytest.mark.parametrize("interpolation", [0, 1, 2, 3, 5])
def test_position_data_rejects_every_truncated_prefix(interpolation):
    context = ReadContext(
        version=0x14020007,
        user_version=12,
        bs_version=155,
        args=[99],
        templates=["float"],
    )
    payload, _ = _position_keys_payload(interpolation)
    for length in range(len(payload)):
        with pytest.raises(struct.error):
            _resolve_block_class("NiPosData").read(io.BytesIO(payload[:length]), context)
        assert context.args == [99]
        assert context.templates == ["float"]


@pytest.mark.parametrize("bs_version", [83, 100, 130, 155])
@pytest.mark.parametrize("selector, interpolator_ref", [(0, 7), (1, 0), (0xFFFFFFFF, -1)])
def test_effect_color_controller_raw_payload(bs_version, selector, interpolator_ref):
    context = ReadContext(version=0x14020007, user_version=12, bs_version=bs_version)
    payload = struct.pack("<iH4fiiI", -1, 0xFF4C, 1.5, -0.25, 2, 8, 2, interpolator_ref, selector)
    assert len(payload) == 34
    source = io.BytesIO(payload + b"TAIL")

    decoded = _resolve_block_class("BSEffectShaderPropertyColorController").read(source, context)

    assert decoded.next_controller == -1
    assert decoded.flags & 0xFFFF == 0xFF4C
    assert decoded.frequency == 1.5
    assert decoded.phase == -0.25
    assert decoded.start_time == 2
    assert decoded.stop_time == 8
    assert decoded.target == 2
    assert decoded.interpolator == interpolator_ref
    assert decoded.controlled_color == selector
    assert source.read() == b"TAIL"
    output = io.BytesIO()
    decoded.write(output, context)
    assert output.getvalue() == payload


def test_effect_color_controller_rejects_every_truncated_prefix():
    context = ReadContext(version=0x14020007, user_version=12, bs_version=155)
    payload = struct.pack("<iH4fiiI", -1, 0xFF4C, 1.5, -0.25, 2, 8, 2, 7, 0)
    for length in range(len(payload)):
        with pytest.raises(struct.error):
            _resolve_block_class("BSEffectShaderPropertyColorController").read(
                io.BytesIO(payload[:length]), context
            )


@pytest.mark.parametrize("flags", [0, 1])
def test_blend_point3_rejects_every_truncated_prefix(flags):
    context = ReadContext(version=0x14020007, user_version=12, bs_version=155)
    payload = struct.pack("<BBf", flags, 1, 0.25)
    if not flags & 1:
        payload += struct.pack("<BBbb4f", 1, 0, -2, -3, 1.5, 2.5, 0.75, 0.5)
        payload += struct.pack("<iffBf", 7, 0.5, 0.25, 254, 0.75)
    payload += struct.pack("<3f", 1.25, -2.5, 3.75)
    for length in range(len(payload)):
        with pytest.raises(struct.error):
            _resolve_block_class("NiBlendPoint3Interpolator").read(
                io.BytesIO(payload[:length]), context
            )
