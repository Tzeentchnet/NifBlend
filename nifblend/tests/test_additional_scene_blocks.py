"""Raw layouts and traversal for additional external-corpus scene records."""

import io
import struct
from types import SimpleNamespace

import numpy as np
import pytest

from nifblend.bridge.armature_in import compute_world_transforms, is_armature_node
from nifblend.format.base import ReadContext
from nifblend.format.generated.blocks import NiNode
from nifblend.format.generated.structs import Matrix33, Vector3, string
from nifblend.io.block_table import _resolve_block_class


def _node_payload(context):
    node = NiNode(
        name=string(index=0xFFFFFFFF), translation=Vector3(2, 3, 4),
        rotation=Matrix33(m11=1, m22=1, m33=1), scale=1,
        num_children=1, children=[1],
    )
    stream = io.BytesIO()
    node.write(stream, context)
    return stream.getvalue()


@pytest.mark.parametrize("bs_version", [34, 83, 100, 130])
@pytest.mark.parametrize("node_type", ["BSOrderedNode", "BSMultiBoundNode"])
def test_additional_node_layout_and_world_transform(bs_version, node_type):
    context = ReadContext(version=0x14020007, user_version=12, bs_version=bs_version)
    suffix = (
        struct.pack("<4fB", 1, 2, 3, 4, 1) if node_type == "BSOrderedNode"
        else struct.pack("<i", -1) + (struct.pack("<I", 0) if bs_version >= 83 else b"")
    )
    payload = _node_payload(context) + suffix
    source = io.BytesIO(payload + b"TAIL")
    decoded = _resolve_block_class(node_type).read(source, context)
    assert source.read() == b"TAIL"
    assert is_armature_node(decoded)
    assert decoded.children == [1]
    if node_type == "BSOrderedNode":
        assert decoded.alpha_sort_bound.w == 4
        assert decoded.static_bound is True
    else:
        assert decoded.multi_bound == -1
    output = io.BytesIO()
    decoded.write(output, context)
    assert output.getvalue() == payload
    child = NiNode(translation=Vector3(5, 6, 7), rotation=Matrix33(m11=1, m22=1, m33=1), scale=1)
    table = SimpleNamespace(blocks=[decoded, child], footer=SimpleNamespace(roots=[0]))
    world = compute_world_transforms(table)
    np.testing.assert_array_equal(world[1][:3, 3], [7, 9, 11])
    with pytest.raises(struct.error):
        _resolve_block_class(node_type).read(io.BytesIO(payload[:-1]), context)


def test_multibound_obb_raw_matrix():
    context = ReadContext(version=0x14020007, user_version=12, bs_version=100)
    payload = struct.pack("<15f", 1, 2, 3, 4, 5, 6, 0, -1, 0, 1, 0, 0, 0, 0, 1)
    source = io.BytesIO(payload + b"TAIL")
    block = _resolve_block_class("BSMultiBoundOBB").read(source, context)
    assert source.read() == b"TAIL"
    assert block.center == Vector3(1, 2, 3)
    assert block.size == Vector3(4, 5, 6)
    assert block.rotation.m12 == -1
    assert block.rotation.m21 == 1
    output = io.BytesIO()
    block.write(output, context)
    assert output.getvalue() == payload


@pytest.mark.parametrize("names", [[], [b"Bone", b"Arm", b""]])
def test_skin_attach_uses_inline_sized_names(names):
    context = ReadContext(version=0x14020007, user_version=12, bs_version=172)
    payload = struct.pack("<II", 0xFFFFFFFF, len(names)) + b"".join(
        struct.pack("<I", len(name)) + name for name in names
    )
    source = io.BytesIO(payload + b"TAIL")
    block = _resolve_block_class("SkinAttach").read(source, context)
    assert [bytes(name.value) for name in block.bones] == names
    assert source.read() == b"TAIL"
    output = io.BytesIO()
    block.write(output, context)
    assert output.getvalue() == payload
    with pytest.raises(struct.error):
        _resolve_block_class("SkinAttach").read(io.BytesIO(payload[:-1]), context)
