"""Unit tests for :mod:`kohakuterrarium.builtins.ktui.keys.arming`: no key stops by accident."""

import pytest

from kohakuterrarium.builtins.ktui.keys.arming import SECONDS, Arm, ctrl_c, escape
from kohakuterrarium.builtins.ktui.keys.state import KeyState

BUSY = KeyState(working="coder")


def test_two_esc_stop_and_the_first_says_so():
    arm = Arm()
    assert escape(BUSY, arm, 10.0) == "arm"
    assert arm.text(10.1) == "esc again stops coder"
    assert escape(BUSY, arm, 11.0) == "stop"
    assert arm.text(11.0) == ""
    assert escape(BUSY, arm, 11.1) == "arm", "a third starts again"


def test_the_wait_ends_by_time_by_a_key_and_by_another_creature():
    arm = Arm()
    escape(BUSY, arm, 0.0)
    assert arm.text(SECONDS) == ""
    assert escape(BUSY, arm, SECONDS) == "arm"
    assert arm.clear() and not arm.clear()
    assert escape(BUSY, arm, SECONDS + 0.1) == "arm"
    assert escape(KeyState(working="lead"), arm, SECONDS + 0.2) == "arm"


@pytest.mark.parametrize("page", ["graph", "work", "debug", "settings"])
def test_esc_on_a_page_never_stops(page):
    arm, state = Arm(), KeyState(page=page, opened=True, working="coder")
    assert [escape(state, arm, t / 10) for t in range(5)] == ["back"] * 5


def test_two_esc_with_a_draft_clear_it_and_do_not_stop():
    arm = Arm()
    assert escape(KeyState(working="coder", draft=True), arm, 0.0) == "clear"
    assert escape(BUSY, arm, 0.1) == "arm"


def test_a_step_back_in_between_disarms():
    arm = Arm()
    escape(BUSY, arm, 0.0)
    assert escape(KeyState(working="coder", editing=True), arm, 0.1) == "cancel_edit"
    assert escape(BUSY, arm, 0.2) == "arm"


def test_the_palette_closes_before_anything_else():
    for state in (
        KeyState(picking=True, covered=True, working="coder"),
        KeyState(picking=True, draft=True, working="coder"),
        KeyState(picking=True, covered=True, page="graph", opened=True),
    ):
        assert escape(state, Arm(), 0.0) == "close", state
    # ctrl+c still stops at once; idle it closes the list instead of leaving
    busy = KeyState(picking=True, covered=True, working="coder")
    assert ctrl_c(busy, Arm(), 0.0) == "stop"
    assert ctrl_c(KeyState(picking=True, covered=True), Arm(), 0.0) == "close"


def test_ctrl_c_closes_a_dialog_with_nothing_to_stop():
    arm = Arm()
    typed = KeyState(dialog=True, draft=True)
    assert ctrl_c(typed, arm, 0.0) == "unanswered"
    assert ctrl_c(KeyState(), arm, 0.1) == "arm", "the next one starts to leave"
    assert ctrl_c(KeyState(dialog=True, working="coder"), arm, 0.2) == "stop"
    assert ctrl_c(typed, arm, 0.3, count=3) == "leave"


def test_esc_leaves_a_block_before_anything_else():
    arm = Arm()
    for state in (
        KeyState(block="slider", working="coder"),
        KeyState(block="text", working="coder", draft=True, editing=True),
    ):
        assert escape(state, arm, 0.0) == "out"
        assert escape(KeyState(working="coder"), arm, 0.1) == "arm", "the first one"
        arm.clear()


def test_ctrl_c_in_a_block_stops_and_keeps_the_draft():
    state = KeyState(block="text", draft=True, working="coder")
    assert ctrl_c(state, Arm(), 0.0) == "stop"
    assert ctrl_c(KeyState(block="text", draft=True), Arm(), 0.0) == "arm"


def test_idle_esc_does_nothing_and_in_a_channel_the_team_is_stopped():
    assert escape(KeyState(), Arm(), 0.0) == "rest"
    arm = Arm()
    assert escape(KeyState(team="crew"), arm, 0.0) == "arm"
    assert escape(KeyState(team="crew"), arm, 1.0) == "stop"


def test_ctrl_c_clears_stops_and_leaves():
    arm = Arm()
    draft = KeyState(working="coder", draft=True)
    assert ctrl_c(draft, arm, 0.0) == "clear"
    assert ctrl_c(BUSY, arm, 2.0) == "stop"
    assert ctrl_c(KeyState(), arm, 4.0) == "arm"
    assert arm.text(4.1) == "ctrl+c again leaves"
    assert ctrl_c(KeyState(), arm, 5.0) == "leave"


def test_ctrl_c_on_a_page_stops_and_keeps_the_hidden_draft():
    state = KeyState(page="graph", opened=True, draft=True, working="coder")
    assert ctrl_c(state, Arm(), 0.0) == "stop"


def test_esc_and_ctrl_c_do_not_count_for_each_other():
    arm = Arm()
    assert ctrl_c(KeyState(), arm, 0.0) == "arm"
    assert escape(BUSY, arm, 0.1) == "arm"
    assert ctrl_c(KeyState(), arm, 0.2) == "arm"


def test_three_ctrl_c_in_a_row_always_leave():
    assert ctrl_c(BUSY, Arm(), 0.0, count=3) == "leave"
