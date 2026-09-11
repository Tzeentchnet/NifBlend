"""Independent raw layouts for integer-array and opaque cloth metadata."""

import io
import struct

import pytest

from nifblend.format.base import ReadContext
from nifblend.io.block_table import _resolve_block_class


def read_record(name, payload, context):
    block_class = _resolve_block_class(name)
    stream = io.BytesIO(payload + b"TAIL")
    block = block_class.read(stream, context)
    assert stream.read() == b"TAIL"
    output = io.BytesIO()
    block.write(output, context)
    assert output.getvalue() == payload
    for length in range(len(payload)):
        with pytest.raises((EOFError, struct.error, ValueError)):
            block_class.read(io.BytesIO(payload[:length]), context)
    return block


@pytest.mark.parametrize("bs_version", [130, 155, 172, 173, 175])
@pytest.mark.parametrize("name_index", [0, 0xFFFFFFFF])
@pytest.mark.parametrize("values", [[], [0, 0x7FFFFFFF, 0x80000000, 0xFFFFFFFF]])
def test_starfield_integer_array_metadata(bs_version, name_index, values):
    context = ReadContext(version=0x14020007, user_version=12, bs_version=bs_version)
    payload = struct.pack("<II", name_index, len(values)) + struct.pack(f"<{len(values)}I", *values)
    block = read_record("NiIntegersExtraData", payload, context)
    assert block.name.index == name_index
    assert block.num_integers == len(values)
    assert list(block.data) == values


@pytest.mark.parametrize("bs_version", [130, 155, 172, 173, 175])
@pytest.mark.parametrize("binary", [b"", b"\x00\xff\x80opaque\x00"])
def test_starfield_cloth_metadata_excludes_name(bs_version, binary):
    context = ReadContext(version=0x14020007, user_version=12, bs_version=bs_version)
    payload = struct.pack("<I", len(binary)) + binary
    block = read_record("BSClothExtraData", payload, context)
    assert not hasattr(block, "name")
    assert bytes(block.binary_data.data) == binary
