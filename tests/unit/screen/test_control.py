"""Taking over ends by itself, so no creature waits for ever."""

import asyncio

import pytest

from kohakuterrarium.screen import control as module
from kohakuterrarium.screen.control import CREATURE, USER, Control
from tests.helpers.waiting import wait_until


class Clock:
    now = 1000.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def control(clock):
    return Control(clock)


def test_the_hand_back_is_offered_and_then_done(control, clock):
    control.take()
    clock.now += module.OFFER_AFTER_S - 1
    assert control.state() == {"holder": USER, "in_passing": False, "waiting": False}
    clock.now += 1
    assert control.state()["returns_in"] == 120
    clock.now += 119
    assert control.holder == USER
    clock.now += 1
    assert control.holder == CREATURE and "returns_in" not in control.state()


def test_a_screen_used_in_passing_is_soon_the_creatures_again(control, clock):
    control.use()
    assert control.state()["in_passing"] and control.holder == USER
    clock.now += module.QUIET_AFTER_S - 1
    control.use()
    control.pressed = True
    clock.now += module.QUIET_AFTER_S * 3
    assert control.holder == USER
    control.pressed = False
    assert control.holder == CREATURE
    assert (control.was_used(), control.was_used()) == (True, False)


def test_only_looking_around_is_nothing_the_creature_has_to_know(control):
    control.use(looking=True)
    assert control.holder == USER and not control.was_used()
    control.use()
    control.use(looking=True)
    assert control.was_used()


@pytest.mark.parametrize(
    ("taken", "waits", "seconds", "told"),
    [
        (True, 0, 0, [["click", "type"]]),
        # it came back by itself, a call goes on by itself, nobody took it over
        (True, 0, module.RETURN_AFTER_S, []),
        (True, 1, 0, []),
        (False, 0, 0, []),
    ],
)
def test_only_a_hand_back_that_nothing_waits_for_is_told(
    control, clock, taken, waits, seconds, told
):
    heard = []
    if taken:
        control.take()
    control.use("click")
    control.on_return(heard.append)
    control.use("scroll", looking=True)
    control.use("type")
    control.waiting = waits
    clock.now += seconds
    for _ in range(2):
        control.hand_back()
    assert heard == told and control.holder == CREATURE


def test_using_a_screen_that_was_taken_over_keeps_it(control, clock):
    control.take()
    control.use()
    clock.now += module.QUIET_AFTER_S * 3
    assert control.holder == USER and not control.state()["in_passing"]


def test_input_starts_the_time_again(control, clock):
    control.take()
    clock.now += 290
    control.touch()
    clock.now += 290
    assert control.holder == USER


def test_a_late_input_does_not_take_the_screen_back(control, clock):
    control.take()
    clock.now += module.RETURN_AFTER_S
    control.touch()
    assert control.holder == CREATURE


def test_a_closed_panel_gives_back_soon_unless_it_returns(control, clock):
    control.come()
    control.take()
    control.leave()
    clock.now += module.LEFT_AFTER_S - 1
    control.come()
    clock.now += module.LEFT_AFTER_S
    assert control.holder == USER
    control.leave()
    clock.now += module.LEFT_AFTER_S
    assert control.holder == CREATURE


def test_the_user_keeps_control_while_one_panel_is_open(control, clock):
    control.come()
    control.take()
    control.come()
    control.leave()
    clock.now += module.LEFT_AFTER_S
    assert control.holder == USER
    control.leave()
    clock.now += module.LEFT_AFTER_S
    assert control.holder == CREATURE


async def test_a_waiting_call_is_told_and_counted(control, monkeypatch):
    monkeypatch.setattr(module, "ASK_EVERY_S", 0.01)
    told = []
    await control.free(told.append)
    assert told == []
    control.take()
    waiting = asyncio.create_task(control.free(told.append))
    await wait_until(lambda: told)
    assert (told, control.state()["waiting"]) == ([True], True)
    control.give_back()
    await asyncio.wait_for(waiting, 30)
    assert (told, control.state()["waiting"]) == ([True, False], False)


async def test_a_cancelled_wait_is_no_longer_shown(control):
    told = []
    control.take()
    waiting = asyncio.create_task(control.free(told.append))
    await asyncio.sleep(0)
    waiting.cancel()
    with pytest.raises(asyncio.CancelledError):
        await waiting
    assert (told, control.waiting) == ([True, False], 0)
