"""Independent framing for the zero tags in table-based NIF 5.x through 10.1."""

import io
import struct

import pytest

from nifblend.format.base import ReadContext
from nifblend.format.generated.blocks import NiNode
from nifblend.format.generated.structs import Footer, Header, Matrix33, SizedString, Vector3, string
from nifblend.io.block_table import _has_block_tag, _resolve_block_class, read_nif, write_nif
from nifblend.io.header import write_nif_header


def _tagged_file(tag=0):
    context = ReadContext(version=0x0A010000)
    header = Header(
        version=context.version, num_blocks=2, num_block_types=1,
        block_types=[SizedString(length=6, value=list(b"NiNode"))], block_type_index=[0, 0],
    )
    stream = io.BytesIO()
    write_nif_header(stream, header, context)
    offset = stream.tell()
    for _ in range(2):
        stream.write(struct.pack("<I", tag))
        NiNode(
            name=string(string=SizedString(length=4, value=list(b"Node"))),
            translation=Vector3(), rotation=Matrix33(m11=1, m22=1, m33=1), scale=1,
        ).write(stream, context)
    Footer(num_roots=1, roots=[0]).write(stream, context)
    return stream.getvalue(), offset


def test_tagged_records_read_and_write():
    payload, _ = _tagged_file()
    source = io.BytesIO(payload + b"TAIL")
    table = read_nif(source)
    assert len(table.blocks) == 2
    assert table.footer.roots == [0]
    assert source.read() == b"TAIL"
    output = io.BytesIO()
    write_nif(output, table)
    assert output.getvalue() == payload


def test_nonzero_tag_has_block_and_offset():
    payload, offset = _tagged_file(7)
    with pytest.raises(ValueError, match=rf"block 0 .*nonzero tag 0x7 at {offset}"):
        read_nif(io.BytesIO(payload))


def test_classic_specular_flags_raw_record():
    context = ReadContext(version=0x0A010000)
    payload = struct.pack("<IiIH", 0, 0, 0xFFFFFFFF, 1)
    source = io.BytesIO(payload + b"TAIL")
    block = _resolve_block_class("NiSpecularProperty").read(source, context)
    assert int(block.flags) == 1
    assert source.read() == b"TAIL"
    output = io.BytesIO()
    block.write(output, context)
    assert output.getvalue() == payload


@pytest.mark.parametrize("version, expected", [
    (0x04000002, False), (0x05000000, False), (0x05000001, True),
    (0x0A010000, True), (0x0A01006A, True), (0x0A01006B, False), (0x14000004, False),
])
def test_tag_version_boundaries_and_collision_exception(version, expected):
    assert _has_block_tag(version, "NiNode") is expected
    assert not _has_block_tag(version, "bhkRigidBody")
