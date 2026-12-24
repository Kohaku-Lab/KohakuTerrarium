"""Scroll what tells a screen reader where it stands, such as the page of a browser."""

import ctypes
import time
from ctypes import wintypes

from kohakuterrarium.computer.windows.hand.automation import (
    YES,
    Automation,
    Element,
    Variant,
)

# A browser begins to tell of its page when it is asked the first time.
BEGINS_S, ASK_EVERY_S, LISTS_S = 2.5, 0.2, 5.0
# As far as one notch of the wheel moves the page of a browser.
NOTCH = 100
_CAN_SCROLL, _SCROLL = 30034, 10004
_TRUE = 0xFFFF
_KEEP = -1.0
# Places in the tables of functions of the interfaces.
_BOX, _GO_TO = 43, 4
# Of across and down: where it stands, how much of it is seen, whether it can move.
_ACROSS, _DOWN = (5, 7, 9), (6, 8, 10)


class ScrolledPages(Automation):
    """The parts of windows that can be scrolled to a place."""

    def __init__(self, api) -> None:
        super().__init__()
        self._api = api

    def scroll(self, window: int, x: int, y: int, right: int, down: int) -> bool:
        """Move what lies at a point of the monitors by notches of the wheel;
        ``False`` when nothing moved."""
        return self.answer(LISTS_S, False, self._scroll, window, (x, y), (right, down))

    def _scroll(
        self, window: int, at: tuple[int, int], notches: tuple[int, int]
    ) -> bool:
        until = time.monotonic() + (BEGINS_S if self._api.page_box(window) else 0)
        while not (there := self._movable(window)) and time.monotonic() < until:
            time.sleep(ASK_EVERY_S)
        found = [(_box(element), element) for element in there]
        inside = [one for one in found if _holds(one[0], at)]
        # the smallest first, as a list in a page scrolls before the page
        for box, element in sorted(inside, key=lambda one: _area(one[0])):
            pattern = element.pattern(_SCROLL)
            sizes = box.right - box.left, box.bottom - box.top
            goals = [
                _goal(pattern, *one) for one in zip((_ACROSS, _DOWN), sizes, notches)
            ]
            if any(goal != _KEEP for goal in goals):
                pattern.call(_GO_TO, *map(ctypes.c_double, goals))
                return True
        return False

    def _movable(self, window: int) -> list[Element]:
        return self._below(self._root(window), _CAN_SCROLL, Variant(YES, number=_TRUE))


def _goal(pattern: Element, places: tuple[int, int, int], size: int, notches: int):
    """The part in percent to go to, or to stay."""
    stands, seen, moves = places
    if not notches or not pattern.get(moves, kind=wintypes.BOOL):
        return _KEEP
    share = pattern.get(seen, kind=ctypes.c_double) / 100
    hidden = size / share - size if share else 0
    now = pattern.get(stands, kind=ctypes.c_double)
    if hidden <= 0:
        return _KEEP
    goal = min(100.0, max(0.0, now + 100 * notches * NOTCH / hidden))
    return _KEEP if goal == now else goal


def _box(element: Element) -> wintypes.RECT:
    box = wintypes.RECT()
    element.call(_BOX, ctypes.pointer(box))
    return box


def _holds(box: wintypes.RECT, at: tuple[int, int]) -> bool:
    return box.left <= at[0] < box.right and box.top <= at[1] < box.bottom


def _area(box: wintypes.RECT) -> int:
    return (box.right - box.left) * (box.bottom - box.top)
