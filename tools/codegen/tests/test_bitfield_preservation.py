"""Packed bitfield edits must preserve bits not named by the schema."""

from __future__ import annotations

import io
import operator
import struct
from dataclasses import replace
from pathlib import Path

import pytest

from nifblend.format.base import ReadContext
from nifblend.format.generated import bitfields
from tools.codegen.emit import _snake
from tools.codegen.parser import parse_schema

_STORAGE_FORMATS = {
    "byte": "<B",
    "ubyte": "<B",
    "ushort": "<H",
    "uint": "<I",
    "ulittle32": "<I",
    "uint64": "<Q",
}


@pytest.fixture(scope="module")
def schema():
    return parse_schema(Path(__file__).resolve().parents[3] / "nifblend" / "schema" / "nif.xml")


@pytest.mark.parametrize("name", bitfields.__all__)
@pytest.mark.parametrize("pattern", [0, 0xA5A5A5A5A5A5A5A5, -1])
def test_generated_bitfield_preserves_raw_and_edited_bits(schema, name, pattern):
    specification = schema.bitfields[name]
    storage_format = _STORAGE_FORMATS[specification.storage]
    storage_mask = (1 << (8 * struct.calcsize(storage_format))) - 1
    expected = pattern & storage_mask
    payload = struct.pack(storage_format, expected)
    source = io.BytesIO(payload + b"TAIL")
    context = ReadContext(version=0x14020007)
    decoded = getattr(bitfields, name).read(source, context)

    assert int(decoded) == expected
    assert operator.index(decoded) == expected
    assert decoded & storage_mask == expected
    assert decoded | 0 == expected
    assert decoded >> 1 == expected >> 1
    assert decoded << 1 == expected << 1
    assert source.read() == b"TAIL"
    output = io.BytesIO()
    decoded.write(output, context)
    assert output.getvalue() == payload

    for member in specification.members:
        field_name = _snake(member.name)
        value_mask = (1 << member.width) - 1
        value = 0 if getattr(decoded, field_name) else value_mask
        setattr(decoded, field_name, value)
        expected = (expected & ~(value_mask << member.pos)) | (value << member.pos)
        assert int(decoded) == expected
        copied = replace(decoded)
        assert int(copied) == expected
        output = io.BytesIO()
        copied.write(output, context)
        assert output.getvalue() == struct.pack(storage_format, expected)


@pytest.mark.parametrize("name", bitfields.__all__)
def test_generated_bitfield_keeps_positional_construction(schema, name):
    specification = schema.bitfields[name]
    values = [(1 << member.width) - 1 for member in specification.members]
    expected = 0
    for member, value in zip(specification.members, values, strict=True):
        expected |= value << member.pos

    block_class = getattr(bitfields, name)
    assert int(block_class()) == 0
    assert int(block_class(*values)) == expected
