"""Raw payloads for schema fields guarded by unary negation."""

from __future__ import annotations

import io
import struct

import pytest

from nifblend.format.base import ReadContext
from nifblend.format.generated.blocks import NiTriShapeData
from nifblend.io.block_table import _resolve_block_class


@pytest.mark.parametrize(
    "version, bs_version",
    [
        (0x14000005, 11),
        (0x14020007, 0),
        (0x14020007, 83),
        (0x14020007, 100),
        (0x14020007, 130),
    ],
)
@pytest.mark.parametrize("flags", [1, 0x1001])
def test_triangle_data_versioned_flags_raw_payload(version, bs_version, flags):
    context = ReadContext(version=version, user_version=11, bs_version=bs_version)
    positions = [(0, 0, 0), (1, 0, 0), (0, 1, 0)]
    normals = [(0, 0, 1)] * 3
    tangents = [(1, 0, 0)] * 3
    bitangents = [(0, 1, 0)] * 3
    uvs = [(0, 0), (1, 0), (0, 1)]
    payload = struct.pack("<iHBBB", 7, 3, 0, 0, 1)
    payload += b"".join(struct.pack("<3f", *position) for position in positions)
    payload += struct.pack("<H", flags)
    if version == 0x14020007 and bs_version > 34:
        payload += struct.pack("<I", 0x1234ABCD)
    payload += b"\x01" + b"".join(struct.pack("<3f", *normal) for normal in normals)
    if flags & 0x1000:
        payload += b"".join(struct.pack("<3f", *tangent) for tangent in tangents)
        payload += b"".join(struct.pack("<3f", *bitangent) for bitangent in bitangents)
    payload += struct.pack("<4fB", 0.5, 0.5, 0, 1, 0)
    payload += b"".join(struct.pack("<2f", *uv) for uv in uvs)
    payload += struct.pack("<HiHIB3HH", 0x4000, -1, 1, 3, 1, 0, 1, 2, 0)
    source = io.BytesIO(payload + b"TAIL")

    data = NiTriShapeData.read(source, context)

    uses_bethesda_flags = version == 0x14020007 and bs_version > 0
    assert data.data_flags & 0xFFFF == (0 if uses_bethesda_flags else flags)
    assert data.bs_data_flags & 0xFFFF == (flags if uses_bethesda_flags else 0)
    assert data.group_id == 7
    assert data.num_vertices == 3
    assert [(vertex.x, vertex.y, vertex.z) for vertex in data.vertices] == positions
    assert [(normal.x, normal.y, normal.z) for normal in data.normals] == normals
    assert [(tangent.x, tangent.y, tangent.z) for tangent in data.tangents] == (
        tangents if flags & 0x1000 else []
    )
    assert [(tangent.x, tangent.y, tangent.z) for tangent in data.bitangents] == (
        bitangents if flags & 0x1000 else []
    )
    assert [[(uv.u, uv.v) for uv in row] for row in data.uv_sets] == [uvs]
    assert data.consistency_flags == 0x4000
    assert data.additional_data == -1
    assert data.num_triangles == 1
    assert data.num_triangle_points == 3
    assert [(triangle.v1, triangle.v2, triangle.v3) for triangle in data.triangles] == [(0, 1, 2)]
    assert source.read() == b"TAIL"
    target = io.BytesIO()
    data.write(target, context)
    assert target.getvalue() == payload


@pytest.mark.parametrize("version", [0x14000005, 0x14020007])
@pytest.mark.parametrize("flags", [0, 1, 2, 3])
@pytest.mark.parametrize(
    "block_name, value",
    [
        ("NiBlendInterpolator", None),
        ("NiBlendFloatInterpolator", -1.25),
        ("NiBlendPoint3Interpolator", (1.25, -2.5, 3.75)),
        ("NiBlendPoint3Interpolator", (-float.fromhex("0x1.fffffep+127"),) * 3),
        ("NiBlendBoolInterpolator", 0),
        ("NiBlendBoolInterpolator", 1),
        ("NiBlendBoolInterpolator", 2),
        ("NiBlendBoolInterpolator", 255),
    ],
)
def test_blend_interpolator_negated_flags_raw_payload(version, flags, block_name, value):
    context = ReadContext(version=version)
    payload = struct.pack("<BBf", flags, 1, 0.25)
    if not flags & 1:
        payload += struct.pack("<BBbb4f", 1, 0, -2, -3, 1.5, 2.5, 0.75, 0.5)
        payload += struct.pack("<iffBf", 7, 0.5, 0.25, 254, 0.75)
    if block_name == "NiBlendFloatInterpolator":
        payload += struct.pack("<f", value)
    elif block_name == "NiBlendPoint3Interpolator":
        payload += struct.pack("<3f", *value)
    elif block_name == "NiBlendBoolInterpolator":
        payload += struct.pack("<B", value)
    source = io.BytesIO(payload + b"TAIL")

    data = _resolve_block_class(block_name).read(source, context)

    if block_name == "NiBlendPoint3Interpolator":
        assert (data.value.x, data.value.y, data.value.z) == value
    elif value is not None:
        assert data.value == value
    if block_name == "NiBlendBoolInterpolator":
        assert type(data.value) is int
    assert data.flags == flags
    assert data.array_size == 1
    assert data.weight_threshold == 0.25
    if flags & 1:
        assert data.interp_array_items == []
    else:
        assert data.interp_count == 1
        assert data.single_index == 0
        assert data.high_priority == -2
        assert data.next_high_priority == -3
        assert data.single_time == 1.5
        assert data.high_weights_sum == 2.5
        assert data.next_high_weights_sum == 0.75
        assert data.high_ease_spinner == 0.5
        assert len(data.interp_array_items) == 1
        item = data.interp_array_items[0]
        assert item.interpolator == 7
        assert item.weight == 0.5
        assert item.normalized_weight == 0.25
        assert item.priority == 254
        assert item.ease_spinner == 0.75
    assert source.read() == b"TAIL"
    target = io.BytesIO()
    data.write(target, context)
    assert target.getvalue() == payload


@pytest.mark.parametrize("bs_version", [83, 155])
@pytest.mark.parametrize("flags", [0, 1])
def test_blend_bool_interpolator_rejects_missing_value(bs_version, flags):
    context = ReadContext(version=0x14020007, user_version=12, bs_version=bs_version)
    payload = struct.pack("<BBf", flags, 1, 0.25)
    if not flags & 1:
        payload += struct.pack("<BBbb4f", 1, 0, -2, -3, 1.5, 2.5, 0.75, 0.5)
        payload += struct.pack("<iffBf", 7, 0.5, 0.25, 254, 0.75)

    with pytest.raises(struct.error):
        _resolve_block_class("NiBlendBoolInterpolator").read(io.BytesIO(payload), context)
