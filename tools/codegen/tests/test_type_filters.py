"""Block-type filters must follow schema ancestry before fields are emitted."""

from __future__ import annotations

import io
import struct
from pathlib import Path

import pytest

from nifblend.format.base import ReadContext
from nifblend.format.generated.blocks import NiTriShapeData
from tools.codegen.emit import _flatten_fields
from tools.codegen.parser import parse_schema


@pytest.fixture(scope="module")
def schema():
    return parse_schema(Path(__file__).resolve().parents[3] / "nifblend" / "schema" / "nif.xml")


@pytest.mark.parametrize(
    "name", ["NiGeometryData", "NiTriShapeData", "NiPSysData", "NiMeshPSysData"]
)
def test_type_filter_selects_one_vertex_count(schema, name):
    fields = _flatten_fields(name, schema)
    assert sum(field.name == "Num Vertices" for field in fields) == 1
    particle_fields = [field for field in fields if field.name == "BS Max Vertices"]
    assert bool(particle_fields) is (name in {"NiPSysData", "NiMeshPSysData"})


@pytest.mark.parametrize("name", ["NiObjectNET", "NiNode", "NiTriShape", "BSEffectShaderProperty"])
def test_type_filter_excludes_lighting_shader_field(schema, name):
    fields = _flatten_fields(name, schema)
    assert all(field.only_t != "BSLightingShaderProperty" for field in fields)


def test_type_filter_retains_lighting_shader_field(schema):
    fields = _flatten_fields("BSLightingShaderProperty", schema)
    assert any(
        field.name == "Shader Type" and field.only_t == "BSLightingShaderProperty"
        for field in fields
    )


def test_morrowind_triangle_data_single_vertex_count():
    context = ReadContext(version=0x04000002)
    payload = (
        struct.pack("<HI3fI", 1, 1, 1.5, 2.5, 3.5, 0)
        + struct.pack("<4fIHI", 0, 0, 0, 0, 0, 0, 0)
        + struct.pack("<HIH", 0, 0, 0)
    )
    source = io.BytesIO(payload + b"TAIL")

    data = NiTriShapeData.read(source, context)

    assert data.num_vertices == 1
    assert [(vertex.x, vertex.y, vertex.z) for vertex in data.vertices] == [(1.5, 2.5, 3.5)]
    assert source.read() == b"TAIL"
    target = io.BytesIO()
    data.write(target, context)
    assert target.getvalue() == payload
