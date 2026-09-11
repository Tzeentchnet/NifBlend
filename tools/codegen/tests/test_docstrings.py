"""Schema descriptions must remain literal text in generated Python."""

from __future__ import annotations

import ast

import pytest

from tools.codegen.emit import _format_docstring


@pytest.mark.parametrize(
    "text, expected",
    [
        ("Plain description.", "Plain description."),
        ('Value of "Modifier Name"', 'Value of "Modifier Name"'),
        ('"Quoted" start', '"Quoted" start'),
        ('Embedded """ delimiter', 'Embedded """ delimiter'),
        ('Ends with """', 'Ends with """'),
        ("Ends with \\", "Ends with \\"),
        (r"Literal \n and \t", r"Literal \n and \t"),
        (r"Path C:\Users\example", r"Path C:\Users\example"),
        ('Backslash before \\"', 'Backslash before \\"'),
        ("First line  \r\n    Second line\t\r\n", "First line\n    Second line"),
    ],
)
def test_generated_docstring_preserves_text(text, expected):
    source = f'"""{_format_docstring(text)}"""\n'
    module = ast.parse(source)
    assert ast.get_docstring(module, clean=False) == expected
