"""Starfield v1/v2 mesh records, decoded into metric geometry arrays.

The source-backed layout and validation limits are documented in
``docs/format/UPSTREAM_STARFIELD.md``. LOD index buffers, meshlets and
culling records are retained; the bridge currently imports the main buffer.
The writer is a codec helper, not a game-validated Starfield exporter.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from io import BytesIO
from typing import IO, Final

import numpy as np
import numpy.typing as npt

from .primitives import (
    read_array_f16,
    read_array_f32,
    read_array_u8,
    read_array_u16,
    read_array_u32,
    read_f32,
    read_u32,
    write_array_f16,
    write_array_f32,
    write_array_u8,
    write_array_u16,
    write_array_u32,
    write_f32,
    write_u32,
)

__all__ = [
    "STARFIELD_MESH_MAGIC",
    "StarfieldMeshData",
    "StarfieldMeshLOD",
    "is_starfield_mesh",
    "read_starfield_mesh",
    "write_starfield_mesh",
]


#: Currently observed magic / format version for v1 ``.mesh`` files.
STARFIELD_MESH_MAGIC: Final[int] = 1

#: Positive signed-normalized position divisor; negative values use 32768.
_SNORM_DIV: Final[float] = 32767.0

#: Unorm scale divisor for u16-packed bone weights.
_UNORM16_DIV: Final[float] = 65535.0


@dataclass(slots=True)
class StarfieldMeshLOD:
    """One independent LOD index buffer; distance is legacy metadata, not serialized."""

    start_index: int
    num_indices: int
    distance: float = 0.0
    triangles: npt.NDArray[np.uint32] | None = None


@dataclass(slots=True)
class StarfieldMeshData:
    """Decoded Starfield ``.mesh`` v1/v2 contents in metric coordinates.

    Mirrors the shape of :class:`~nifblend.bridge.mesh_in.MeshData`
    (positions / triangles / normals / uvs / colours / skin) so the
    bridge layer can adapt with a thin shim. The ``magic`` and
    ``num_weights_per_vertex`` fields are preserved verbatim so a
    decoded records can be encoded again. Quantization and unused packed
    normal bits mean general byte-exact round-trips are not guaranteed.
    """

    magic: int = STARFIELD_MESH_MAGIC
    scale: float = 1.0
    num_weights_per_vertex: int = 0
    positions: npt.NDArray[np.float32] = field(
        default_factory=lambda: np.empty((0, 3), dtype=np.float32)
    )
    triangles: npt.NDArray[np.uint32] = field(
        default_factory=lambda: np.empty((0, 3), dtype=np.uint32)
    )
    uv: npt.NDArray[np.float32] | None = None
    uv2: npt.NDArray[np.float32] | None = None
    colors: npt.NDArray[np.float32] | None = None  # (N, 4) RGBA in [0, 1]
    normals: npt.NDArray[np.float32] | None = None  # (N, 3) unit
    tangents: npt.NDArray[np.float32] | None = None  # (N, 3) unit
    bone_indices: npt.NDArray[np.uint16] | None = None  # (N, K)
    bone_weights: npt.NDArray[np.float32] | None = None  # (N, K)
    lods: list[StarfieldMeshLOD] = field(default_factory=list)
    tangent_signs: npt.NDArray[np.float32] | None = None
    meshlets: npt.NDArray[np.uint32] = field(default_factory=lambda: np.empty((0, 4), dtype=np.uint32))
    cull_data: npt.NDArray[np.float32] = field(default_factory=lambda: np.empty((0, 6), dtype=np.float32))


# ---- detection ------------------------------------------------------------


def is_starfield_mesh(stream: IO[bytes]) -> bool:
    """Peek the leading u32 and reset the stream cursor.

    Returns ``True`` when the magic matches a known Starfield ``.mesh``
    version. The stream must be seekable; non-seekable callers should
    buffer the first 4 bytes themselves.
    """
    pos = stream.tell()
    try:
        head = stream.read(4)
    finally:
        stream.seek(pos)
    if len(head) != 4:
        return False
    magic = int.from_bytes(head, "little", signed=False)
    return magic in (1, 2)


# ---- normal / tangent packing --------------------------------------------
#
# Starfield packs unit vectors into a 10/10/10/2 unsigned int. Each axis
# is unorm-encoded in 10 bits (range [0, 1023]); decode by mapping
# ``v / 1023 * 2 - 1``. The 2-bit field is a "sign of
# the cross product" for tangent-handedness; on the normal stream it is
# ignored.


def _unpack_10_10_10(packed: npt.NDArray[np.uint32]) -> npt.NDArray[np.float32]:
    """Decode an ``(N,)`` u32 stream of 10/10/10/2 packed unit vectors."""
    if packed.size == 0:
        return np.empty((0, 3), dtype=np.float32)
    x = (packed & 0x3FF).astype(np.float64)
    y = ((packed >> 10) & 0x3FF).astype(np.float64)
    z = ((packed >> 20) & 0x3FF).astype(np.float64)
    out = np.empty((packed.size, 3), dtype=np.float32)
    out[:, 0] = x / 511.5 - 1.0
    out[:, 1] = y / 511.5 - 1.0
    out[:, 2] = z / 511.5 - 1.0
    return out


def _pack_10_10_10(vectors: npt.NDArray[np.float32]) -> npt.NDArray[np.uint32]:
    """Encode an ``(N, 3)`` unit-vector stream into 10/10/10/2 packed u32."""
    if vectors.size == 0:
        return np.empty((0,), dtype=np.uint32)
    if vectors.ndim != 2 or vectors.shape[1] != 3:
        raise ValueError(f"expected (N, 3) vectors, got shape {vectors.shape}")
    clipped = np.clip(vectors, -1.0, 1.0)
    quantised = np.rint((clipped + 1.0) * 0.5 * 1023.0).astype(np.uint32)
    return (
        (quantised[:, 0] & 0x3FF)
        | ((quantised[:, 1] & 0x3FF) << 10)
        | ((quantised[:, 2] & 0x3FF) << 20)
    )


# ---- reader --------------------------------------------------------------


def read_starfield_mesh(stream: IO[bytes]) -> StarfieldMeshData:
    """Decode Starfield v1/v2 records, including counted LOD and trailer arrays.

    Raises ``ValueError`` when the magic is unrecognised; ``EOFError``
    propagates from the underlying scalar / bulk-array primitives when
    a section is truncated.
    """
    magic = read_u32(stream)
    if magic not in (1, 2):
        raise ValueError(f"unrecognised Starfield .mesh magic: {magic!r}")

    num_indices = read_u32(stream)
    if num_indices % 3 != 0:
        raise ValueError(
            f"index buffer length {num_indices} is not a multiple of 3"
        )
    indices_flat = read_array_u16(stream, num_indices)
    triangles = indices_flat.astype(np.uint32, copy=False).reshape(-1, 3)

    scale = read_f32(stream)
    if not np.isfinite(scale) or scale <= 0:
        raise ValueError("Starfield position scale must be positive and finite")
    num_weights_per_vertex = read_u32(stream)

    num_positions = read_u32(stream)
    positions = _read_positions(stream, num_positions, scale)

    num_uvs = read_u32(stream)
    uv = _read_half_uvs(stream, num_uvs) if num_uvs else None

    num_uvs2 = read_u32(stream)
    uv2 = _read_half_uvs(stream, num_uvs2) if num_uvs2 else None

    num_colors = read_u32(stream)
    colors: npt.NDArray[np.float32] | None
    if num_colors:
        raw = read_array_u8(stream, num_colors * 4).reshape(-1, 4)
        colors = raw.astype(np.float32) / 255.0
    else:
        colors = None

    num_normals = read_u32(stream)
    normals = _unpack_10_10_10(read_array_u32(stream, num_normals)) if num_normals else None

    num_tangents = read_u32(stream)
    packed_tangents = read_array_u32(stream, num_tangents)
    tangents = _unpack_10_10_10(packed_tangents) if num_tangents else None
    tangent_signs = ((packed_tangents >> 30).astype(np.float32) / 3 * 2 - 1) if num_tangents else None

    num_weights = read_u32(stream)
    bone_indices: npt.NDArray[np.uint16] | None = None
    bone_weights: npt.NDArray[np.float32] | None = None
    if num_weights:
        if not num_weights_per_vertex or num_weights != num_positions * num_weights_per_vertex:
            raise ValueError("Starfield weight count does not match vertex count and influence width")
        pairs = read_array_u16(stream, num_weights * 2).reshape(num_positions, num_weights_per_vertex, 2)
        bone_indices = pairs[:, :, 0].copy()
        bone_weights = pairs[:, :, 1].astype(np.float32) / _UNORM16_DIV

    num_lods = read_u32(stream)
    lods: list[StarfieldMeshLOD] = []
    for _ in range(num_lods):
        count = read_u32(stream)
        if count % 3:
            raise ValueError("Starfield LOD index count must be a multiple of 3")
        lod_triangles = read_array_u16(stream, count).astype(np.uint32).reshape(-1, 3)
        lods.append(StarfieldMeshLOD(start_index=0, num_indices=count, triangles=lod_triangles))

    meshlets = read_array_u32(stream, read_u32(stream) * 4).reshape(-1, 4)
    cull_data = read_array_f32(stream, read_u32(stream) * 6).reshape(-1, 6)
    for count in (num_uvs, num_uvs2, num_colors, num_normals, num_tangents):
        if count not in (0, num_positions):
            raise ValueError("Starfield attribute count does not match positions")
    for index_buffer in [triangles, *(lod.triangles for lod in lods)]:
        if index_buffer.size and int(index_buffer.max()) >= num_positions:
            raise ValueError("Starfield triangle index exceeds vertex count")
    return StarfieldMeshData(
        magic=magic,
        scale=scale,
        num_weights_per_vertex=num_weights_per_vertex,
        positions=positions,
        triangles=triangles,
        uv=uv,
        uv2=uv2,
        colors=colors,
        normals=normals,
        tangents=tangents,
        bone_indices=bone_indices,
        bone_weights=bone_weights,
        lods=lods,
        tangent_signs=tangent_signs,
        meshlets=meshlets,
        cull_data=cull_data,
    )


def _read_positions(
    stream: IO[bytes], count: int, scale: float
) -> npt.NDArray[np.float32]:
    if count == 0:
        return np.empty((0, 3), dtype=np.float32)
    raw = read_array_u16(stream, count * 3).view(np.int16).reshape(-1, 3)
    divisor = np.where(raw < 0, 32768.0, _SNORM_DIV)
    return (raw.astype(np.float64) / divisor * float(scale)).astype(np.float32)


def _read_half_uvs(stream: IO[bytes], count: int) -> npt.NDArray[np.float32]:
    flat = read_array_f16(stream, count * 2)
    return flat.reshape(-1, 2).astype(np.float32)


# ---- writer --------------------------------------------------------------


def write_starfield_mesh(stream: IO[bytes], data: StarfieldMeshData) -> None:
    """Encode a :class:`StarfieldMeshData` back to ``stream``.

    Positions, weights, colors and vectors are quantized to their wire
    representations. LOD triangles and counted trailers are emitted, but
    game-side export acceptance and arbitrary byte identity are unverified.
    """
    if data.magic not in (1, 2):
        raise ValueError(f"unrecognised Starfield .mesh magic: {data.magic!r}")
    if not np.isfinite(data.scale) or data.scale <= 0:
        raise ValueError("Starfield position scale must be positive and finite")
    write_u32(stream, int(data.magic))

    triangles = data.triangles.reshape(-1).astype(np.uint16, copy=False)
    write_u32(stream, int(triangles.size))
    write_array_u16(stream, triangles)

    write_f32(stream, float(data.scale))
    write_u32(stream, int(data.num_weights_per_vertex))

    write_u32(stream, int(data.positions.shape[0]))
    _write_positions(stream, data.positions, data.scale)

    _write_half_uv_section(stream, data.uv)
    _write_half_uv_section(stream, data.uv2)

    if data.colors is None:
        write_u32(stream, 0)
    else:
        write_u32(stream, int(data.colors.shape[0]))
        raw = np.clip(np.rint(data.colors * 255.0), 0, 255).astype(np.uint8)
        write_array_u8(stream, raw.reshape(-1))

    _write_packed_unit_section(stream, data.normals)
    if data.tangents is None:
        write_u32(stream, 0)
    else:
        packed = _pack_10_10_10(data.tangents)
        signs = data.tangent_signs if data.tangent_signs is not None else np.ones(len(packed))
        packed |= np.rint((np.clip(signs, -1, 1) + 1) * 1.5).astype(np.uint32) << 30
        write_u32(stream, len(packed))
        write_array_u32(stream, packed)

    if data.bone_indices is None or data.bone_weights is None or data.num_weights_per_vertex == 0:
        write_u32(stream, 0)
    else:
        if data.bone_indices.shape != data.bone_weights.shape or data.bone_indices.shape != (
            len(data.positions), data.num_weights_per_vertex
        ):
            raise ValueError("Starfield bone arrays must match positions and influence width")
        write_u32(stream, int(data.bone_indices.size))
        raw_w = np.clip(np.rint(data.bone_weights * _UNORM16_DIV), 0, _UNORM16_DIV).astype(
            np.uint16
        )
        pairs = np.stack((data.bone_indices, raw_w), axis=-1).astype(np.uint16)
        write_array_u16(stream, pairs.reshape(-1))

    write_u32(stream, len(data.lods))
    for lod in data.lods:
        indices = lod.triangles
        if indices is None:
            indices = data.triangles.reshape(-1)[lod.start_index:lod.start_index + lod.num_indices]
        write_u32(stream, int(indices.size))
        write_array_u16(stream, indices.astype(np.uint16).reshape(-1))
    write_u32(stream, len(data.meshlets))
    write_array_u32(stream, data.meshlets.reshape(-1))
    write_u32(stream, len(data.cull_data))
    write_array_f32(stream, data.cull_data.reshape(-1))


def _write_positions(
    stream: IO[bytes], positions: npt.NDArray[np.float32], scale: float
) -> None:
    if positions.size == 0:
        return
    if positions.ndim != 2 or positions.shape[1] != 3:
        raise ValueError(f"expected (N, 3) positions, got shape {positions.shape}")
    divisor = np.where(positions < 0, 32768.0, _SNORM_DIV)
    raw = np.clip(np.rint(positions / float(scale) * divisor), -32768, 32767).astype(np.int16)
    write_array_u16(stream, raw.view(np.uint16).reshape(-1))


def _write_half_uv_section(
    stream: IO[bytes], uv: npt.NDArray[np.float32] | None
) -> None:
    if uv is None or uv.size == 0:
        write_u32(stream, 0)
        return
    if uv.ndim != 2 or uv.shape[1] != 2:
        raise ValueError(f"expected (N, 2) UVs, got shape {uv.shape}")
    write_u32(stream, int(uv.shape[0]))
    write_array_f16(stream, uv.astype(np.float16, copy=False).reshape(-1))


def _write_packed_unit_section(
    stream: IO[bytes], vectors: npt.NDArray[np.float32] | None
) -> None:
    if vectors is None or vectors.size == 0:
        write_u32(stream, 0)
        return
    write_u32(stream, int(vectors.shape[0]))
    write_array_u32(stream, _pack_10_10_10(vectors))


# Convenience: encode to bytes (used by tests for round-trip parity).
def _encode_bytes(data: StarfieldMeshData) -> bytes:
    buf = BytesIO()
    write_starfield_mesh(buf, data)
    return buf.getvalue()
