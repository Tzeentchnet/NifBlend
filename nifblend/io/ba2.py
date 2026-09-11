"""Bounded BA2 v2 GNRL and 2D DX10 reads with DDS reconstruction.

Wire reference: fo76utils/nifskope b93328e6, libfo76utils/src/ba2file.cpp.
Only explicit extraction destinations are written; archive files are read-only.
"""

from __future__ import annotations

import struct
import zlib
from dataclasses import dataclass
from pathlib import Path

from .writer import atomic_binary_writer

MAX_ASSET_BYTES = 256 * 1024 * 1024
_BLOCK_BYTES = {
    71: 8,
    72: 8,
    77: 16,
    78: 16,
    80: 8,
    81: 8,
    83: 16,
    84: 16,
    95: 16,
    96: 16,
    98: 16,
    99: 16,
}


def asset_path(value: str) -> str:
    """Normalize a game-relative resource name, rejecting unsafe destinations."""
    name = value.replace("\\", "/").lower().removeprefix("data/")
    parts = name.split("/")
    if any(not part or part in (".", "..") or part.endswith((" ", ".")) for part in parts):
        raise ValueError(f"Unsafe asset path: {value!r}")
    if any(ord(char) < 32 or char in ':*?"<>|' for char in name):
        raise ValueError(f"Unsafe asset path: {value!r}")
    reserved = {"con", "prn", "aux", "nul"} | {
        f"{prefix}{index}" for prefix in ("com", "lpt") for index in range(1, 10)
    }
    if any(part.split(".")[0] in reserved for part in parts):
        raise ValueError(f"Reserved asset path: {value!r}")
    return name


def _exact(stream, size):
    payload = stream.read(size)
    if len(payload) != size:
        raise ValueError("Truncated BA2 data")
    return payload


@dataclass(frozen=True, slots=True)
class BA2Chunk:
    offset: int
    packed: int
    unpacked: int
    first_mip: int = 0
    last_mip: int = 0


@dataclass(frozen=True, slots=True)
class BA2Entry:
    name: str
    chunks: tuple[BA2Chunk, ...]
    width: int = 0
    height: int = 0
    mipmaps: int = 0
    dxgi: int = 0


