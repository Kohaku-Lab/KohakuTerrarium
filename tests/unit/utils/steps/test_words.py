"""A step written in the words of the other tool is read as it is meant, or refused."""

import pytest

from kohakuterrarium.browser.actions.kinds import FIELDS as BROWSER_FIELDS
from kohakuterrarium.browser.actions.parse import parse_actions
from kohakuterrarium.browser.errors import ActionSpecError
from kohakuterrarium.computer.errors import StepListError
from kohakuterrarium.computer.steps.check import checked_steps
from kohakuterrarium.computer.steps.kinds import KINDS as COMPUTER_KINDS
from kohakuterrarium.utils.steps import words

SIZE = (400, 300)


def in_browser(step):
    (action,) = parse_actions([step])
    return action


def on_computer(step):
    (done,) = checked_steps([step], SIZE)
    return done


@pytest.mark.parametrize(
    ("theirs", "own"),
    [
        ({"do": "click", "x": 4, "y": 5}, {"kind": "click", "x": 4, "y": 5}),
        ({"do": "key", "keys": "ctrl+a"}, {"kind": "press", "key": "Control+a"}),
        ({"do": "key", "keys": "enter"}, {"kind": "press", "key": "Enter"}),
        ({"kind": "press", "key": "ctrl++"}, {"kind": "press", "key": "Control++"}),
        ({"do": "move", "x": 4, "y": 5}, {"kind": "hover", "x": 4, "y": 5}),
        (
            {"do": "click", "x": 4, "y": 5, "count": 2, "with": "ctrl+shift"},
            {
                "kind": "click",
                "x": 4,
                "y": 5,
                "double": True,
                "modifiers": ["Control", "Shift"],
            },
        ),
        ({"do": "open", "text": "http://a"}, {"kind": "open", "url": "http://a"}),
        ({"do": "wait", "ms": 1500}, {"kind": "wait", "seconds": 1.5}),
        (
            {"do": "check", "that": {"text": "Saved"}},
            {"kind": "wait", "until": {"text": "Saved"}},
        ),
        (
            {"kind": "wait", "until": "text_gone", "text": "Loading"},
            {"kind": "wait", "until": {"text_gone": "Loading"}},
        ),
        (
            {"kind": "wait", "until": {"that": "text_gone", "text": "Loading"}},
            {"kind": "wait", "until": {"text_gone": "Loading"}},
        ),
        (
            {"kind": "wait", "until": {"role": "button", "name": "Next"}},
            {
                "kind": "wait",
                "until": {"control": {"role": "button", "name": "Next"}},
            },
        ),
        ({"action": "navigate", "url": "http://a.test"}, None),
        ({"kind": "goto", "url": "http://a.test"}, None),
    ],
)
def test_the_browser_reads_the_words_of_the_computer(theirs, own):
    own = own or {"kind": "open", "url": "http://a.test"}
    assert in_browser(theirs) == in_browser(own)


@pytest.mark.parametrize(
    ("theirs", "own"),
    [
        ({"kind": "press", "key": "ctrl+a"}, {"do": "key", "keys": "ctrl+a"}),
        ({"kind": "hover", "x": 4, "y": 5}, {"do": "move", "x": 4, "y": 5}),
        (
            {"kind": "click", "x": 4, "y": 5, "double": True, "modifiers": ["ctrl"]},
            {"do": "click", "x": 4, "y": 5, "count": 2, "with": "ctrl"},
        ),
        ({"kind": "wait", "seconds": 0.5}, {"do": "wait", "ms": 500}),
        (
            {"kind": "wait", "text_gone": "Loading"},
            {"do": "wait", "until": {"text_gone": "Loading"}},
        ),
        (
            {"do": "check", "that": "window", "window": "Save"},
            {"do": "check", "that": {"window": "Save"}},
        ),
        (
            {"do": "check", "that": {"that": "still"}},
            {"do": "check", "that": {"still": 400}},
        ),
        (
            {"do": "check", "that": {"changed": {"region": [0, 0, 50, 50]}}},
            {"do": "check", "that": {"changed": True, "region": [0, 0, 50, 50]}},
        ),
        (
            {"do": "repeat", "actions": [{"kind": "press", "key": "a"}], "times": 2},
            {"do": "repeat", "steps": [{"do": "key", "keys": "a"}], "times": 2},
        ),
    ],
)
def test_the_computer_reads_the_words_of_the_browser(theirs, own):
    assert on_computer(theirs) == on_computer(own)


TWO_MEANINGS = [
    {"that": "text_gone", "text_gone": "A", "text": "B"},
    {"that": "text", "text_gone": "A"},
    {"text": "A", "text_gone": "B"},
    {"that": {"text": "A"}, "text_gone": "B"},
]
NONE = [{"txet": "A"}, {"that": "gone"}, {"text": "A", "regoin": [1]}, {"text": 3}]


@pytest.mark.parametrize("condition", TWO_MEANINGS + NONE)
def test_a_condition_of_two_meanings_or_none_is_refused_with_the_right_form(condition):
    with pytest.raises(ActionSpecError, match="such as {"):
        in_browser({"kind": "wait", "until": condition})
    with pytest.raises(StepListError, match="such as {"):
        on_computer({"do": "check", "that": condition})


@pytest.mark.parametrize(
    ("step", "says"),
    [
        ({"kind": "click", "do": "press", "ref": "e1"}, "say"),
        ({"kind": "press", "key": "a", "keys": "b"}, "different things"),
        ({"kind": "click", "ref": "e1", "double": True, "count": 1}, "different"),
        ({"kind": "wait", "until": {"text": "a"}, "that": {"text": "b"}}, "different"),
    ],
)
def test_a_step_that_says_two_things_is_refused(step, says):
    with pytest.raises(ActionSpecError, match=says):
        in_browser(step)


def test_every_word_of_the_table_is_one_the_tools_have():
    for browser, computer in words.KINDS:
        assert browser in BROWSER_FIELDS and computer in COMPUTER_KINDS
    for kind, fields in words.FIELDS.items():
        assert {field.browser for field in fields} <= BROWSER_FIELDS[kind]
