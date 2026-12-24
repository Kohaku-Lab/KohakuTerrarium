"""Which programs of the seat are named for drawing on a slower graphics card."""

import sys

import pytest

if sys.platform != "win32":
    pytest.skip("the counters of Windows", allow_module_level=True)

from kohakuterrarium.computer.windows.seat.hand.cards import Card, Placement

FAST = Card("0,1", "Fast", 24_000, "fast.json")
SLOW = Card("0,2", "Slow", 8_000)
PROGRAM, WORKER, HIDDEN = 10, 11, 12


class Api:
    shown = [PROGRAM]

    def names(self):
        return {PROGRAM: "paint.exe", WORKER: "gpu.exe", HIDDEN: "service.exe"}

    def parents(self):
        return {WORKER: PROGRAM, HIDDEN: 1}

    def windows(self):
        return self.shown

    def process_of(self, window):
        return window

    def title(self, window):
        return "Paint"

    def is_furniture(self, window):
        return False


@pytest.fixture
def seen():
    """The placement over a clock and counters of plain values."""
    drawn, now, api = {(PROGRAM, SLOW.id): 500.0}, [0.0], Api()
    kinds = (lambda: [SLOW, FAST], lambda: dict(drawn), lambda: now[0])
    placement = Placement(api, *kinds)

    def after(seconds, use=()):
        now[0] += seconds
        for process, card, share in use:
            key = (process, card.id)
            drawn[key] = drawn.get(key, 0.0) + share * seconds
        return [(one["program"], one["card"]) for one in placement.misplaced()]

    return after, api


def test_only_what_draws_now_on_the_slower_card_is_named(seen):
    after, _ = seen
    assert after(5) == []
    assert after(5, [(PROGRAM, SLOW, 0.01)]) == []
    assert after(5, [(HIDDEN, SLOW, 0.9)]) == []
    assert after(5, [(PROGRAM, SLOW, 0.5)]) == [("paint.exe", "Slow")]
    # it stays named while it rests, until it draws on the other card
    assert after(5) == [("paint.exe", "Slow")]
    assert after(5, [(PROGRAM, FAST, 0.5)]) == []


def test_a_helper_process_counts_for_the_program_with_the_window(seen):
    after, api = seen
    assert after(5, [(WORKER, SLOW, 0.4)]) == [("paint.exe", "Slow")]
    api.shown = []
    assert after(5) == []
