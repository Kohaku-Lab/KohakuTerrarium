"""What a creature types into a screen stands in no line that tells of the call."""

import json

import pytest

from kohakuterrarium.modules.subagent.calls import call_line
from kohakuterrarium.terminal.ktui.format import args_listed, args_preview
from kohakuterrarium.terminal.textual.tool_args import format_args_preview
from kohakuterrarium.utils.steps.typed import line_without_typed, without_typed

STEP = {"do": "type", "text": "hunter2"}


@pytest.mark.parametrize(
    "tool, args",
    [
        ("computer_do", {"steps": [{"do": "click", "x": 1}, STEP]}),
        ("computer_do", {"steps": json.dumps([STEP])}),
        ("computer_do", {"steps": json.dumps([STEP])[:-3]}),
        ("computer_do", {"actions": [{"kind": "type", "text": "hunter2"}]}),
        ("computer_do", {"steps": [{"do": "repeat", "actions": [STEP]}]}),
        ("computer_do", {"steps": STEP}),
        ("browser_act", {"actions": [{"kind": "dialog", "text": "hunter2"}]}),
        ("browser_act", {"steps": [{"action": "Type", "text": "hunter2"}]}),
        ("browser_act", {"actions": [{"ref": "e3", "text": "hunter2"}]}),
    ],
)
def test_no_line_tells_what_was_typed(tool, args):
    before = json.dumps(args)
    lines = [
        str(without_typed(tool, args)),
        call_line(tool, args),
        args_preview(tool, args),
        args_listed(tool, args),
        format_args_preview(tool, args),
    ]
    kept = " ".join(f"{k}={str(v)[:80]}" for k, v in args.items())
    lines += [line_without_typed(tool, kept[:end]) for end in range(len(kept) + 1)]
    assert not [line for line in lines if "hunt" in line]
    assert json.dumps(args) == before, "the call itself keeps its text"


def test_what_is_looked_for_or_pressed_is_told():
    steps = [{"do": "click", "text": "Save"}, {"do": "key", "keys": "enter"}]
    assert "Save" in call_line("computer_do", {"steps": steps})
    assert call_line("bash", {"command": "type x"}) == "command=type x"
    assert line_without_typed("bash", "text='x'") == "text='x'"


@pytest.mark.parametrize("typed", ["it's hunter2", 'a "b" hunter2', "a\\'\"hunter2"])
def test_quotes_in_what_was_typed_end_nothing(typed):
    kept = f"steps={[{'do': 'type', 'text': typed}, {'do': 'key', 'keys': 'tab'}]}"
    line = line_without_typed("computer_do", kept)
    assert "hunter2" not in line and "'tab'" in line
