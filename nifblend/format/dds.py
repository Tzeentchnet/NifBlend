"""BC5 SNORM compatibility for Blender's unsupported signed DDS images.

Interpolation follows Microsoft's Direct3D 10 Block Compression specification.
Returns signed XY in top-to-bottom file order, without normal-axis conversion.
"""

from __future__ import annotations

import struct

import numpy as np


def read_bc5_snorm(stream) -> np.ndarray | None:
    """Decode the base mip of a 2D DX10 BC5 SNORM DDS, or return None for other formats."""
    header = stream.read(148)
    if len(header) < 132 or header[:4] != b"DDS " or header[84:88] != b"DX10":
        return None
    if struct.unpack_from("<I", header, 128)[0] != 84:
        return None
    if len(header) != 148 or struct.unpack_from("<I", header, 4)[0] != 124:
        raise ValueError("Truncated or invalid signed DDS header")
    height, width = struct.unpack_from("<II", header, 12)
    dimension, flags, count = struct.unpack_from("<III", header, 132)
    if dimension != 3 or flags & 4 or count != 1 or not width or not height:
        raise ValueError("Only 2D single-image BC5 SNORM DDS is supported")
    if width * height > 16 * 1024 * 1024:
        raise ValueError("BC5 normal image exceeds decoded pixel limit")
    columns, rows = (width + 3) // 4, (height + 3) // 4
    payload = stream.read(columns * rows * 16)
    if len(payload) != columns * rows * 16:
        raise ValueError("Truncated BC5 SNORM base mip")
    blocks = np.frombuffer(payload, dtype=np.uint8).reshape(-1, 2, 8)
    endpoints = np.maximum(blocks[:, :, :2].view(np.int8).astype(np.float32), -127) / 127.0
    palette = np.empty((len(blocks), 2, 8), dtype=np.float32)
    palette[:, :, :2] = endpoints
    first, second = endpoints[:, :, 0], endpoints[:, :, 1]
    six = first > second
    for index in range(2, 8):
        interpolated_six = ((8 - index) * first + (index - 1) * second) / 7.0
        interpolated_four = ((6 - index) * first + (index - 1) * second) / 5.0
        if index >= 6:
            interpolated_four = -1.0 if index == 6 else 1.0
        palette[:, :, index] = np.where(six, interpolated_six, interpolated_four)
    bits = np.zeros((len(blocks), 2), dtype=np.uint64)
    for index in range(6):
        bits |= blocks[:, :, index + 2].astype(np.uint64) << (8 * index)
    indices = ((bits[:, :, None] >> (3 * np.arange(16, dtype=np.uint64))) & 7).astype(np.intp)
    values = np.take_along_axis(palette, indices, axis=2)
    return (
        values.reshape(rows, columns, 2, 4, 4)
        .transpose(0, 3, 1, 4, 2)
        .reshape(rows * 4, columns * 4, 2)[:height, :width]
        .copy()
    )


def normal_pixels(signed_xy: np.ndarray) -> np.ndarray:
    """Build bottom-up RGBA normal pixels for Blender's V-flipped mesh UVs."""
    pixels = np.ones((*signed_xy.shape[:2], 4), dtype=np.float32)
    pixels[:, :, 0] = signed_xy[:, :, 0] * 0.5 + 0.5
    pixels[:, :, 1] = signed_xy[:, :, 1] * -0.5 + 0.5
    pixels[:, :, 2] = (
        np.sqrt(np.maximum(1.0 - np.sum(signed_xy * signed_xy, axis=2), 0.0)) * 0.5 + 0.5
    )
    return np.ascontiguousarray(pixels[::-1])
