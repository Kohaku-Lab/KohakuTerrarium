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
MOVING = (0, (962, -150), 5)
# A step at A goes on from 0 to 0.1 s. Looks are (time, pointer, age of the last input) in
# milliseconds; then whether the work stops, and how many late inputs are counted.
CASES = {
    "the oldest report of ten minutes by hand": (
        [MOVING, (8, (962, -159), 62)],
        (False, 0),
    ),
    "one pixel told late, in a moving hand": (
        [MOVING, (8, (962, -159), 5), (16, (962, -160), 79)],
        (False, 1),
    ),
    "one pixel after a long rest": (
        [(0, FAR, 9000), (8, (1800, 41), 9008)],
        (True, 0),
    ),
    "one pixel soon after a rest began": (
        [(0, FAR, 700), (8, (1800, 41), 708)],
        (True, 0),
    ),
    "three pixels told late": (
        [MOVING, (8, (962, -159), 5), (16, (962, -162), 79)],
        (True, 0),
    ),
    "a jump in a moving hand": ([(0, FAR, 5), (8, (1300, 40), 5)], (True, 0)),
    "a slow look at a fast hand": ([(0, FAR, 5), (90, (1300, 40), 5)], (False, 0)),
    "the place of the step": ([(0, (290, 300), 5), (8, A, 5)], (True, 0)),
    "the place on a larger monitor": (
        [(0, (590, 600), 5), (8, (600, 600), 5)],
        (True, 0),
    ),
    "a pointer that rests at the place": ([(0, A, 5), (8, (301, 300), 5)], (False, 0)),
    "another program, long after the work": (
        [(0, FAR, 9000), (700, (5, 5), 9700)],
        (False, 0),
    ),
}


@pytest.mark.parametrize(("looks", "expected"), CASES.values(), ids=CASES)
def test_what_stops_the_work_and_what_is_only_counted(looks, expected):
    rule = Rule((3840, 2160), SEAT)
    rule.begins(A)
    found = False
    for at, place, age in looks:
        if at > 100:
            rule.ends(0.1)
        found = rule.is_moved_by_seat(Look(at / 1000, place, age / 1000)) or found
    assert (found, rule.late) == expected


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
        pointer, "look_now", lambda: Look(time.monotonic(), at_place(), 0.0)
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
