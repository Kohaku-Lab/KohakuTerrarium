"""What one line says of a call and of a message."""

import json

import pytest

from kohakuterrarium.terminal.ktui.format import args_listed, args_preview, said_line
from kohakuterrarium.utils.steps.typed import DOTS

STEPS = [
    {"do": "click", "text": "Save"},
    {"do": "wait", "seconds": 1},
    {"do": "key", "keys": "ctrl+s"},
    {"do": "type", "text": "my password"},
]


@pytest.mark.parametrize(
    "tool, args, line",
    [
        ("computer_do", {"steps": STEPS}, "click “Save”, key ctrl+s, type"),
        ("computer_do", {"steps": json.dumps(STEPS[:1])}, "click “Save”"),
        ("computer_do", {"steps": [{"do": "wait", "seconds": 9}]}, "wait"),
        ("computer_do", {"steps": "[{"}, DOTS),
        (
            "browser_act",
            {"actions": [{"kind": "press", "key": "Enter"}]},
            "press Enter",
        ),
        ("write", {"path": "a\u202egpj.exe"}, "a[U+202E]gpj.exe"),
        ("bash", {"command": "rm b\u202egpj.exe"}, "rm b[U+202E]gpj.exe"),
    ],
)
def test_a_call_is_told_in_words_without_what_is_typed_and_with_hidden_signs(
    tool, args, line
):
    assert args_preview(tool, args) == line


@pytest.mark.parametrize(
    "steps",
    [
        STEPS,
        json.dumps(STEPS),
        [{"do": "hold", "keys": "shift", "steps": STEPS}],
        json.dumps(STEPS)[:-4],
    ],
)
def test_an_opened_call_lists_all_it_was_given_but_what_is_typed(steps):
    shown = args_listed("computer_do", {"steps": steps, "screen": "desk"})
    assert "desk" in shown and "password" not in shown


def test_an_opened_call_has_every_word_of_a_long_argument_and_repeats_no_short_one():
    script = "\n".join(f"echo {at}" for at in range(200))
    shown = args_listed("bash", {"command": script, "timeout": 5})
    assert [line.strip() for line in shown.splitlines()][1:201] == script.splitlines()
    assert args_listed("bash", {"command": "ls -la"}) == ""


@pytest.mark.parametrize(
    "text, line",
    [
        ("## Plan\n\n| Line | Stops |\n|---|---|\n| **North** | 6 |", "Plan Line S…"),
        ("**Yes**", "Yes"),
        ("", ""),
    ],
)
def test_a_message_is_quoted_by_its_words(text, line):
    assert said_line(text, 12) == line
