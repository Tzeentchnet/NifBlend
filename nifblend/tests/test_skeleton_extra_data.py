"""Raw layout coverage for external skeleton metadata."""

import io
import struct

import pytest

from nifblend.format.base import ReadContext
from nifblend.format.generated.structs import Vector3
from nifblend.io.block_table import _resolve_block_class


@pytest.mark.parametrize("bs_version", [83, 100, 130, 175])
@pytest.mark.parametrize("name_index", [0, 0xFFFFFFFF])
def test_skeleton_bsbound_raw_layout(bs_version, name_index):
    context = ReadContext(version=0x14020007, user_version=12, bs_version=bs_version)
    payload = struct.pack("<I6f", name_index, -1.5, 2.25, 3.5, 4.5, 5.25, 6.5)
    source = io.BytesIO(payload + b"TAIL")
    block_class = _resolve_block_class("BSBound")
    block = block_class.read(source, context)
    assert block.name.index == name_index
    assert block.center == Vector3(-1.5, 2.25, 3.5)
    assert block.dimensions == Vector3(4.5, 5.25, 6.5)
    assert source.read() == b"TAIL"
    output = io.BytesIO()
    block.write(output, context)
    assert output.getvalue() == payload
    for length in range(len(payload)):
        with pytest.raises((EOFError, struct.error)):
            block_class.read(io.BytesIO(payload[:length]), context)


def _raw_record(block_name, payload, bs_version):
    context = ReadContext(version=0x14020007, user_version=12, bs_version=bs_version)
    block_class = _resolve_block_class(block_name)
    source = io.BytesIO(payload + b"TAIL")
    block = block_class.read(source, context)
    assert source.read() == b"TAIL"
    output = io.BytesIO()
    block.write(output, context)
    assert output.getvalue() == payload
    for length in range(len(payload)):
        with pytest.raises((EOFError, struct.error)):
            block_class.read(io.BytesIO(payload[:length]), context)
    return block


@pytest.mark.parametrize("bs_version", [130, 172, 175])
@pytest.mark.parametrize("populated", [False, True])
def test_skeleton_connection_points_raw(bs_version, populated):
    payload = struct.pack("<II", 0xFFFFFFFF, int(populated))
    if populated:
        payload += struct.pack("<I", 4) + b"Root" + struct.pack("<I", 6) + b"Socket"
        payload += struct.pack("<8f", 0.5, -0.5, 0.5, 0.5, 1, 2, 3, 2)
    block = _raw_record("BSConnectPoint::Parents", payload, bs_version)
    assert block.num_connect_points == int(populated)
    if populated:
        point = block.connect_points[0]
        assert bytes(point.parent.value) == b"Root"
        assert bytes(point.name.value) == b"Socket"
        assert point.rotation.w == 0.5
        assert point.rotation.x == -0.5
        assert point.translation == Vector3(1, 2, 3)
        assert point.scale == 2


@pytest.mark.parametrize("bs_version", [130, 172, 175])
@pytest.mark.parametrize("target,data,body", [(3, 7, 0), (-1, -1, 0xFFFFFFFF)])
def test_skeleton_np_collision_raw(bs_version, target, data, body):
    block = _raw_record(
        "bhkNPCollisionObject", struct.pack("<iHiI", target, 0xFFFF, data, body), bs_version
    )
    assert block.target == target
    assert block.flags == 0xFFFF
    assert block.data == data
    assert block.body_id == body


@pytest.mark.parametrize("bs_version", [130, 172, 175])
@pytest.mark.parametrize("block_name", ["bhkRagdollSystem", "bhkPhysicsSystem"])
@pytest.mark.parametrize("binary", [b"", b"\x00\xff\x80opaque\x00"])
def test_skeleton_opaque_physics_raw(bs_version, block_name, binary):
    block = _raw_record(block_name, struct.pack("<I", len(binary)) + binary, bs_version)
    assert bytes(block.binary_data.data) == binary


@pytest.mark.parametrize("bs_version", [130, 172, 175])
@pytest.mark.parametrize("orthographic", [False, True])
def test_skeleton_camera_raw(bs_version, orthographic):
    payload = struct.pack(
        "<IIiI3f9ffi",
        0xFFFFFFFF,
        0,
        -1,
        0,
        1,
        2,
        3,
        1,
        0,
        0,
        0,
        1,
        0,
        0,
        0,
        1,
        1,
        -1,
    )
    payload += struct.pack(
        "<H6fB5fiII", 3, -2, 2, 1, -1, 0.5, 1000, orthographic, 0, 1, 1, 0, 2, -1, 0, 0
    )
    block = _raw_record("NiCamera", payload, bs_version)
    assert block.translation == Vector3(1, 2, 3)
    assert block.camera_flags == 3
    assert block.frustum_near == 0.5
    assert block.frustum_far == 1000
    assert block.use_orthographic_projection is orthographic
    assert block.lod_adjust == 2
    assert block.scene == -1
