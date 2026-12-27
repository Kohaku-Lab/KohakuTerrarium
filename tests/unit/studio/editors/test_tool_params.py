"""A tool's argument schema and flags survive the form: read, edited, written back."""

from kohakuterrarium.core.loader import ModuleLoader
from kohakuterrarium.studio.editors.codegen import tool as codegen_tool
from kohakuterrarium.studio.editors.codegen.module_class import class_of_module
from kohakuterrarium.studio.editors.modules_crud import render_module


def _live(tmp_path, source):
    """The tool the source defines, loaded as a creature would load it."""
    path = tmp_path / "t.py"
    path.write_text(source, encoding="utf-8")
    return ModuleLoader().load_instance(str(path), class_of_module(source, "tools"))


def _row(name, kind, description="", required=False, default=None) -> dict:
    said = {"name": name, "type_hint": kind, "description": description}
    return {**said, "required": required, "default": default}


ROWS = [
    _row("query", "string", "What to find", required=True),
    _row("limit", "integer", default=5),
]
SCHEMA = {
    "type": "object",
    "properties": {
        "query": {"type": "string", "description": "What to find"},
        "limit": {"type": "integer", "default": 5},
        "odd": {"type": "string"},
    },
    "required": ["query"],
}
# A type that JSON schema does not know, and a row without a name.
TYPED = [*ROWS, _row("odd", "weird"), {"name": "", "type_hint": "string"}]


def test_what_the_form_says_is_what_the_loaded_tool_asks_for(tmp_path):
    source = render_module("tools", "echo", "blank")
    form = codegen_tool.parse_back(source)["form"]
    assert form["params_editable"] is True
    assert form["params"] == [
        _row("text", "string", "Text to echo back.", required=True)
    ]
    flags = {"execution_mode": "background", "needs_context": True}
    updated = codegen_tool.update_existing(
        source, {**form, "params": TYPED, **flags}, None
    )
    tool = _live(tmp_path, updated)
    assert tool.get_parameters_schema() == SCHEMA
    assert (tool.execution_mode.value, tool.needs_context) == ("background", True)
    shown = codegen_tool.parse_back(updated)["form"]["params"]
    assert shown == [*ROWS, _row("odd", "string")]


def test_a_tool_without_a_schema_gets_one(tmp_path):
    source = codegen_tool.update_existing(
        render_module("tools", "plain", None), {"params": []}, None
    )
    assert "get_parameters_schema" not in source
    assert codegen_tool.parse_back(source)["form"]["params"] == []
    added = codegen_tool.update_existing(source, {"params": TYPED}, None)
    assert _live(tmp_path, added).get_parameters_schema() == SCHEMA


def test_a_computed_schema_is_left_alone():
    source = render_module("tools", "calc", None).replace(
        'return {\n            "type": "object",',
        'base = {"type": "object"}\n        return {\n            **base,',
    )
    assert "**base" in source
    back = codegen_tool.parse_back(source)
    assert back["form"]["params_editable"] is False
    assert back["warnings"][0]["code"] == "params_computed"
    assert "**base" in codegen_tool.update_existing(source, {"params": []}, None)
