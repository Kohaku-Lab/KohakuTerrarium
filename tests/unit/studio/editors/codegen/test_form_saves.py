"""A save from the form writes every field, and nothing but what was changed.

Each case edits one field of a module that also holds code of its author's own.
"""

import pytest

from kohakuterrarium.studio.editors.codegen.contract import (
    NotPythonError,
    RoundTripError,
)
from kohakuterrarium.studio.editors.codegen.init import get_codegen
from kohakuterrarium.studio.editors.modules_crud import render_module

KINDS = ("tools", "plugins", "triggers", "inputs", "outputs", "subagents")
OWN_METHOD = """
    def mine(self):
        description = "mine"  # a local of the same name as a field
        return description
"""
OWN_CODE = """
LIMIT = 3  # mine


def helper():
    return LIMIT
"""
PARAMS = [
    {
        "name": "city",
        "type_hint": "string",
        "description": "where",
        "required": True,
        "default": None,
    }
]
PROMPT = 'Say "hi"\nat C:\\new, not """this"""'
EDITS = [
    ("tools", "class_name", "Renamed"),
    ("tools", "tool_name", "other"),
    ("tools", "description", "New words."),
    ("tools", "execution_mode", "background"),
    ("tools", "needs_context", True),
    ("tools", "require_manual_read", True),
    ("tools", "params", PARAMS),
    ("plugins", "class_name", "Renamed"),
    ("plugins", "name", "other"),
    ("plugins", "description", "New words."),
    ("plugins", "priority", 7),
    ("plugins", "enabled_hooks", [{"name": "on_load", "body": "self.n = 1"}]),
    ("plugins", "enabled_hooks", []),
    ("triggers", "class_name", "Renamed"),
    ("triggers", "universal", True),
    ("triggers", "setup_tool_name", "set_it"),
    ("triggers", "setup_description", "Sets it."),
    ("inputs", "class_name", "Renamed"),
    ("inputs", "description", "New words."),
    ("outputs", "class_name", "Renamed"),
    ("outputs", "description", "New words."),
    ("subagents", "name", "other"),
    ("subagents", "description", "New words."),
    ("subagents", "tools", ["read", "grep"]),
    ("subagents", "system_prompt", PROMPT),
    ("subagents", "can_modify", True),
    ("subagents", "stateless", False),
    ("subagents", "model", "some/model"),
]


def _source(kind: str) -> str:
    own = OWN_CODE if kind == "subagents" else OWN_METHOD + OWN_CODE
    return render_module(kind, "probe", None).rstrip("\n") + "\n" + own


@pytest.mark.parametrize("kind", KINDS)
def test_a_save_without_a_change_leaves_the_file_as_it_is(kind):
    source, cg = _source(kind), get_codegen(kind)
    read = cg.parse_back(source)
    assert cg.update_existing(source, read["form"], read["execute_body"]) == source


@pytest.mark.parametrize("kind,field,value", EDITS)
def test_a_changed_field_is_written_and_the_rest_stays(kind, field, value):
    source, cg = _source(kind), get_codegen(kind)
    read = cg.parse_back(source)
    form = {**read["form"], field: value}
    written = cg.update_existing(source, form, read["execute_body"])
    again = cg.parse_back(written)
    assert (again["form"], again["execute_body"]) == (form, read["execute_body"])
    assert OWN_CODE in written
    assert kind == "subagents" or OWN_METHOD in written
    compile(written, kind, "exec")


@pytest.mark.parametrize("line", ["execution_mode = ", "execution_mode: Any = "])
def test_a_mode_written_as_an_attribute_is_shown_and_changed(line):
    """The form does not call a tool direct that runs in the background."""
    cg = get_codegen("tools")
    source = (
        f"class Slow(BaseTool):\n    {line}ExecutionMode.BACKGROUND\n\n"
        "    async def _execute(self, args):\n        return 1\n"
    )
    read = cg.parse_back(source)
    assert read["form"]["execution_mode"] == "background"
    form = {**read["form"], "execution_mode": "direct"}
    written = cg.update_existing(source, form, read["execute_body"])
    assert cg.parse_back(written)["form"] == form
    assert "BACKGROUND" not in written


@pytest.mark.parametrize("kind", ["tools", "triggers", "inputs", "outputs"])
def test_a_body_is_written_with_its_comments_and_can_be_emptied(kind):
    source, cg = _source(kind), get_codegen(kind)
    form = cg.parse_back(source)["form"]
    body = "# first\nx = 1\nreturn x\n# last\n"
    assert cg.parse_back(cg.update_existing(source, form, body))["execute_body"] == body
    emptied = cg.parse_back(cg.update_existing(source, form, ""))
    assert emptied["execute_body"] == "return None\n"


@pytest.mark.parametrize("kind", ["tools", "triggers", "inputs", "outputs"])
def test_a_body_that_is_not_python_is_refused_with_its_line(kind):
    source, cg = _source(kind), get_codegen(kind)
    with pytest.raises(NotPythonError) as refused:
        cg.update_existing(source, cg.parse_back(source)["form"], "\nx = 1\nif x:\n")
    assert refused.value.line == 3
    assert refused.value.part in source


def test_a_value_the_form_cannot_read_is_not_overwritten():
    source = """
from kohakuterrarium.modules.subagent.config import SubAgentConfig

BASE = ["read"]
CFG = SubAgentConfig(name="x", tools=[*BASE, "grep"], description="a" + "b")
"""
    cg = get_codegen("subagents")
    form = {**cg.parse_back(source)["form"], "name": "y"}
    assert cg.update_existing(source, form, None) == source.replace('"x"', "'y'")


@pytest.mark.parametrize("field, value", [("class_name", ""), ("execution_mode", "x")])
def test_a_field_that_says_nothing_of_use_keeps_what_is_there(field, value):
    source, cg = _source("tools"), get_codegen("tools")
    form = {**cg.parse_back(source)["form"], field: value}
    assert cg.update_existing(source, form, None) == source


@pytest.mark.parametrize("name", ["not a name", "class", "Taken"])
def test_a_class_name_that_cannot_be_is_refused(name):
    source = _source("tools") + "\n\nclass Taken:\n    pass\n"
    cg = get_codegen("tools")
    form = {**cg.parse_back(source)["form"], "class_name": name}
    with pytest.raises(RoundTripError):
        cg.update_existing(source, form, None)
