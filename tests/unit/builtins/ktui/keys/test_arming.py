"""No key stops by accident: what one press and the next one do."""

import pytest

from kohakuterrarium.builtins.ktui.keys.arming import SECONDS, Arm, ctrl_c, escape
from kohakuterrarium.builtins.ktui.keys.state import KeyState

IDLE, BUSY = KeyState(), KeyState(working="coder")
DRAFT = KeyState(working="coder", draft=True)
PAGES = ("graph", "work", "debug", "settings")
LIST = {"picking": True, "covered": True}


@pytest.mark.parametrize(
    "presses",
    [
        pytest.param(presses, id=name)
        for name, *presses in (
            (
                "two esc stop and a third starts again",
                (escape, BUSY, 10.0, "arm"),
                (escape, BUSY, 11.0, "stop"),
                (escape, BUSY, 11.1, "arm"),
            ),
            (
                "the wait ends",
                (escape, BUSY, 0.0, "arm"),
                (escape, BUSY, SECONDS, "arm"),
            ),
            (
                "another creature",
                (escape, BUSY, 0.0, "arm"),
                (escape, KeyState(working="lead"), 0.1, "arm"),
            ),
            (
                "a draft goes first",
                (escape, DRAFT, 0.0, "clear"),
                (escape, BUSY, 0.1, "arm"),
            ),
            (
                "a step back in between",
                (escape, BUSY, 0.0, "arm"),
                (escape, KeyState(working="coder", editing=True), 0.1, "cancel_edit"),
                (escape, BUSY, 0.2, "arm"),
            ),
            (
                "esc on a page",
                *(
                    (escape, KeyState(page=p, opened=True, working="coder"), t, "back")
                    for p in PAGES
                    for t in (0.0, 0.1, 0.2)
                ),
            ),
            (
                "the palette closes first",
                (escape, KeyState(**LIST, working="coder"), 0.0, "close"),
                (escape, KeyState(picking=True, draft=True), 0.1, "close"),
                (escape, KeyState(**LIST, page="graph", opened=True), 0.2, "close"),
                (ctrl_c, KeyState(**LIST), 0.3, "close"),
                (ctrl_c, KeyState(**LIST, working="coder"), 0.4, "stop"),
            ),
            (
                "a block is left first",
                (escape, KeyState(block="slider", working="coder"), 0.0, "out"),
                (escape, BUSY, 0.1, "arm"),
                (escape, KeyState(block="text", draft=True, editing=True), 0.2, "out"),
                (escape, BUSY, 0.3, "arm"),
            ),
            (
                "ctrl+c in a block keeps the draft",
                (ctrl_c, KeyState(block="text", draft=True), 0.0, "arm"),
                (ctrl_c, KeyState(block="text", draft=True, working="a"), 0.1, "stop"),
            ),
            (
                "ctrl+c on a page keeps the hidden draft",
                (ctrl_c, KeyState(page="graph", opened=True, draft=True, working="a"))
                + (0.0, "stop"),
            ),
            (
                "ctrl+c clears, stops and leaves",
                (ctrl_c, DRAFT, 0.0, "clear"),
                (ctrl_c, BUSY, 2.0, "stop"),
                (ctrl_c, IDLE, 4.0, "arm"),
                (ctrl_c, IDLE, 5.0, "leave"),
            ),
            (
                "ctrl+c closes a dialog with nothing to stop",
                (ctrl_c, KeyState(dialog=True, draft=True), 0.0, "unanswered"),
                (ctrl_c, IDLE, 0.1, "arm"),
                (ctrl_c, KeyState(dialog=True, working="coder"), 0.2, "stop"),
            ),
            (
                "esc and ctrl+c do not count for each other",
                (ctrl_c, IDLE, 0.0, "arm"),
                (escape, BUSY, 0.1, "arm"),
                (ctrl_c, IDLE, 0.2, "arm"),
            ),
            ("nothing to stop", (escape, IDLE, 0.0, "rest")),
            (
                "in a channel the team is stopped",
                (escape, KeyState(team="crew"), 0.0, "arm"),
                (escape, KeyState(team="crew"), 1.0, "stop"),
            ),
        )
    ],
)
def test_what_each_press_does(presses):
    arm = Arm()
    assert [press(state, arm, at) for press, state, at, _ in presses] == [
        done for *_, done in presses
    ]


def test_the_first_press_says_what_the_second_does_until_another_key():
    arm = Arm()
    escape(BUSY, arm, 0.0)
    assert arm.text(0.1) == "esc again stops coder" and arm.text(SECONDS) == ""
    assert arm.clear() and not arm.clear()
    assert escape(BUSY, arm, 0.2) == "arm"
    ctrl_c(IDLE, arm, 4.0)
    assert arm.text(4.1) == "ctrl+c again leaves"


def test_three_ctrl_c_in_a_row_always_leave():
    assert ctrl_c(BUSY, Arm(), 0.0, count=3) == "leave"
