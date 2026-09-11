"""Independent wire fixtures for named Bethesda shader records."""

from __future__ import annotations

import io
import struct

import numpy as np
import pytest

from nifblend.format.base import ReadContext
from nifblend.format.generated.structs import BSStreamHeader, ExportString, Header, SizedString
from nifblend.io import read_nif, write_nif, write_nif_header
from nifblend.io.block_table import _resolve_block_class


def _sized_string(value: str) -> SizedString:
    encoded = value.encode("utf-8")
    return SizedString(length=len(encoded), value=list(encoded))


def _shader_file(block_name, payload, strings, bs_version):
    block_types = [_sized_string(block_name), _sized_string("BSAnimNotes")]
    header = Header(
        version=0x14020007,
        endian_type=1,
        user_version=12,
        num_blocks=2,
        bs_header=BSStreamHeader(
            bs_version=bs_version,
            author=ExportString(length=0, value=[]),
            process_script=ExportString(length=0, value=[]),
            export_script=ExportString(length=0, value=[]),
            max_filepath=ExportString(length=0, value=[]),
        ),
        num_block_types=len(block_types),
        block_types=block_types,
        block_type_index=[0, 1],
        block_size=np.array([len(payload), 2], dtype=np.uint32),
        num_strings=len(strings),
        max_string_length=max((len(value.encode("utf-8")) for value in strings), default=0),
        strings=[_sized_string(value) for value in strings],
        num_groups=0,
        groups=np.empty(0, dtype=np.uint32),
    )
    context = ReadContext(version=header.version, user_version=12, bs_version=bs_version)
    output = io.BytesIO()
    write_nif_header(output, header, context)
    output.write(payload)
    output.write(struct.pack("<HII", 0, 1, 0))
    return output.getvalue()


@pytest.mark.parametrize("block_name", ["BSLightingShaderProperty", "BSEffectShaderProperty"])
@pytest.mark.parametrize("bs_version", [155, 172])
@pytest.mark.parametrize("name_index", [0, 2])
@pytest.mark.parametrize("extra_refs", [[], [1, -1]])
def test_named_shader_stops_after_base_fields(block_name, bs_version, name_index, extra_refs):
    strings = ["Materials\\First.BGSM", "", "Materials\\Second.BGEM"]
    payload = struct.pack("<II", name_index, len(extra_refs))
    payload += struct.pack(f"<{len(extra_refs)}i", *extra_refs)
    payload += struct.pack("<i", -1)
    raw = _shader_file(block_name, payload, strings, bs_version)
    source = io.BytesIO(raw + b"TAIL")

    table = read_nif(source)

    shader = table.blocks[0]
    assert shader.name.index == name_index
    assert shader.extra_data_list == extra_refs
    assert shader.controller == -1
    assert shader.uv_offset is None
    assert table.blocks[1].num_anim_notes == 0
    assert list(table.footer.roots) == [0]
    assert source.read() == b"TAIL"
    output = io.BytesIO()
    table.ctx.strings.clear()
    write_nif(output, table)
    assert output.getvalue() == raw


def _inline_effect_payload(name_index, bs_version):
    payload = struct.pack("<IIi", name_index, 0, -1)
    if bs_version >= 155:
        payload += struct.pack("<4I", 1, 1, 0xFFFFFFFF, 0x12345678)
    else:
        payload += struct.pack("<2I", 0x80000000, 0x20)
    payload += struct.pack("<4f", 0.125, -0.25, 2, 3)
    texture = b"textures\\synthetic.dds"
    payload += struct.pack("<I", len(texture)) + texture
    payload += struct.pack("<4B4f", 3, 255, 2, 0, 1, 0.5, 0.25, 0.125)
    if bs_version >= 155:
        payload += struct.pack("<f", 0.75)
    payload += struct.pack("<6f", 0.25, 0.5, 0.75, 1, 2, 100)
    payload += struct.pack("<4If", 0, 0, 0, 0, 1.25)
    if bs_version >= 155:
        payload += struct.pack("<2I3fI4f", 0, 0, 0.5, 1, 2, 0, 100, 0, 2, 3)
    return payload


@pytest.mark.parametrize(
    "bs_version, name_index, strings",
    [
        (155, 0, [""]),
        (155, 1, ["Materials\\Other.BGEM", ""]),
        (155, 0xFFFFFFFF, []),
        (130, 0, ["Materials\\Inline.BGEM"]),
    ],
)
def test_inline_effect_shader_retains_body(bs_version, name_index, strings):
    payload = _inline_effect_payload(name_index, bs_version)
    raw = _shader_file("BSEffectShaderProperty", payload, strings, bs_version)
    source = io.BytesIO(raw + b"TAIL")

    table = read_nif(source)

    shader = table.blocks[0]
    assert (shader.uv_offset.u, shader.uv_offset.v) == (0.125, -0.25)
    assert (shader.uv_scale.u, shader.uv_scale.v) == (2, 3)
    assert bytes(shader.source_texture.value) == b"textures\\synthetic.dds"
    assert shader.base_color_scale == 2
    assert shader.environment_map_scale == 1.25
    if bs_version >= 155:
        assert shader.sf1 == [0xFFFFFFFF]
        assert shader.sf2 == [0x12345678]
        assert shader.refraction_power == 0.75
        assert shader.luminance.final_exposure_max == 3
    else:
        assert shader.shader_flags_1 == 0x80000000
        assert shader.shader_flags_2 == 0x20
    assert table.blocks[1].num_anim_notes == 0
    assert source.read() == b"TAIL"
    output = io.BytesIO()
    table.ctx.strings.clear()
    write_nif(output, table)
    assert output.getvalue() == raw


@pytest.mark.parametrize("block_name", ["BSLightingShaderProperty", "BSEffectShaderProperty"])
def test_named_shader_rejects_invalid_string_index(block_name):
    raw = _shader_file(block_name, struct.pack("<IIi", 3, 0, -1), [""], 155)
    with pytest.raises(ValueError, match="string table index 3 out of range"):
        read_nif(io.BytesIO(raw))


@pytest.mark.parametrize("block_name", ["BSLightingShaderProperty", "BSEffectShaderProperty"])
def test_named_shader_rejects_every_truncated_base_prefix(block_name):
    payload = struct.pack("<II2ii", 0, 2, 1, -1, -1)
    context = ReadContext(
        version=0x14020007, user_version=12, bs_version=155, strings=[b"Material"]
    )
    for length in range(len(payload)):
        with pytest.raises(struct.error):
            _resolve_block_class(block_name).read(io.BytesIO(payload[:length]), context)
