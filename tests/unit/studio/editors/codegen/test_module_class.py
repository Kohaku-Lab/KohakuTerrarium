"""Which class of a file is the module: a wrong one is shown, saved and loaded."""

import pytest

from kohakuterrarium.studio.editors.codegen.module_class import class_of_module

BOTH = "class In(BaseInputModule): pass\nclass Out(Replying): pass\n"


@pytest.mark.parametrize(
    ("source", "kind", "named", "expected"),
    [
        (BOTH, "outputs", (), "Out"),
        (BOTH, "inputs", (), "In"),
        (BOTH, "outputs", ("In",), "In"),
        (BOTH, "inputs", ("Gone", None, "Out"), "Out"),
        ("class A: pass\nclass T(mod.BaseTool): pass\n", "tools", (), "T"),
        ("class A: pass\nclass P(BasePlugin): pass\n", "plugins", (), "P"),
        ("class A: pass\nclass B: pass\n", "triggers", (), "A"),
        ("class In(BaseInputModule): pass\n", "outputs", (), "In"),
        ("class A: pass\n@kt.tool\ndef f(): ...\n", "tools", (), "f"),
        ("class A: pass\n@tool(name='x')\ndef f(): ...\n", "tools", ("f",), "f"),
        ("def f(): ...\n", "tools", ("f",), None),
        ("x = 1\n", "tools", ("T",), None),
        ("def (", "tools", ("T",), None),
    ],
)
def test_the_named_class_then_the_kind_then_the_first(source, kind, named, expected):
    assert class_of_module(source, kind, *named) == expected
