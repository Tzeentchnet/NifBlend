"""Independent wire fixtures for compressed Havok collision records."""

from __future__ import annotations

import io
import struct
from types import SimpleNamespace

import pytest

from nifblend.format.base import ReadContext
from nifblend.io.block_table import _resolve_block_class


def _empty_compressed_data_payload():
    return struct.pack(
        "<4If8fBB10I",
        17,
        18,
        0x3FFFF,
        0x1FFFF,
        0.125,
        -1,
        -2,
        -3,
        0,
        4,
        5,
        6,
        0,
        0,
        1,
        *([0] * 10),
    )


@pytest.mark.parametrize("bs_version", [83, 100])
def test_compressed_collision_empty_data_raw_payload(bs_version):
    context = ReadContext(version=0x14020007, user_version=12, bs_version=bs_version)
    payload = _empty_compressed_data_payload()
    assert len(payload) == 94
    source = io.BytesIO(payload + b"TAIL")
    decoded = _resolve_block_class("bhkCompressedMeshShapeData").read(source, context)
    assert decoded.bits_per_index == 17
    assert decoded.mask_w_index == 0x3FFFF
    assert decoded.error == 0.125
    assert decoded.chunk_materials == []
    assert decoded.chunk_transforms == []
    assert decoded.big_verts == []
    assert decoded.big_tris == []
    assert decoded.chunks == []
    assert source.read() == b"TAIL"
    output = io.BytesIO()
    decoded.write(output, context)
    assert output.getvalue() == payload


@pytest.mark.parametrize("length", [0, 19, 51, 53, 57, 69, 77, 89, 93])
def test_compressed_collision_data_rejects_short_payload(length):
    context = ReadContext(version=0x14020007, user_version=12, bs_version=100)
    with pytest.raises((struct.error, EOFError)):
        _resolve_block_class("bhkCompressedMeshShapeData").read(
            io.BytesIO(_empty_compressed_data_payload()[:length]), context
        )


def _populated_compressed_data_payload():
    payload = _empty_compressed_data_payload()[:66]
    payload += struct.pack("<IIBBHIBBH", 2, 0xFFFFFFFF, 1, 0xFF, 0xFFFF, 0, 0, 0, 0)
    payload += struct.pack("<II16f", 0, 2, 1, -2, 3, 0, 0, 0, 0, 1, -4, 5, -6, 0, 0, 0, 1, 0)
    payload += struct.pack("<I12f", 3, -1, -2, -3, 0, 4, 5, 6, 0, 7, 8, 9, 0)
    payload += struct.pack("<I3HIH", 1, 0, 1, 2, 0xFFFFFFFF, 0xFFFF)
    payload += struct.pack("<I", 2)
    payload += struct.pack("<4fIHHI", 1, -2, 3, 0, 1, 0xFFFF, 1, 9)
    payload += struct.pack("<9H", 0, 1, 2, 1000, 2000, 3000, 65535, 32768, 7)
    payload += struct.pack("<I3HIHI3H", 3, 0, 1, 2, 1, 3, 3, 0xFFFF, 0x8000, 0)
    payload += struct.pack("<4fIHH4I", -4, 5, -6, 0, 0, 0, 0, 0, 0, 0, 0)
    payload += struct.pack("<I", 0)
    return payload


