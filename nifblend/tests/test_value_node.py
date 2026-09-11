"""Binary layout coverage for Bethesda value nodes."""

from __future__ import annotations

import io
import struct

import pytest

from nifblend.format.base import ReadContext
from nifblend.format.generated.blocks import NiNode
from nifblend.format.generated.structs import Matrix33, Vector3, string
from nifblend.io.block_table import _resolve_block_class


def _node_payload(context):
    node = NiNode(
        name=string(index=0xFFFFFFFF),
        translation=Vector3(2, 3, 4),
        rotation=Matrix33(m11=1, m22=1, m33=1),
        scale=1,
        num_children=2,
        children=[3, 7],
    )
    output = io.BytesIO()
    node.write(output, context)
    return output.getvalue()


@pytest.mark.parametrize("bs_version", [83, 100, 130, 155])
@pytest.mark.parametrize("value, flags", [(0, 0), (0x80000000, 3), (0xFFFFFFFF, 255)])
def test_value_node_payload(bs_version, value, flags):
    context = ReadContext(version=0x14020007, user_version=12, bs_version=bs_version)
    payload = _node_payload(context) + struct.pack("<IB", value, flags)
    source = io.BytesIO(payload + b"TAIL")

    decoded = _resolve_block_class("BSValueNode").read(source, context)

    assert decoded.children == [3, 7]
    assert decoded.translation == Vector3(2, 3, 4)
    assert decoded.value == value
    assert decoded.value_node_flags == flags
    assert source.read() == b"TAIL"
    output = io.BytesIO()
    decoded.write(output, context)
    assert output.getvalue() == payload


@pytest.mark.parametrize("length", [0, 1, 3, 4])
def test_value_node_rejects_truncated_suffix(length):
    context = ReadContext(version=0x14020007, user_version=12, bs_version=83)
    payload = _node_payload(context) + struct.pack("<IB", 7, 3)[:length]
    with pytest.raises(struct.error):
        _resolve_block_class("BSValueNode").read(io.BytesIO(payload), context)
