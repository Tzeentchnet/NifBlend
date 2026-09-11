"""Independent binary fixtures for scalar animation blocks."""

from __future__ import annotations

import io
import struct

import pytest

from nifblend.format.base import ReadContext
from nifblend.io.block_table import _resolve_block_class


@pytest.mark.parametrize("bs_version", [83, 100, 130, 155])
@pytest.mark.parametrize("value, data_ref", [(1.25, 7), (-2.5, -1), (0, 0)])
def test_float_interpolator_raw_payload(bs_version, value, data_ref):
    context = ReadContext(version=0x14020007, user_version=12, bs_version=bs_version)
    payload = struct.pack("<fi", value, data_ref)
    source = io.BytesIO(payload + b"TAIL")

    decoded = _resolve_block_class("NiFloatInterpolator").read(source, context)

    assert decoded.value == value
    assert decoded.data == data_ref
    assert source.read() == b"TAIL"
    output = io.BytesIO()
    decoded.write(output, context)
    assert output.getvalue() == payload


@pytest.mark.parametrize("bs_version", [83, 155])
@pytest.mark.parametrize("interpolation", [0, 1, 2, 3, 5])
def test_float_data_raw_keys(bs_version, interpolation):
    context = ReadContext(version=0x14020007, user_version=12, bs_version=bs_version)
    samples = [] if interpolation == 0 else [(0.25, 1.5), (2, -3.25)]
    payload = struct.pack("<I", len(samples))
    if samples:
        payload += struct.pack("<I", interpolation)
    for time, value in samples:
        payload += struct.pack("<2f", time, value)
        if interpolation == 2:
            payload += struct.pack("<2f", 0.5, -0.25)
        elif interpolation == 3:
            payload += struct.pack("<3f", 0.125, 0.25, 0.5)
    source = io.BytesIO(payload + b"TAIL")

    decoded = _resolve_block_class("NiFloatData").read(source, context)

    assert decoded.data.num_keys == len(samples)
    assert [(key.time, key.value) for key in decoded.data.keys] == samples
    if samples:
        assert decoded.data.interpolation == interpolation
    for key in decoded.data.keys:
        if interpolation == 2:
            assert (key.forward, key.backward) == (0.5, -0.25)
        elif interpolation == 3:
            assert (key.tbc.t, key.tbc.b, key.tbc.c) == (0.125, 0.25, 0.5)
    assert source.read() == b"TAIL"
    output = io.BytesIO()
    decoded.write(output, context)
    assert output.getvalue() == payload


@pytest.mark.parametrize("length", [0, 4, 7])
def test_float_interpolator_rejects_short_payload(length):
    context = ReadContext(version=0x14020007, user_version=12, bs_version=83)
    source = io.BytesIO(struct.pack("<fi", 1.25, -1)[:length])
    with pytest.raises(struct.error):
        _resolve_block_class("NiFloatInterpolator").read(source, context)


@pytest.mark.parametrize(
    "payload",
    [
        struct.pack("<I", 1),
        struct.pack("<IIf", 1, 1, 0.25),
        struct.pack("<II3f", 1, 2, 0.25, 1.5, 0.5),
        struct.pack("<II4f", 1, 3, 0.25, 1.5, 0.125, 0.25),
    ],
)
def test_float_data_rejects_truncated_keys(payload):
    context = ReadContext(version=0x14020007, user_version=12, bs_version=83)
    with pytest.raises(struct.error):
        _resolve_block_class("NiFloatData").read(io.BytesIO(payload), context)


@pytest.mark.parametrize("bs_version", [83, 100, 130, 155])
@pytest.mark.parametrize(
    "block_name, variable, interpolator_ref",
    [
        ("BSEffectShaderPropertyFloatController", 0, -1),
        ("BSEffectShaderPropertyFloatController", 9, 7),
        ("BSLightingShaderPropertyFloatController", 0, -1),
        ("BSLightingShaderPropertyFloatController", 23, 7),
        ("BSNiAlphaPropertyTestRefController", None, -1),
        ("BSNiAlphaPropertyTestRefController", None, 7),
    ],
)
def test_shader_float_controller_raw_payload(bs_version, block_name, variable, interpolator_ref):
    context = ReadContext(version=0x14020007, user_version=12, bs_version=bs_version)
    payload = struct.pack("<iH4fii", -1, 76, 1.5, -0.25, 2, 8, 2, interpolator_ref)
    if variable is not None:
        payload += struct.pack("<I", variable)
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
    if variable is not None:
        assert decoded.controlled_variable == variable
    assert source.read() == b"TAIL"
    output = io.BytesIO()
    decoded.write(output, context)
    assert output.getvalue() == payload


@pytest.mark.parametrize(
    "block_name",
    ["BSEffectShaderPropertyFloatController", "BSLightingShaderPropertyFloatController"],
)
def test_shader_float_controller_rejects_short_selector(block_name):
    context = ReadContext(version=0x14020007, user_version=12, bs_version=83)
    payload = struct.pack("<iH4fiiI", -1, 76, 1.5, -0.25, 2, 8, 2, 7, 0)
    with pytest.raises(struct.error):
        _resolve_block_class(block_name).read(io.BytesIO(payload[:-1]), context)


def test_blend_float_interpolator_rejects_missing_value():
    context = ReadContext(version=0x14020007, user_version=12, bs_version=83)
    source = io.BytesIO(struct.pack("<BBf", 1, 0, 0.25))
    with pytest.raises(struct.error):
        _resolve_block_class("NiBlendFloatInterpolator").read(source, context)


def test_alpha_test_controller_rejects_short_interpolator():
    context = ReadContext(version=0x14020007, user_version=12, bs_version=155)
    payload = struct.pack("<iH4fii", -1, 76, 1.5, -0.25, 2, 8, 2, 7)
    with pytest.raises(struct.error):
        _resolve_block_class("BSNiAlphaPropertyTestRefController").read(
            io.BytesIO(payload[:-1]), context
        )
