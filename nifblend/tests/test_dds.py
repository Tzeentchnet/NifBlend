"""Independent signed BC4 endpoint palettes and DDS framing."""

import io
import struct

import numpy as np
import pytest

from nifblend.format.dds import normal_pixels, read_bc5_snorm


def _dds(first, second, *, width=4, height=4):
    header = bytearray(148)
    header[:4] = b"DDS "
    struct.pack_into("<I", header, 4, 124)
    struct.pack_into("<II", header, 12, height, width)
    header[84:88] = b"DX10"
    struct.pack_into("<5I", header, 128, 84, 3, 0, 1, 0)
    indices = sum((index % 8) << (3 * index) for index in range(16))
    channel = struct.pack("<bb", first, second) + indices.to_bytes(6, "little")
    return bytes(header) + channel * 2


@pytest.mark.parametrize(
    "endpoints,expected",
    [
        ((127, -127), [1, -1, 5 / 7, 3 / 7, 1 / 7, -1 / 7, -3 / 7, -5 / 7]),
        ((-127, 127), [-1, 1, -3 / 5, -1 / 5, 1 / 5, 3 / 5, -1, 1]),
        ((-128, -127), [-1, -1, -1, -1, -1, -1, -1, 1]),
    ],
)
def test_bc5_snorm_signed_palettes(endpoints, expected):
    actual = read_bc5_snorm(io.BytesIO(_dds(*endpoints)))
    np.testing.assert_allclose(actual.reshape(-1, 2)[:8, 0], expected, atol=1e-7)
    np.testing.assert_array_equal(actual[:, :, 0], actual[:, :, 1])


def test_bc5_snorm_padding_and_normal_axes():
    actual = read_bc5_snorm(io.BytesIO(_dds(127, -127, width=3, height=2)))
    assert actual.shape == (2, 3, 2)
    signed = np.array([[[0.6, 0.0]], [[0.0, 0.8]]], dtype=np.float32)
    np.testing.assert_allclose(
        normal_pixels(signed), [[[0.5, 0.1, 0.8, 1]], [[0.8, 0.5, 0.9, 1]]], atol=1e-7
    )


def test_bc5_snorm_truncated_and_unrelated():
    with pytest.raises(ValueError, match="Truncated"):
        read_bc5_snorm(io.BytesIO(_dds(0, 0)[:-1]))
    assert read_bc5_snorm(io.BytesIO(b"PNG")) is None
    raw = bytearray(_dds(0, 0))
    struct.pack_into("<II", raw, 12, 65536, 65536)
    with pytest.raises(ValueError, match="limit"):
        read_bc5_snorm(io.BytesIO(raw))
