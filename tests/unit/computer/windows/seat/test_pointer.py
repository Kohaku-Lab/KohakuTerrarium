"""Whether the seat moved the user's pointer, and what a stop does."""

import asyncio
import sys
import threading
import time

import pytest

from kohakuterrarium.computer.errors import ScreenError
from kohakuterrarium.computer.windows.seat import pointer
from kohakuterrarium.computer.windows.seat.pointer import Look, PointerWatch, Rule
from kohakuterrarium.computer.windows.seat.screen import SeatScreen

SEAT = (1920, 1080)
A, B, FAR = (300, 300), (900, 700), (1800, 40)
# A step at A goes on from 0 to 0.1 s. Looks are (time, pointer, age of the last input) in
# milliseconds; then whether the work stops.
CASES = {
    "a hand that passes the place of the step": (
        [(0, (290, 300), 5), (8, A, 5)],
        False,
    ),
    "its input is told late": ([(0, (290, 300), 60), (8, A, 180)], False),
    "a fast hand": ([(0, FAR, 5), (8, (1300, 40), 5)], False),
    "someone types, the mouse rolls on": ([(0, FAR, 5), (8, (1800, 41), 300)], False),
    "nobody is there and it goes to the place": ([(0, FAR, 900), (8, A, 908)], True),
    "the place on a larger monitor": ([(0, FAR, 900), (8, (600, 600), 908)], True),
    "it rests at the place": ([(0, A, 900), (8, (301, 300), 908)], False),
    "another program puts it elsewhere": ([(0, FAR, 900), (8, (5, 5), 908)], False),
    "long after the work": ([(0, FAR, 9000), (700, A, 9700)], False),
}


@pytest.mark.parametrize(("looks", "stops"), CASES.values(), ids=CASES)
def test_only_a_pointer_that_nobody_touched_stops_the_work(looks, stops):
    rule = Rule((3840, 2160), SEAT)
    rule.begins(A)
    found = False
    for at, place, age in looks:
        if at > 100:
            rule.ends(0.1)
        found = rule.is_moved_by_seat(Look(at / 1000, place, age / 1000)) or found
    assert found == stops


class Hand:
    """A seat where a step at A takes until it is let go, and moves the user's pointer."""

    def __init__(self) -> None:
        self.moved = threading.Event()
        self.done: list[dict] = []

    async def ask(self, op, **values):
        step = values["step"]
        if step["x"] == A[0]:
            self.moved.set()
            await asyncio.sleep(60)
        self.done.append(step)
        return {"note": None}


@pytest.mark.skipif(sys.platform != "win32", reason="the pointer of Windows")
async def test_a_stop_ends_the_step_and_lasts_until_the_user_lets_it_go_on(monkeypatch):
    hand, watch = Hand(), PointerWatch()
    at_place = lambda: A if hand.moved.is_set() else FAR  # noqa: E731
    monkeypatch.setattr(
        pointer, "look_now", lambda: Look(time.monotonic(), at_place(), 9.0)
    )
    creature, user = (SeatScreen(hand, SEAT, watch) for _ in range(2))
    user.guarded = False
    click = {"do": "click", "x": A[0], "y": A[1]}
    other = {"do": "click", "x": B[0], "y": B[1]}

    with pytest.raises(ScreenError, match="own pointer moved"):
        await asyncio.wait_for(creature.perform(click), 20)
    with pytest.raises(ScreenError, match="own pointer moved"):
        await creature.perform(other)
    assert hand.done == []
    await user.perform(other)
    assert hand.done == [other]
    watch.go_on()
    await creature.perform(other)
    assert hand.done == [other, other]
