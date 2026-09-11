"""Independent binary fixtures for boolean animation values and keys."""

from __future__ import annotations

import io
import struct

import pytest

from nifblend.format.base import ReadContext
from nifblend.io.block_table import _resolve_block_class


@pytest.mark.parametrize(
    "version, bs_version, manager_controlled",
    [
        (0x04000002, 0, None),
        (0x0A010067, 0, None),
        (0x0A010068, 0, True),
        (0x0A01006C, 0, False),
        (0x0A01006D, 0, None),
        (0x14020007, 83, None),
        (0x14020007, 100, None),
        (0x14020007, 130, None),
        (0x14020007, 155, None),
    ],
)
@pytest.mark.parametrize("target_ref, value_ref", [(2, 7), (-1, -1)])
def test_visibility_controller_raw_payload(
    version, bs_version, manager_controlled, target_ref, value_ref
):
    context = ReadContext(version=version, user_version=12, bs_version=bs_version)
    payload = struct.pack("<iH4fi", -1, 0xFF4C, 1.5, -0.25, 2, 8, target_ref)
    if manager_controlled is not None:
        payload += struct.pack("<B", manager_controlled)
    payload += struct.pack("<i", value_ref)
    source = io.BytesIO(payload + b"TAIL")

    decoded = _resolve_block_class("NiVisController").read(source, context)

    assert decoded.next_controller == -1
    assert decoded.flags._packed() == 0xFF4C
    assert (decoded.frequency, decoded.phase, decoded.start_time, decoded.stop_time) == (
        1.5,
        -0.25,
        2,
        8,
    )
    assert decoded.target == target_ref
    if manager_controlled is not None:
        assert decoded.manager_controlled is manager_controlled
    if version <= 0x0A010067:
        assert decoded.data == value_ref
    else:
        assert decoded.interpolator == value_ref
    assert source.read() == b"TAIL"
    output = io.BytesIO()
    decoded.write(output, context)
    assert output.getvalue() == payload


@pytest.mark.parametrize("length", [0, 25, 26, 29])
def test_visibility_controller_rejects_short_payload(length):
    context = ReadContext(version=0x14020007, user_version=12, bs_version=155)
    payload = struct.pack("<iH4fii", -1, 76, 1.5, -0.25, 2, 8, 2, 7)
    with pytest.raises(struct.error):
        _resolve_block_class("NiVisController").read(io.BytesIO(payload[:length]), context)


@pytest.mark.parametrize("bs_version", [83, 100, 130, 155])
@pytest.mark.parametrize("block_name", ["NiBoolInterpolator", "NiBoolTimelineInterpolator"])
@pytest.mark.parametrize("value, data_ref", [(0, -1), (1, 7), (2, 0), (255, 9)])
def test_bool_interpolator_raw_payload(bs_version, block_name, value, data_ref):
    context = ReadContext(version=0x14020007, user_version=12, bs_version=bs_version)
    payload = struct.pack("<Bi", value, data_ref)
    source = io.BytesIO(payload + b"TAIL")

    decoded = _resolve_block_class(block_name).read(source, context)

    assert decoded.value == value
    assert type(decoded.value) is int
    assert decoded.data == data_ref
    assert source.read() == b"TAIL"
    output = io.BytesIO()
    decoded.write(output, context)
    assert output.getvalue() == payload


@pytest.mark.parametrize("length", [0, 1, 4])
@pytest.mark.parametrize("block_name", ["NiBoolInterpolator", "NiBoolTimelineInterpolator"])
def test_bool_interpolator_rejects_short_payload(length, block_name):
    context = ReadContext(version=0x14020007, user_version=12, bs_version=83)
    payload = struct.pack("<Bi", 2, -1)
    with pytest.raises(struct.error):
        _resolve_block_class(block_name).read(io.BytesIO(payload[:length]), context)


@pytest.mark.parametrize("bs_version", [83, 155])
@pytest.mark.parametrize("interpolation", [0, 1, 5])
def test_bool_data_raw_keys(bs_version, interpolation):
    context = ReadContext(version=0x14020007, user_version=12, bs_version=bs_version)
    context.push_template("Vector3")
    context.push_arg(3)
    samples = [] if interpolation == 0 else [(0.25, 0), (1, 1), (2, 2), (4, 255)]
    payload = struct.pack("<I", len(samples))
    if samples:
        payload += struct.pack("<I", interpolation)
    for time, value in samples:
        payload += struct.pack("<fB", time, value)
    source = io.BytesIO(payload + b"TAIL")

    decoded = _resolve_block_class("NiBoolData").read(source, context)

    assert decoded.data.num_keys == len(samples)
    assert [(key.time, key.value) for key in decoded.data.keys] == samples
    if samples:
        assert decoded.data.interpolation == interpolation
    for key in decoded.data.keys:
        assert type(key.value) is int
    assert (context.template, context.arg) == ("Vector3", 3)
    assert source.read() == b"TAIL"
    output = io.BytesIO()
    decoded.write(output, context)
    assert output.getvalue() == payload
    assert (context.template, context.arg) == ("Vector3", 3)


@pytest.mark.parametrize(
    "payload",
    [
        struct.pack("<I", 1),
        struct.pack("<II", 1, 1) + b"\x00\x00\x00",
        struct.pack("<IIf", 1, 1, 0.25),
        struct.pack("<IIfB", 2, 1, 0.25, 1),
    ],
)
def test_bool_data_rejects_truncated_keys(payload):
    context = ReadContext(version=0x14020007, user_version=12, bs_version=83)
    context.push_template("Vector3")
    context.push_arg(3)
    with pytest.raises(struct.error):
        _resolve_block_class("NiBoolData").read(io.BytesIO(payload), context)
    assert (context.template, context.arg) == ("Vector3", 3)