@pytest.mark.parametrize("bs_version", [83, 100])
def test_compressed_collision_populated_data_raw_payload(bs_version):
    context = ReadContext(version=0x14020007, user_version=12, bs_version=bs_version)
    payload = _populated_compressed_data_payload()
    source = io.BytesIO(payload + b"TAIL")
    decoded = _resolve_block_class("bhkCompressedMeshShapeData").read(source, context)
    assert decoded.num_materials == 2
    assert int(decoded.chunk_materials[0].material) == 0xFFFFFFFF
    assert decoded.num_transforms == 2
    assert decoded.chunk_transforms[1].translation.z == -6
    assert decoded.chunk_transforms[1].rotation.z == 1
    assert decoded.num_big_verts == 3
    assert decoded.big_verts[2].y == 8
    assert decoded.num_big_tris == 1
    assert decoded.big_tris[0].triangle.v3 == 2
    assert decoded.big_tris[0].material == 0xFFFFFFFF
    assert decoded.num_chunks == 2
    chunk = decoded.chunks[0]
    assert chunk.num_vertices == 9
    assert len(chunk.vertices) == 3
    assert chunk.vertices[2].x == 65535
    assert chunk.vertices[2].y == 32768
    assert list(chunk.indices) == [0, 1, 2]
    assert list(chunk.strips) == [3]
    assert chunk.reference == 0xFFFF
    assert chunk.transform_index == 1
    assert decoded.chunks[1].vertices == []
    assert source.read() == b"TAIL"
    output = io.BytesIO()
    decoded.write(output, context)
    assert output.getvalue() == payload


def _compressed_shape_payload(target, data):
    return struct.pack(
        "<iI11fi", target, 0xFFFFFFFF, 0.125, 0.25, 1, 2, 3, 0, 0.125, 4, 5, 6, 0, data
    )


@pytest.mark.parametrize("bs_version", [83, 100])
@pytest.mark.parametrize("target, data", [(1, 2), (-1, -1)])
def test_compressed_collision_shape_raw_payload(bs_version, target, data):
    context = ReadContext(version=0x14020007, user_version=12, bs_version=bs_version)
    payload = _compressed_shape_payload(target, data)
    assert len(payload) == 56
    source = io.BytesIO(payload + b"TAIL")
    decoded = _resolve_block_class("bhkCompressedMeshShape").read(source, context)
    assert decoded.target == target
    assert decoded.data == data
    assert decoded.user_data == 0xFFFFFFFF
    assert decoded.radius == decoded.radius_copy == 0.125
    assert decoded.scale.z == 3
    assert decoded.scale_copy.z == 6
    assert source.read() == b"TAIL"
    output = io.BytesIO()
    decoded.write(output, context)
    assert output.getvalue() == payload


def _mopp_payload(shape, code):
    return (
        struct.pack("<i12sfI4fB", shape, b"MOPP_PADDING", 0.5, len(code), 1, -2, 3, 256, 1) + code
    )


@pytest.mark.parametrize("bs_version", [83, 100])
@pytest.mark.parametrize("shape, code", [(3, b"\x00\xff\x80\x01"), (-1, b"")])
def test_compressed_collision_mopp_raw_payload(bs_version, shape, code):
    context = ReadContext(version=0x14020007, user_version=12, bs_version=bs_version)
    payload = _mopp_payload(shape, code)
    source = io.BytesIO(payload + b"TAIL")
    decoded = _resolve_block_class("bhkMoppBvTreeShape").read(source, context)
    assert decoded.shape == shape
    assert bytes(decoded.unused_01) == b"MOPP_PADDING"
    assert decoded.scale == 0.5
    assert decoded.mopp_code.offset.w == 256
    assert int(decoded.mopp_code.build_type) == 1
    assert bytes(decoded.mopp_code.data) == code
    assert source.read() == b"TAIL"
    output = io.BytesIO()
    decoded.write(output, context)
    assert output.getvalue() == payload


@pytest.mark.parametrize(
    "block_name, payload",
    [
        ("bhkCompressedMeshShapeData", _populated_compressed_data_payload()),
        ("bhkCompressedMeshShape", _compressed_shape_payload(1, 2)),
        ("bhkMoppBvTreeShape", _mopp_payload(3, b"\x00\xff\x80\x01")),
    ],
)
def test_compressed_collision_populated_records_reject_every_truncation(block_name, payload):
    context = ReadContext(version=0x14020007, user_version=12, bs_version=100)
    for length in range(len(payload)):
        with pytest.raises((struct.error, EOFError)):
            _resolve_block_class(block_name).read(io.BytesIO(payload[:length]), context)


