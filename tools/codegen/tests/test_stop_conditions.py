"""Schema stop conditions belong after base fields and before derived data."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from tools.codegen.emit import emit_all
from tools.codegen.parser import Field, NifObject, parse_schema


@pytest.mark.parametrize("base_name", ["BSLightingShaderProperty", "BSEffectShaderProperty"])
def test_stop_condition_is_inherited_at_owning_class_boundary(base_name):
    schema = parse_schema(Path(__file__).resolve().parents[3] / "nifblend" / "schema" / "nif.xml")
    assert schema.niobjects[base_name].stopcond == "#BSVER# #GTE# 155 #AND# Name"
    schema.niobjects["DerivedShader"] = NifObject(
        name="DerivedShader", inherit=base_name, fields=[Field(name="Trailer", type="uint")]
    )
    generated = emit_all(schema, ["DerivedShader"])
    tree = ast.parse(generated.files["blocks.py"])
    derived = next(
        node
        for node in tree.body
        if isinstance(node, ast.ClassDef) and node.name == "DerivedShader"
    )
    for method_name in ("read", "write"):
        method = next(
            node
            for node in derived.body
            if isinstance(node, ast.FunctionDef) and node.name == method_name
        )
        stops = [
            index
            for index, node in enumerate(method.body)
            if isinstance(node, ast.If) and isinstance(node.body[0], ast.Return)
        ]
        assert len(stops) == 1
        stop_index = stops[0]
        assert any("self.controller" in ast.unparse(node) for node in method.body[:stop_index])
        assert "self.environment_map_scale" in ast.unparse(method.body[stop_index - 1])
        assert "ctx.bs_version <= 34" in ast.unparse(method.body[stop_index - 1])
        condition = ast.unparse(method.body[stop_index].test)
        assert "ctx.bs_version >= 155" in condition
        assert "ctx.string_has_value(self.name)" in condition
        assert any("self.trailer" in ast.unparse(node) for node in method.body[stop_index + 1 :])
