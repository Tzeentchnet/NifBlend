"""Independent payload fixtures for collision records needed by scene imports."""

from __future__ import annotations

import io
import struct

import pytest

from nifblend.format.base import ReadContext
from nifblend.io.block_table import _resolve_block_class


def _convex_payload(populated):
    payload = struct.pack("<If6I", 0xFFFFFFFF, 0.125, 1, 2, 3, 4, 5, 6)
    payload += struct.pack("<I", 2 if populated else 0)
    if populated:
        payload += struct.pack("<8f", -1, -2, -3, 0, 4, 5, 6, 0)
    payload += struct.pack("<I", 1 if populated else 0)
    if populated:
        payload += struct.pack("<4f", 0, 0, 1, -6)
    return payload


def _chain_payload(populated):
    payload = struct.pack("<I", 2 if populated else 0)
    if populated:
        payload += struct.pack("<8f", 1, 2, 3, 0, -4, -5, -6, 0)
    payload += struct.pack("<4f", 0.5, 0.75, 0.125, 2)
    entities = [4, 7] if populated else [4]
    payload += struct.pack("<I", len(entities))
    for entity in entities:
        payload += struct.pack("<i", entity)
    payload += struct.pack("<IiiI", 2, 4, -1, 3)
    return payload


@pytest.mark.parametrize("bs_version", [83, 100])
@pytest.mark.parametrize("populated", [False, True])
def test_convex_vertices_raw_payload(bs_version, populated):
    context = ReadContext(version=0x14020007, user_version=12, bs_version=bs_version)
    payload = _convex_payload(populated)
    source = io.BytesIO(payload + b"TAIL")
    decoded = _resolve_block_class("bhkConvexVerticesShape").read(source, context)
    assert decoded.num_vertices == (2 if populated else 0)
    assert decoded.num_normals == (1 if populated else 0)
    if populated:
        assert decoded.vertices[1].z == 6
        assert decoded.normals[0].w == -6
    assert source.read() == b"TAIL"
    output = io.BytesIO()
    decoded.write(output, context)
    assert output.getvalue() == payload


@pytest.mark.parametrize("bs_version", [83, 100])
@pytest.mark.parametrize("populated", [False, True])
def test_constraint_chain_raw_payload(bs_version, populated):
    context = ReadContext(version=0x14020007, user_version=12, bs_version=bs_version)
    payload = _chain_payload(populated)
    source = io.BytesIO(payload + b"TAIL")
    decoded = _resolve_block_class("bhkBallSocketConstraintChain").read(source, context)
    assert decoded.num_pivots == (2 if populated else 0)
    assert len(decoded.pivots) == (1 if populated else 0)
    assert decoded.tau == 0.5
    info = decoded.constraint_chain_info
    assert info.chained_entities == ([4, 7] if populated else [4])
    assert info.constraint_info.num_entities == 2
    assert info.constraint_info.entity_a == 4
    assert info.constraint_info.entity_b == -1
    assert info.constraint_info.priority == 3
    assert source.read() == b"TAIL"
    output = io.BytesIO()
    decoded.write(output, context)
    assert output.getvalue() == payload


@pytest.mark.parametrize("bs_version", [83, 100])
@pytest.mark.parametrize("target, flags, body", [(3, 0x81, 7), (-1, 0xFFFF, -1)])
def test_collision_object_raw_payload(bs_version, target, flags, body):
    context = ReadContext(version=0x14020007, user_version=12, bs_version=bs_version)
    payload = struct.pack("<iHi", target, flags, body)
    source = io.BytesIO(payload + b"TAIL")
    decoded = _resolve_block_class("bhkCollisionObject").read(source, context)
    assert decoded.target == target
    assert decoded.flags == flags
    assert decoded.body == body
    assert source.read() == b"TAIL"
    output = io.BytesIO()
    decoded.write(output, context)
    assert output.getvalue() == payload


