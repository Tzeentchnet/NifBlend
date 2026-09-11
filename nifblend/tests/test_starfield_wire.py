"""Independent Starfield wire records based on pinned nifly field layouts."""

import io
import struct

import numpy as np
import pytest

from nifblend.format.starfield_mesh import read_starfield_mesh, write_starfield_mesh


def _wire(version=2, scale=1.0):
    payload = struct.pack("<II3HfII", version, 3, 0, 1, 2, scale, 2, 3)
    payload += struct.pack("<9h", -32768, 0, 32767, 16384, -16384, 0, 0, 32767, 0)
    payload += struct.pack("<I6e", 3, 0, 0, 1, 0, 0, 1)
    payload += struct.pack("<II", 0, 0)
    packed = 512 | (512 << 10) | (1023 << 20)
    payload += struct.pack("<I3I", 3, packed, packed, packed)
    payload += struct.pack("<I3I", 3, packed | (3 << 30), packed, packed)
    payload += struct.pack("<I12H", 6, 300, 65535, 1, 0, 2, 32768, 300, 32767, 1, 65535, 0, 0)
    payload += struct.pack("<II3H", 1, 3, 2, 1, 0)
    payload += struct.pack("<I4II6f", 1, 3, 0, 1, 0, 1, 0, 0, 0, 1, 2, 3)
    return payload


@pytest.mark.parametrize("version", [1, 2])
@pytest.mark.parametrize("scale", [1.0, 2.0])
def test_starfield_independent_sections(version, scale):
    payload = _wire(version, scale)
    source = io.BytesIO(payload + b"TAIL")
    data = read_starfield_mesh(source)
    assert source.read() == b"TAIL"
    expected = np.array([[-1, 0, 1], [16384 / 32767, -.5, 0], [0, 1, 0]], dtype=np.float32) * scale
    np.testing.assert_array_equal(data.positions, expected)
    np.testing.assert_array_equal(data.triangles, [[0, 1, 2]])
    np.testing.assert_array_equal(data.normals, np.tile(np.array([1 / 1023, 1 / 1023, 1], dtype=np.float32), (3, 1)))
    np.testing.assert_array_equal(data.bone_indices, [[300, 1], [2, 300], [1, 0]])
    np.testing.assert_allclose(data.bone_weights.sum(axis=1), 1, atol=1e-7)
    np.testing.assert_array_equal(data.lods[0].triangles, [[2, 1, 0]])
    np.testing.assert_array_equal(data.meshlets, [[3, 0, 1, 0]])
    np.testing.assert_array_equal(data.cull_data, [[0, 0, 0, 1, 2, 3]])
    np.testing.assert_array_equal(data.tangent_signs, [1, -1, -1])
    output = io.BytesIO()
    write_starfield_mesh(output, data)
    assert output.getvalue() == payload


@pytest.mark.parametrize("cut", [1, 4, 24, 40, 80])
def test_starfield_truncated_sections_rejected(cut):
    with pytest.raises((EOFError, struct.error, ValueError)):
        read_starfield_mesh(io.BytesIO(_wire()[:-cut]))
