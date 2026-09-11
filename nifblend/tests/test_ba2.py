"""Synthetic archive contracts, with no redistributed assets."""

import struct
import zlib

import pytest

from nifblend.io.ba2 import BA2Archive, asset_path


def _archive(tmp_path, name="meshes/test.nif", payload=b"test", compressed=True, texture=False):
    data = zlib.compress(payload) if compressed else payload
    offset = 80 if texture else 68
    packed = len(data) if compressed else 0
    header = struct.pack(
        "<4sI4sIQ8x", b"BTDX", 2, b"DX10" if texture else b"GNRL", 1, offset + len(data)
    )
    if texture:
        record = struct.pack("<13xBHHHBBH", 1, 24, 4, 4, 1, 80, 0)
        record += struct.pack("<QIIHHI", offset, packed, len(payload), 0, 0, 0xBAADF00D)
    else:
        record = struct.pack("<16xQIII", offset, packed, len(payload), 0xBAADF00D)
    path = tmp_path / "synthetic.ba2"
    path.write_bytes(header + record + data + struct.pack("<H", len(name)) + name.encode())
    return path


@pytest.mark.parametrize("compressed", [False, True])
def test_ba2_general_read_and_no_overwrite(tmp_path, compressed):
    archive = BA2Archive(_archive(tmp_path, compressed=compressed))
    assert archive.read("Data/MESHES/test.nif") == b"test"
    path = archive.extract("meshes/test.nif", tmp_path / "out")
    assert path.read_bytes() == b"test"
    with pytest.raises(FileExistsError):
        archive.extract("meshes/test.nif", tmp_path / "out")


def test_ba2_texture_dds_header_and_payload(tmp_path):
    payload = b"\xff\x00" + b"\x00" * 6
    archive = BA2Archive(
        _archive(tmp_path, name="textures/test.dds", payload=payload, texture=True)
    )
    dds = archive.read("textures/test.dds")
    assert len(dds) == 148 + 8
    assert dds[:4] == b"DDS "
    assert struct.unpack_from("<5I", dds, 128) == (80, 3, 0, 1, 0)
    assert dds[148:] == payload


@pytest.mark.parametrize(
    "name",
    [
        "../bad",
        "/absolute",
        "C:/bad",
        "textures/../bad",
        "textures/x:ads",
        "textures/NUL.dds",
        "textures/x./foo",
        "textures//x",
        "",
    ],
)
def test_ba2_unsafe_paths(name):
    with pytest.raises(ValueError):
        asset_path(name)


@pytest.mark.parametrize("case", ["version", "offset", "size", "truncated", "compressed", "mips"])
def test_ba2_malformed_inputs(tmp_path, case):
    path = _archive(tmp_path, texture=case == "mips", payload=b"\x00" * 8)
    raw = bytearray(path.read_bytes())
    if case == "version":
        struct.pack_into("<I", raw, 4, 3)
    elif case == "offset":
        struct.pack_into("<Q", raw, 48, 0)
    elif case == "size":
        struct.pack_into("<I", raw, 60, 1)
    elif case == "truncated":
        raw = raw[:-1]
    elif case == "mips":
        raw[52] = 2
    else:
        raw[68] = 0
    path.write_bytes(raw)
    with pytest.raises((ValueError, zlib.error)):
        BA2Archive(path).read("meshes/test.nif")
