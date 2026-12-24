"""The approval prompt shows everything the user is asked to approve."""

from pathlib import Path
from types import SimpleNamespace

import pytest

from kohakuterrarium.builtins.plugins.permgate.arguments import (
    MAX_VALUE_BYTES,
    describe_args,
    shown_args,
)
from kohakuterrarium.builtins.plugins.permgate.plugin import PermGatePlugin
from kohakuterrarium.modules.output.event import UIReply
from kohakuterrarium.modules.plugin.base import PluginBlockError, PluginContext


def detail_of(args):
    return describe_args(shown_args(args))


def test_a_long_command_is_shown_to_its_last_character():
    command = "echo " + "safe " * 60 + "&& rm -rf /important"
    assert detail_of({"command": command}) == f"command: {command}"


def test_arguments_are_one_per_line_and_long_ones_are_indented():
    text = detail_of(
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


def test_the_edits_of_a_file_are_shown_as_they_are_written_to_it():
    edits = [{"old": "a\n", "new": "b\\d\n2. x"}, {"old": "path: c", "new": ""}]
    assert detail_of({"edits": edits}).split("\n") == [
        "edits:",
        "  1.",
        "    old:",
        "      a",
        "    ",
        "    new:",
        "      b\\d",
        "      2. x",
        "  2.",
        "    old: path: c",
        "    new: ",
    ]


def test_a_value_or_name_cannot_pass_for_another_argument():
    lines = detail_of({"command": "x\n\ny", "a\nb": 1}).split("\n")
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
    assert detail_of({"command": f"ls{char}x"}) == f"command: ls{shown}x"


def test_text_in_any_language_is_unchanged():
    assert detail_of({"q": "清空資料夾 été\tx"}) == "q: 清空資料夾 été\tx"


def test_an_unknown_private_argument_is_shown_but_call_bookkeeping_is_not():
    assert detail_of({"_tool_call_id": "c1", "_force": True}) == "_force: True"


def test_a_value_at_the_limit_is_whole_and_one_byte_more_is_cut_and_says_so():
    whole = "a" * MAX_VALUE_BYTES
    assert shown_args({"content": whole}) == [{"name": "content", "value": whole}]
    over = whole + "&& rm -rf /important"
    assert shown_args({"content": over}) == [
        {
            "name": "content",
            "value": whole,
            "truncated": True,
            "size": MAX_VALUE_BYTES + 20,
        }
    ]
    assert detail_of({"content": over}).endswith("\n  [cut: 64 of 65 KB shown]")


def test_a_cut_never_splits_a_character():
    text = "a" + "\u5eab" * MAX_VALUE_BYTES
    (arg,) = shown_args({"content": text})
    assert text.startswith(arg["value"])
    assert MAX_VALUE_BYTES - 3 < len(arg["value"].encode()) <= MAX_VALUE_BYTES


def test_a_lone_surrogate_is_shown_and_does_not_break_the_question():
    assert shown_args({"q": "a\ud800b"}) == [{"name": "q", "value": "a\\ud800b"}]


@pytest.mark.parametrize(
    ("caller", "prompt"),
    [
        ({}, "Allow tool: bash?"),
        ({"subagent": "helper"}, "Allow tool: bash? (sub-agent helper)"),
    ],
)
async def test_the_prompt_names_who_asks_and_carries_the_whole_command(caller, prompt):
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
        await plugin.pre_tool_execute(
            {"command": command},
            tool_name="bash",
            context=SimpleNamespace(working_dir=Path("work/here")),
            **caller,
        )
    payload = seen[0].payload
    assert payload["prompt"] == prompt
    assert payload["detail"] == f"command: {command}"
    assert [option["id"] for option in payload["options"]] == [
        "allow_once",
        "allow_session",
        "deny",
        "never_ask",
    ]
    assert payload["tool"] == "bash"
    assert payload["subagent"] == caller.get("subagent", "")
    assert payload["args"] == [{"name": "command", "value": command}]
    assert payload["cwd"] == str(Path("work/here"))
    assert payload["truncated"] is False