@pytest.mark.parametrize(
    "block_name, payload, lengths",
    [
        ("bhkConvexVerticesShape", _convex_payload(True), [0, 31, 35, 67, 71, 87]),
        ("bhkBallSocketConstraintChain", _chain_payload(True), [0, 3, 35, 51, 55, 63, 79]),
        ("bhkCollisionObject", struct.pack("<iHi", 3, 0x81, 7), [0, 3, 5, 9]),
    ],
)
def test_collision_records_reject_short_payload(block_name, payload, lengths):
    context = ReadContext(version=0x14020007, user_version=12, bs_version=100)
    for length in lengths:
        with pytest.raises((struct.error, EOFError)):
            _resolve_block_class(block_name).read(io.BytesIO(payload[:length]), context)


def _rigid_body_payload(constraints):
    payload = bytearray(244)
    struct.pack_into("<i", payload, 0, 7)
    struct.pack_into("<4f", payload, 52, 1, -2, 3, 0)
    struct.pack_into("<4f", payload, 68, 0, 0, 0, 1)
    struct.pack_into("<11f", payload, 180, 2, 0.125, 0.25, 1, 1, 0.5, 0, 0.75, 10, 20, 0.125)
    payload += struct.pack("<I", len(constraints))
    for reference in constraints:
        payload += struct.pack("<i", reference)
    payload += struct.pack("<H", 0xFFFF)
    return payload


@pytest.mark.parametrize("bs_version", [83, 100])
@pytest.mark.parametrize("constraints", [[], [3, -1]])
def test_skyrim_rigid_body_raw_payload(bs_version, constraints):
    context = ReadContext(version=0x14020007, user_version=12, bs_version=bs_version)
    payload = _rigid_body_payload(constraints)
    source = io.BytesIO(payload + b"TAIL")

    decoded = _resolve_block_class("bhkRigidBody").read(source, context)

    assert decoded.shape == 7
    assert decoded.rigid_body_info.mass == 2
    assert decoded.rigid_body_info.friction == 0.5
    assert decoded.num_constraints == len(constraints)
    assert decoded.constraints == constraints
    assert decoded.body_flags == 0xFFFF
    assert source.read() == b"TAIL"
    output = io.BytesIO()
    decoded.write(output, context)
    assert output.getvalue() == payload


@pytest.mark.parametrize("length", [3, 27, 31, 51, 179, 243, 247, 249, 253, 257])
def test_skyrim_rigid_body_rejects_short_payload(length):
    context = ReadContext(version=0x14020007, user_version=12, bs_version=100)
    payload = _rigid_body_payload([3, -1])
    with pytest.raises((struct.error, EOFError)):
        _resolve_block_class("bhkRigidBody").read(io.BytesIO(payload[:length]), context)


@pytest.mark.parametrize("bs_version", [83, 100, 130, 155])
@pytest.mark.parametrize("material", [0, 0xFFFFFFFF])
def test_capsule_shape_raw_payload(bs_version, material):
    context = ReadContext(version=0x14020007, user_version=12, bs_version=bs_version)
    payload = struct.pack(
        "<If8s3ff3ff", material, 0.125, b"PADDING!", 1, -2, 3, 0.5, -4, 5, 6, 0.75
    )
    source = io.BytesIO(payload + b"TAIL")

    decoded = _resolve_block_class("bhkCapsuleShape").read(source, context)

    assert decoded.radius == 0.125
    assert bytes(decoded.unused_01) == b"PADDING!"
    assert (decoded.first_point.x, decoded.first_point.y, decoded.first_point.z) == (1, -2, 3)
    assert (decoded.second_point.x, decoded.second_point.y, decoded.second_point.z) == (-4, 5, 6)
    assert decoded.radius_1 == 0.5
    assert decoded.radius_2 == 0.75
    assert source.read() == b"TAIL"
    output = io.BytesIO()
    decoded.write(output, context)
    assert output.getvalue() == payload


@pytest.mark.parametrize("length", [0, 3, 7, 15, 27, 31, 43, 47])
def test_capsule_shape_rejects_short_payload(length):
    context = ReadContext(version=0x14020007, user_version=12, bs_version=100)
    payload = struct.pack("<If8s3ff3ff", 0, 0.125, b"PADDING!", 1, -2, 3, 0.5, -4, 5, 6, 0.75)
    with pytest.raises((struct.error, EOFError)):
        _resolve_block_class("bhkCapsuleShape").read(io.BytesIO(payload[:length]), context)
