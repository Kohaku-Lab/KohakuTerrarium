"""Modules written by hand: what the form shows of them, and when it shows none."""

import pytest

from kohakuterrarium.studio.editors.codegen import pending, plugin
from kohakuterrarium.studio.editors.codegen.contract import RoundTripError
from kohakuterrarium.studio.editors.codegen.init import get_codegen

TOOL = """
from kohakuterrarium.modules.tool.base import BaseTool, ExecutionMode

class MyTool(BaseTool):
    needs_context: bool = True
    description = "does " "stuff"

    @property
    def tool_name(self) -> str:
        return "my_tool"

    @property
    def execution_mode(self) -> ExecutionMode:
        return ExecutionMode.STATEFUL

    @staticmethod
    async def _execute(args, context=None):
        return 1
"""
PLUGIN = """
class Helper:
    name = "not this one"

class P(BasePlugin):
    name = "demo"
    priority: int = 25

    async def on_load(self, context):
        return "kept"

    def helper(self):
        return None
"""
TRIGGER = """
class T(mod.BaseTrigger):
    universal = True
    setup_tool_name: str = "set_tick"
    x = y = "neither"

    async def wait_for_trigger(self):
        return 42
"""
INPUT = """
class S(BaseInputModule):
    async def get_input(self):
        return "old"
"""
OUTPUT = """
class O(OutputModule):
    async def write_output(self, content):
        return None
"""
SUBAGENT = """
PROMPT = "you " "explore"
OTHER = x = "neither"

def helper():
    return OtherCall()

CFG = mod.SubAgentConfig(
    "positional",
    name="explore",
    system_prompt=PROMPT,
    description=UNKNOWN,
    tools=("read", "grep"),
    model=1 + 2,
    unknown_key=0x10,
)
"""


@pytest.mark.parametrize(
    "kind, source, shown, body",
    [
        (
            "tools",
            TOOL,
            {
                "class_name": "MyTool",
                "tool_name": "my_tool",
                "execution_mode": "stateful",
                "needs_context": True,
            },
            "return 1",
        ),
        (
            "plugins",
            PLUGIN,
            {
                "class_name": "P",
                "name": "demo",
                "priority": 25,
                "enabled_hooks": [{"name": "on_load", "body": 'return "kept"'}],
            },
            "",
        ),
        (
            "triggers",
            TRIGGER,
            {"class_name": "T", "universal": True, "setup_tool_name": "set_tick"},
            "return 42",
        ),
        (
            "inputs",
            INPUT,
            {"class_name": "S", "method_name": "get_input"},
            'return "old"',
        ),
        (
            "outputs",
            OUTPUT,
            {"class_name": "O", "method_name": "write_output"},
            "return None",
        ),
        (
            "subagents",
            SUBAGENT,
            {
                "name": "explore",
                "system_prompt": "you explore",
                "description": "",
                "tools": ["read", "grep"],
            },
            "",
        ),
    ],
)
def test_what_the_form_shows(kind, source, shown, body):
    read = get_codegen(kind).parse_back(source)
    assert read["mode"] == "simple"
    assert {field: read["form"][field] for field in shown} == shown
    assert read["execute_body"].strip() == body


@pytest.mark.parametrize(
    "kind, source, field, value, before, after",
    [
        ("tools", TOOL, "tool_name", "other", '"my_tool"', '"other"'),
        ("plugins", PLUGIN, "priority", 7, "25", "7"),
        ("triggers", TRIGGER, "setup_tool_name", "tock", '"set_tick"', '"tock"'),
        ("triggers", TRIGGER, "universal", False, "True", "False"),
        ("subagents", SUBAGENT, "name", "look", 'name="explore"', 'name="look"'),
    ],
)
def test_one_field_changes_one_place(kind, source, field, value, before, after):
    codegen = get_codegen(kind)
    form = {**codegen.parse_back(source)["form"], field: value}
    written = codegen.update_existing(source, form, None).replace("'", '"')
    assert written == source.replace(before, after, 1)


@pytest.mark.parametrize(
    "kind, source, body, before",
    [
        ("tools", TOOL, "return 2", "return 1"),
        ("triggers", TRIGGER, "return 2", "return 42"),
        ("inputs", INPUT, "return 2", 'return "old"'),
        ("outputs", OUTPUT, "return 2", "return None"),
    ],
)
def test_a_new_body_keeps_what_stands_around_it(kind, source, body, before):
    written = get_codegen(kind).update_existing(source, {}, body)
    assert written == source.replace(before, body)


KINDS = ("tools", "plugins", "triggers", "inputs", "outputs", "subagents")
WITHOUT_ITS_METHOD = [
    ("tools", "class A(BaseTool):\n    pass\n"),
    ("triggers", "class A(BaseTrigger):\n    pass\n"),
    ("inputs", "class A(BaseInputModule):\n    pass\n"),
]


@pytest.mark.parametrize(
    "kind, source",
    [
        *[(kind, source) for kind in KINDS for source in ("def x(:\n", "x = 1\n")],
        *WITHOUT_ITS_METHOD,
    ],
)
def test_what_the_form_cannot_show_is_edited_as_text(kind, source):
    read = get_codegen(kind).parse_back(source)
    assert read["mode"] == "raw" and read["warnings"]


@pytest.mark.parametrize("kind", KINDS)
def test_a_form_is_not_written_into_a_file_without_the_module(kind):
    with pytest.raises(RoundTripError):
        get_codegen(kind).update_existing("x = 1\n", {"name": "x"}, "return 1")


def test_a_kind_without_a_form_keeps_its_source():
    source = "class Custom:\n    pass\n"
    assert pending.parse_back_stub(source)["mode"] == "raw"
    assert pending.update_existing_stub(source, {"name": "y"}, "body") == source


def test_the_options_of_a_plugin_live_beside_it():
    option = {
        "name": "rate_limit",
        "type_hint": "int",
        "default": 60,
        "required": False,
        "description": "",
    }
    read = plugin.parse_back(PLUGIN, sidecar_schema=[{**option, "other": 1}, "bad"])
    assert read["form"]["options_schema"] == [option]
    [(name, text)] = plugin.sidecar_files(read["form"]).items()
    assert name == ".schema.json" and '"rate_limit"' in text
    assert plugin.sidecar_files({"options_schema": []}) == {".schema.json": None}
    # A list that cannot be read must not take the stored one away.
    assert plugin.sidecar_files({"options_schema": ["bad"]}) == {}
    assert plugin.sidecar_files({"options_schema": "bad"}) == {}
