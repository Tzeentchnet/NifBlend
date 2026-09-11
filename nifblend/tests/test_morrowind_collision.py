"""Morrowind collision-root records and visual import boundaries."""

from __future__ import annotations

import io
import struct
from types import SimpleNamespace

import pytest

from nifblend.format.base import ReadContext
from nifblend.format.generated.blocks import NiNode, NiTriShape, NiTriShapeData, RootCollisionNode
from nifblend.format.generated.structs import Vector3
from nifblend.io.block_table import _resolve_block_class
from nifblend.ops import import_nif


def _root_payload(children):
    prefix = struct.pack("<IiiH", 0, -1, -1, 10)
    transform = struct.pack("<16f", 2, 3, 4, 1, 0, 0, 0, 1, 0, 0, 0, 1, 1, 0, 0, 0)
    return (
        prefix
        + transform
        + struct.pack("<III", 0, 0, len(children))
        + b"".join(struct.pack("<i", child) for child in children)
        + struct.pack("<I", 0)
    )


@pytest.mark.parametrize("children", [[], [-1], [0, 7, -1]])
def test_root_collision_node_raw_payload(children):
    context = ReadContext(version=0x04000002)
    payload = _root_payload(children)
    source = io.BytesIO(payload + b"TAIL")

    decoded = _resolve_block_class("RootCollisionNode").read(source, context)

    assert decoded.translation == Vector3(2, 3, 4)
    assert decoded.has_bounding_volume is False
    assert decoded.children == children
    assert source.read() == b"TAIL"
    output = io.BytesIO()
    decoded.write(output, context)
    assert output.getvalue() == payload


@pytest.mark.parametrize("missing_bytes", [1, 4, 5, 8])
def test_root_collision_node_rejects_short_payload(missing_bytes):
    context = ReadContext(version=0x04000002)
    payload = _root_payload([7])
    with pytest.raises(struct.error):
        _resolve_block_class("RootCollisionNode").read(
            io.BytesIO(payload[:-missing_bytes]), context
        )


@pytest.mark.parametrize(
    "blocks, expected",
    [
        ([], set()),
        ([NiNode(children=[1]), NiTriShape(data=2), NiTriShapeData()], set()),
        (
            [
                RootCollisionNode(children=[1, -1, 0xFFFFFFFF, 99]),
                NiNode(children=[2, 0]),
                NiTriShape(data=3),
                NiTriShapeData(),
            ],
            {0, 1, 2},
        ),
        (
            [
                NiNode(children=[1, 2]),
                RootCollisionNode(children=[3]),
                NiTriShape(data=4),
                NiTriShape(data=4),
                NiTriShapeData(),
            ],
            {1, 3},
        ),
    ],
)
def test_collision_subtree_indices(blocks, expected):
    table = SimpleNamespace(blocks=blocks)
    assert import_nif._morrowind_collision_indices(table) == expected