class BA2Archive:
    """Index an archive without extracting its members or holding it open."""

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.entries: dict[str, BA2Entry] = {}
        with self.path.open("rb") as stream:
            size = self.path.stat().st_size
            magic, version, kind, count, names_offset = struct.unpack(
                "<4sI4sIQ", _exact(stream, 24)
            )
            if magic != b"BTDX" or version != 2 or kind not in (b"GNRL", b"DX10"):
                raise ValueError("Only BA2 version 2 GNRL/DX10 archives are supported")
            if count > 100000 or not 32 <= names_offset <= size or count * 2 > size - names_offset:
                raise ValueError("Invalid BA2 file count or name table offset")
            stream.seek(names_offset)
            names = []
            for _ in range(count):
                length = struct.unpack("<H", _exact(stream, 2))[0]
                names.append(asset_path(_exact(stream, length).decode("utf-8")))
            if stream.tell() != size or len(set(names)) != len(names):
                raise ValueError("Invalid or duplicate BA2 filename table")
            stream.seek(32)
            for name in names:
                width = height = mipmaps = dxgi = 0
                chunks = []
                if kind == b"GNRL":
                    record = _exact(stream, 36)
                    offset, packed, unpacked, marker = struct.unpack_from("<QIII", record, 16)
                    if marker != 0xBAADF00D:
                        raise ValueError("Invalid BA2 record marker")
                    chunks.append(BA2Chunk(offset, packed, unpacked))
                else:
                    record = _exact(stream, 24)
                    chunk_count, chunk_size, height, width, mipmaps, dxgi, flags = (
                        struct.unpack_from("<BHHHBBH", record, 13)
                    )
                    if chunk_size != 24 or not 1 <= chunk_count <= 32:
                        raise ValueError("Invalid BA2 texture chunks")
                    if flags & 1 or not width or not height or dxgi not in _BLOCK_BYTES:
                        raise ValueError("Unsupported BA2 texture format or cubemap")
                    if not 1 <= mipmaps <= max(width, height).bit_length():
                        raise ValueError("Invalid BA2 mip count")
                    covered = []
                    for _ in range(chunk_count):
                        offset, packed, unpacked, first, last, marker = struct.unpack(
                            "<QIIHHI", _exact(stream, 24)
                        )
                        if marker != 0xBAADF00D or not 0 <= first <= last < mipmaps:
                            raise ValueError("Invalid BA2 mip range")
                        expected = sum(
                            max(1, ((width >> level) + 3) // 4)
                            * max(1, ((height >> level) + 3) // 4)
                            * _BLOCK_BYTES[dxgi]
                            for level in range(first, last + 1)
                        )
                        if expected != unpacked:
                            raise ValueError("BA2 mip byte count mismatch")
                        covered.extend(range(first, last + 1))
                        chunks.append(BA2Chunk(offset, packed, unpacked, first, last))
                    if sorted(covered) != list(range(mipmaps)):
                        raise ValueError("Incomplete or overlapping BA2 mip ranges")
                    chunks.sort(key=lambda chunk: chunk.first_mip)
                if sum(chunk.unpacked for chunk in chunks) > MAX_ASSET_BYTES:
                    raise ValueError("BA2 asset exceeds size limit")
                self.entries[name] = BA2Entry(name, tuple(chunks), width, height, mipmaps, dxgi)
            table_end = stream.tell()
            if table_end > names_offset:
                raise ValueError("BA2 records overlap names")
            for entry in self.entries.values():
                for chunk in entry.chunks:
                    length = chunk.packed or chunk.unpacked
                    if (
                        length > MAX_ASSET_BYTES
                        or not table_end <= chunk.offset <= names_offset - length
                    ):
                        raise ValueError("BA2 payload outside data region")

    def read(self, name: str) -> bytes:
        entry = self.entries[asset_path(name)]
        output = bytearray()
        with self.path.open("rb") as stream:
            for chunk in entry.chunks:
                stream.seek(chunk.offset)
                payload = _exact(stream, chunk.packed or chunk.unpacked)
                if chunk.packed:
                    decoder = zlib.decompressobj()
                    payload = decoder.decompress(payload, chunk.unpacked + 1)
                    if not decoder.eof or decoder.unused_data or decoder.unconsumed_tail:
                        raise ValueError("Invalid or oversized BA2 compressed payload")
                if len(payload) != chunk.unpacked:
                    raise ValueError("BA2 decompressed size mismatch")
                output.extend(payload)
        if entry.dxgi:
            top_size = (
                ((entry.width + 3) // 4) * ((entry.height + 3) // 4) * _BLOCK_BYTES[entry.dxgi]
            )
            header = [124, 0xA1007, entry.height, entry.width, top_size, 0, entry.mipmaps]
            header += [0] * 11 + [32, 4, int.from_bytes(b"DX10", "little"), 0, 0, 0, 0, 0]
            header += [0x401008 if entry.mipmaps > 1 else 0x1000, 0, 0, 0, 0]
            return b"DDS " + struct.pack("<31I5I", *header, entry.dxgi, 3, 0, 1, 0) + output
        return bytes(output)

    def extract(self, name: str, root: Path) -> Path:
        relative = asset_path(name)
        root = Path(root).resolve()
        target = (root / relative).resolve()
        if not target.is_relative_to(root):
            raise ValueError("BA2 destination escapes extraction root")
        payload = self.read(relative)
        target.parent.mkdir(parents=True, exist_ok=True)
        with atomic_binary_writer(target, overwrite=False) as stream:
            stream.write(payload)
        return target
