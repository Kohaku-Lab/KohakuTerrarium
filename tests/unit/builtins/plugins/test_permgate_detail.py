"""The approval prompt shows everything the user is asked to approve."""

import pytest

from kohakuterrarium.builtins.plugins.permgate.plugin import (
    PermGatePlugin,
    describe_args,
)
from kohakuterrarium.modules.output.event import UIReply
from kohakuterrarium.modules.plugin.base import PluginBlockError, PluginContext


def test_a_long_command_is_shown_to_its_last_character():
    command = "echo " + "safe " * 60 + "&& rm -rf /important"
    assert describe_args({"command": command}) == f"command: {command}"


def test_arguments_are_one_per_line_and_long_ones_are_indented():
    text = describe_args(
        {"path": "a.py", "content": "one\ntwo\npath: b.py", "options": {"deep": [1]}}
    )
    assert text == (
        "path: a.py\n"
        "content:\n"
        "  one\n"
        "  two\n"
        "  path: b.py\n"
        "options:\n"
        '  {\n    "deep": [\n      1\n    ]\n  }'
    )


def test_a_value_or_name_cannot_pass_for_another_argument():
    lines = describe_args({"command": "x\n\ny", "a\nb": 1}).split("\n")
    assert lines == ["command:", "  x", "  ", "  y", "a\\nb: 1"]


@pytest.mark.parametrize(
    ("char", "shown"),
    [
        ("\x1b", "\\x1b"),
        ("\r", "\\r"),
        ("\x08", "\\x08"),
        ("\u202e", "\\u202e"),
        ("\u200b", "\\u200b"),
        ("\u2028", "\\u2028"),
    ],
)
def test_characters_that_hide_text_are_written_out(char, shown):
    assert describe_args({"command": f"ls{char}x"}) == f"command: ls{shown}x"


def test_text_in_any_language_is_unchanged():
    assert describe_args({"q": "清空資料夾 été\tx"}) == "q: 清空資料夾 été\tx"


def test_an_unknown_private_argument_is_shown_but_call_bookkeeping_is_not():
    assert describe_args({"_tool_call_id": "c1", "_force": True}) == "_force: True"


@pytest.mark.parametrize(
    ("caller", "prompt", "always"),
    [
        ({}, "Allow tool: bash?", "Always allow"),
        (
            {"subagent": "helper"},
            "Allow tool: bash? (sub-agent helper)",
            "Always allow in this run",
        ),
    ],
)
async def test_the_prompt_names_who_asks_and_carries_the_whole_command(
    caller, prompt, always
):
    command = "python tool.py " + "--flag value " * 40 + "--delete-everything"
    seen = []

    class Router:
        async def emit_and_wait(self, event, timeout_s=None):
            seen.append(event)
            return UIReply(event_id=event.id, action_id="deny", values={})

    class Host:
        output_router = Router()

    plugin = PermGatePlugin()
    await plugin.on_load(PluginContext(_host_agent=Host()))
    with pytest.raises(PluginBlockError):
        await plugin.pre_tool_execute({"command": command}, tool_name="bash", **caller)
    payload = seen[0].payload
    assert payload["prompt"] == prompt
    assert payload["detail"] == f"command: {command}"
    assert payload["options"][1]["label"] == always
