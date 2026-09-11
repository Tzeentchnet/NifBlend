"""Raw-byte checks for the boolean width change after Morrowind."""

from __future__ import annotations

import io
import struct

import pytest

from nifblend.format import primitives
from nifblend.format.base import ReadContext
from nifblend.format.generated.blocks import NiNode


@pytest.mark.parametrize("version,bool_format", [(0x04000002, "<I"), (0x04010001, "<B")])
@pytest.mark.parametrize("value", [0, 1, 2, 255])
def test_versioned_boolean_primitive(version, bool_format, value):
    source = io.BytesIO(struct.pack(bool_format, value) + b"TAIL")
    assert primitives.read_bool(source, version=version) is bool(value)
    assert source.read() == b"TAIL"
    target = io.BytesIO()
    primitives.write_bool(target, bool(value), version=version)
    assert target.getvalue() == struct.pack(bool_format, int(bool(value)))


@pytest.mark.parametrize("payload", [b"", b"\0", b"\0\0", b"\0\0\0"])
def test_legacy_boolean_rejects_short_read(payload):
    with pytest.raises(struct.error):
        primitives.read_bool(io.BytesIO(payload), version=0x04000002)


def test_default_boolean_rejects_short_read():
    with pytest.raises(struct.error):
        primitives.read_bool(io.BytesIO())


def test_legacy_boolean_reads_all_four_bytes():
    assert primitives.read_bool(io.BytesIO(struct.pack("<I", 256)), version=0x04000002) is True


@pytest.mark.parametrize("version,bool_format", [(0x04000002, "<I"), (0x04010001, "<B")])
def test_node_boolean_width_preserves_children(version, bool_format):
    context = ReadContext(version=version)
    prefix = struct.pack("<IiiH", 0, -1, -1, 10)
    transform = struct.pack("<16f", 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 1, 0, 0, 0)
    payload = (
        prefix
        + transform
        + struct.pack("<I", 0)
        + struct.pack(bool_format, 0)
        + struct.pack("<IiI", 1, 7, 0)
    )
    source = io.BytesIO(payload + b"TAIL")

    node = NiNode.read(source, context)

    assert node.has_bounding_volume is False
    assert node.num_children == 1
    assert node.children == [7]
    assert source.read() == b"TAIL"
    target = io.BytesIO()
    node.write(target, context)
    assert target.getvalue() == payload
