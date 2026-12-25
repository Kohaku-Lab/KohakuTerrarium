"""What the line of a call says of its arguments."""

import json

import pytest

from kohakuterrarium.builtins.ktui.format import args_preview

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
        ("computer_do", {"steps": "[{"}, "[{"),
        (
            "browser_act",
            {"actions": [{"kind": "press", "key": "Enter"}]},
            "press Enter",
        ),
    ],
)
def test_steps_are_told_in_words_and_never_what_is_typed(tool, args, line):
    assert args_preview(tool, args) == line
