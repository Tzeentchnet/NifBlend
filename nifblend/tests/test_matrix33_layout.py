"""Matrix wire fixtures independent of the generated serializer."""

from __future__ import annotations

import io
import struct
from types import SimpleNamespace

import numpy as np
import pytest

from nifblend.bridge.armature_in import compute_world_transforms
from nifblend.format.base import ReadContext
from nifblend.format.generated.structs import Matrix33, Vector3


@pytest.mark.parametrize("version", [0x04000002, 0x14000005, 0x14020007])
@pytest.mark.parametrize("values", [(0, -1, 0, 1, 0, 0, 0, 0, 1), (0, 0, 1, 1, 0, 0, 0, 1, 0)])
def test_matrix33_raw_rotation(version, values):
    context = ReadContext(version=version)
    payload = struct.pack("<9f", *values)
    source = io.BytesIO(payload + b"TAIL")
    decoded = Matrix33.read(source, context)
    actual = [getattr(decoded, f"m{row}{column}") for row in range(1, 4) for column in range(1, 4)]
    assert actual == list(values)
    assert source.read() == b"TAIL"
    output = io.BytesIO()
    decoded.write(output, context)
    assert output.getvalue() == payload


@pytest.mark.parametrize("version", [0x04000002, 0x14000005, 0x14020007])
def test_matrix33_named_values_write_row_major(version):
    matrix = Matrix33(m11=0, m12=-1, m13=0, m21=1, m22=0, m23=0, m31=0, m32=0, m33=1)
    output = io.BytesIO()
    matrix.write(output, ReadContext(version=version))
    assert output.getvalue() == struct.pack("<9f", 0, -1, 0, 1, 0, 0, 0, 0, 1)


def test_matrix33_positional_constructor_order_unchanged():
    matrix = Matrix33(*range(1, 10))
    assert (
        matrix.m11,
        matrix.m21,
        matrix.m31,
        matrix.m12,
        matrix.m22,
        matrix.m32,
        matrix.m13,
        matrix.m23,
        matrix.m33,
    ) == tuple(range(1, 10))


@pytest.mark.parametrize("length", [0, 3, 15, 31, 35])
def test_matrix33_rejects_short_payload(length):
    payload = struct.pack("<9f", *range(9))
    with pytest.raises(struct.error):
        Matrix33.read(io.BytesIO(payload[:length]), ReadContext())


def test_matrix33_raw_rotation_places_child_on_positive_y():
    rotation = Matrix33.read(
        io.BytesIO(struct.pack("<9f", 0, -1, 0, 1, 0, 0, 0, 0, 1)), ReadContext()
    )
    parent = SimpleNamespace(rotation=rotation, translation=Vector3(3, 0, 0), scale=2, children=[1])
    child = SimpleNamespace(
        rotation=Matrix33(m11=1, m22=1, m33=1), translation=Vector3(1, 0, 0), scale=1, children=[]
    )
    table = SimpleNamespace(blocks=[parent, child], footer=SimpleNamespace(roots=[0]))
    world = compute_world_transforms(table)[1]
    np.testing.assert_array_equal(world[:3, 3], [3, 2, 0])
    np.testing.assert_array_equal(world[:3, :3], [[0, -2, 0], [2, 0, 0], [0, 0, 2]])
