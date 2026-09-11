"""Targeted wire-type corrections must leave the frozen schema unchanged."""

from __future__ import annotations

import ast
from dataclasses import replace
from pathlib import Path

import pytest

from tools.codegen.emit import _flatten_fields, emit_all
from tools.codegen.parser import parse_schema


@pytest.fixture(scope="module")
def schema():
    return parse_schema(Path(__file__).resolve().parents[3] / "nifblend" / "schema" / "nif.xml")


@pytest.mark.parametrize("name", ["NiBoolInterpolator", "NiBoolTimelineInterpolator"])
def test_bool_pose_wire_type_correction_preserves_schema(schema, name):
    original = next(
        field for field in schema.niobjects["NiBoolInterpolator"].fields if field.name == "Value"
    )
    assert original.type == "bool"
    assert original.default == "2"

    corrected = next(field for field in _flatten_fields(name, schema) if field.name == "Value")

    assert corrected == replace(original, type="byte")
    assert corrected is not original
    assert original.type == "bool"
    ordinary_bool = next(
        field
        for field in _flatten_fields("NiInterpController", schema)
        if field.name == "Manager Controlled"
    )
    assert ordinary_bool.type == "bool"


def test_matrix33_wire_order_preserves_schema_and_constructor(schema):
    original_fields = list(schema.structs["Matrix33"].fields)
    original_docstring = schema.structs["Matrix33"].docstring
    emitted = emit_all(schema, {"Matrix33", "Matrix34"})
    tree = ast.parse(emitted.files["structs.py"])
    for name in ("Matrix33", "Matrix34"):
        record = next(
            node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == name
        )
        declarations = [node.target.id for node in record.body if isinstance(node, ast.AnnAssign)]
        field_names = [field.name for field in schema.structs[name].fields]
        assert declarations == field_names
        read = next(
            node
            for node in record.body
            if isinstance(node, ast.FunctionDef) and node.name == "read"
        )
        reads = [
            node.targets[0].attr
            for node in read.body
            if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Attribute)
        ]
        assert reads == (sorted(field_names) if name == "Matrix33" else field_names)
    assert schema.structs["Matrix33"].fields == original_fields
    assert schema.structs["Matrix33"].docstring == original_docstring
