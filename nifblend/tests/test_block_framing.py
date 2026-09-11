"""Independent byte fixtures for version-dependent block framing."""

from __future__ import annotations

import io
import struct

import pytest

from nifblend.format.base import ReadContext
from nifblend.format.generated.blocks import BSAnimNotes
from nifblend.format.generated.structs import Footer, Header
from nifblend.io.block_table import BlockTable, read_nif, write_nif


def _legacy_bytes(version: int, version_text: str, count: int) -> bytes:
    magic = f"NetImmerse File Format, Version {version_text}\n".encode("ascii")
    block = struct.pack("<I", len(b"BSAnimNotes")) + b"BSAnimNotes" + struct.pack("<H", 0)
    roots = struct.pack("<Ii", 1, count - 1) if count else struct.pack("<I", 0)
    return magic + struct.pack("<II", version, count) + block * count + roots


@pytest.mark.parametrize("version,version_text", [(0x04000002, "4.0.0.2"), (0x04020200, "4.2.2.0")])
@pytest.mark.parametrize("count", [0, 1, 3])
def test_legacy_inline_type_read(version, version_text, count):
    source = io.BytesIO(_legacy_bytes(version, version_text, count))

    table = read_nif(source)

    assert len(table.blocks) == count
    assert all(type(block) is BSAnimNotes for block in table.blocks)
    assert [table.block_type_name(index) for index in range(count)] == ["BSAnimNotes"] * count
    assert table.footer.roots == ([count - 1] if count else [])
    assert source.read() == b""


@pytest.mark.parametrize("version,version_text", [(0x04000002, "4.0.0.2"), (0x04020200, "4.2.2.0")])
@pytest.mark.parametrize("count", [0, 1, 3])
def test_legacy_inline_type_write(version, version_text, count):
    table = BlockTable(
        header=Header(version=version),
        ctx=ReadContext(version=version),
        blocks=[BSAnimNotes() for _ in range(count)],
        footer=Footer(num_roots=int(count > 0), roots=[count - 1] if count else []),
    )
    target = io.BytesIO()

    write_nif(target, table)

    assert target.getvalue() == _legacy_bytes(version, version_text, count)