@pytest.mark.parametrize("bs_version", [83, 100])
def test_compressed_collision_nonzero_root_cancelled_without_visible_mesh(
    tmp_path, monkeypatch, bs_version
):
    from nifblend.bridge.armature_in import compute_world_transforms
    from nifblend.format.generated.blocks import BSFadeNode, bhkCollisionObject
    from nifblend.format.generated.structs import (
        BSStreamHeader,
        ExportString,
        Footer,
        Header,
        Matrix33,
        Vector3,
    )
    from nifblend.format.generated.structs import string as nif_string
    from nifblend.io.block_table import BlockTable, read_nif, write_nif
    from nifblend.ops import import_nif

    context = ReadContext(version=0x14020007, user_version=12, bs_version=bs_version)
    rigid_body = bytearray(244)
    struct.pack_into("<i", rigid_body, 0, 4)
    rigid_body += struct.pack("<IH", 0, 0)
    root = BSFadeNode(
        name=nif_string(index=0xFFFFFFFF),
        controller=-1,
        translation=Vector3(3, 4, 5),
        rotation=Matrix33(m11=1, m22=1, m33=1),
        scale=1,
        collision_object=6,
        num_children=1,
        children=[-1],
    )
    blocks = [
        _resolve_block_class("BSXFlags").read(
            io.BytesIO(struct.pack("<II", 0xFFFFFFFF, 2)), context
        ),
        root,
        _resolve_block_class("bhkCompressedMeshShapeData").read(
            io.BytesIO(_populated_compressed_data_payload()), context
        ),
        _resolve_block_class("bhkCompressedMeshShape").read(
            io.BytesIO(_compressed_shape_payload(1, 2)), context
        ),
        _resolve_block_class("bhkMoppBvTreeShape").read(
            io.BytesIO(_mopp_payload(3, b"\x00\xff\x80\x01")), context
        ),
        _resolve_block_class("bhkRigidBody").read(io.BytesIO(rigid_body), context),
        bhkCollisionObject(target=1, flags=0x81, body=5),
    ]
    empty = ExportString(length=0, value=[])
    table = BlockTable(
        header=Header(
            version=context.version,
            endian_type=1,
            user_version=context.user_version,
            bs_header=BSStreamHeader(
                bs_version=bs_version, author=empty, process_script=empty, export_script=empty
            ),
        ),
        blocks=blocks,
        footer=Footer(num_roots=1, roots=[1]),
        ctx=context,
    )
    path = tmp_path / "collision_only.nif"
    with path.open("wb") as stream:
        write_nif(stream, table)
    with path.open("rb") as stream:
        decoded = read_nif(stream)
        assert stream.read() == b""
    assert decoded.footer.roots == [1]
    assert list(compute_world_transforms(decoded)) == [1]
    assert decoded.blocks[6].target == 1
    assert decoded.blocks[6].body == 5
    reports = []
    linked = []
    operator = import_nif.NIFBLEND_OT_import_nif()
    operator.filepath = str(path)
    operator.report = lambda severity, message: reports.append((severity, message))
    scene_context = SimpleNamespace(
        collection=SimpleNamespace(objects=SimpleNamespace(link=linked.append))
    )
    monkeypatch.setattr(import_nif.bpy, "context", scene_context, raising=False)
    monkeypatch.setattr(
        import_nif.bpy, "data", SimpleNamespace(user_map=lambda: {}), raising=False
    )
    monkeypatch.setattr(import_nif, "get_prefs", lambda context: None)

    result = import_nif.NIFBLEND_OT_import_nif.execute(operator, scene_context)

    assert result == {"CANCELLED"}
    assert linked == []
    assert any(
        severity == {"WARNING"} and "Havok collision and constraints" in message
        for severity, message in reports
    )
    assert any(
        severity == {"WARNING"} and "No geometry blocks" in message for severity, message in reports
    )
    assert not any(severity == {"ERROR"} for severity, message in reports)
