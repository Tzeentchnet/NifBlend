"""Attachment and embedded-geometry contracts needed by packed Starfield models."""

import io
import struct

import pytest

from nifblend.format.base import ReadContext
from nifblend.io.block_table import _resolve_block_class


def _embedded_wire():
    payload = struct.pack("<II3HfII", 2, 3, 0, 1, 2, 1.0, 0, 3)
    payload += struct.pack("<9h", 0, 0, 0, 32767, 0, 0, 0, 32767, 0)
    payload += struct.pack("<I6eII", 3, 0, 0, 1, 0, 0, 1, 0, 0)
    payload += struct.pack("<I3II3I", 3, 0, 0, 0, 3, 0, 0, 0)
    return payload + struct.pack("<4I", 0, 0, 0, 0)


def _geometry_prefix(flags):
    payload = struct.pack("<IIiI", 0xFFFFFFFF, 0, -1, flags)
    payload += struct.pack("<3f9ffi", 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 1, -1)
    return payload + struct.pack("<10f3i", *([0.0] * 10), -1, -1, -1)


@pytest.mark.parametrize("embedded", [False, True])
def test_starfield_geometry_mesh_storage(embedded):
    context = ReadContext(version=0x14020007, user_version=12, bs_version=173)
    inner = _embedded_wire() if embedded else struct.pack("<I", 4) + b"test"
    payload = _geometry_prefix(526 if embedded else 14)
    payload += b"\x01" + struct.pack("<III", 3, 3, 64) + inner + b"\x00" * 3
    block_class = _resolve_block_class("BSGeometry")
    stream = io.BytesIO(payload + b"TAIL")
    block = block_class.read(stream, context)
    assert stream.read() == b"TAIL"
    assert context.arg == 0
    mesh = block.meshes[0].mesh
    if embedded:
        assert mesh.mesh_path is None
        assert mesh.mesh_data.positions.shape == (3, 3)
        assert mesh.mesh_data.triangles.tolist() == [[0, 1, 2]]
    else:
        assert bytes(mesh.mesh_path.value) == b"test"
        assert mesh.mesh_data is None
    output = io.BytesIO()
    block.write(output, context)
    assert context.arg == 0
    assert output.getvalue() == payload


def test_starfield_embedded_counts_rejected_and_context_restored():
    context = ReadContext(version=0x14020007, user_version=12, bs_version=173)
    payload = _geometry_prefix(512) + b"\x01" + struct.pack("<III", 3, 4, 64)
    payload += _embedded_wire() + b"\x00" * 3
    with pytest.raises(ValueError, match="counts"):
        _resolve_block_class("BSGeometry").read(io.BytesIO(payload), context)
    assert context.arg == 0


def test_starfield_embedded_bridge_needs_no_external_geometry():
    from nifblend.bridge.external_assets import StaticExternalAssetResolver
    from nifblend.bridge.games.starfield import walk_bsgeometry_external

    context = ReadContext(version=0x14020007, user_version=12, bs_version=173)
    payload = _geometry_prefix(512) + b"\x01" + struct.pack("<III", 3, 3, 64)
    payload += _embedded_wire() + b"\x00" * 3
    block = _resolve_block_class("BSGeometry").read(io.BytesIO(payload), context)
    imports, warnings = walk_bsgeometry_external(
        block, resolver=StaticExternalAssetResolver(meshes={}), name_prefix="Embedded_"
    )
    assert not warnings
    assert len(imports) == 1
    assert imports[0].mesh_path == ""
    assert imports[0].mesh.name == "Embedded_LOD0"
    assert imports[0].mesh.triangles.tolist() == [[0, 1, 2]]
    assert imports[0].mesh.positions[1, 0] == pytest.approx(69.969)


@pytest.mark.parametrize("bs_version", [130, 173, 175])
@pytest.mark.parametrize("skinned", [False, True])
@pytest.mark.parametrize("names", [[], [b"Magazine"], [b"Socket", b"Other"]])
def test_starfield_attachment_children_raw(bs_version, skinned, names):
    context = ReadContext(version=0x14020007, user_version=12, bs_version=bs_version)
    payload = struct.pack("<IBI", 0xFFFFFFFF, skinned, len(names))
    payload += b"".join(struct.pack("<I", len(name)) + name for name in names)
    block_class = _resolve_block_class("BSConnectPoint::Children")
    stream = io.BytesIO(payload + b"TAIL")
    block = block_class.read(stream, context)
    assert block.skinned is skinned
    assert block.num_points == len(names)
    assert [bytes(name.value) for name in block.point_name] == names
    assert stream.read() == b"TAIL"
    output = io.BytesIO()
    block.write(output, context)
    assert output.getvalue() == payload
    for length in range(len(payload)):
        with pytest.raises((EOFError, struct.error)):
            block_class.read(io.BytesIO(payload[:length]), context)
