"""Watches that what a creature does in the seat never moves the user's own pointer."""

import ctypes
import math
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from ctypes import wintypes
from dataclasses import dataclass
from functools import cache

from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

Point = tuple[float, float]

LOOK_EVERY_S = 0.004
# The seat is the cause of a move at most this long after something was done in it.
WITHIN_S = 0.5
# How late Windows usually tells of the user's input, beside the time between two looks.
LATE_S = 0.06
# Later than that, only so small a step within this time of the user's own moves is theirs.
SMALL_PX, IN_HAND_S = 2, 0.5
# So near to a place used in the seat, the pointer is at it.
AT_PX = 2.5
# No hand moves a pointer so far between two looks that are this close together.
JUMP_PX, JUMP_S = 400.0, 0.03
_PER_MONITOR = -4


@dataclass(frozen=True)
class Look:
    """The user's pointer at one moment, and how long ago their last input was."""

    at: float
    pointer: Point
    input_age: float


class Rule:
    """Tells a pointer that the seat moved from one that a hand moved.

    The seat moved it when no input of the user comes with the move, when it jumps, and
    when it ends at the place used last in the seat. A step of a pixel or two within the
    user's own movement, whose input Windows tells late, is only counted in ``late``.
    """

    def __init__(self, screen: tuple[int, int], seat: tuple[int, int]) -> None:
        self._scale = screen[0] / seat[0], screen[1] / seat[1]
        self._last: Look | None = None
        self._acted_until = -math.inf
        self._place: Point | None = None
        self._by_hand = -math.inf
        self.late = 0

    def begins(self, place: Point | None = None) -> None:
        """Something is being done in the seat, at ``place`` when it has one."""
        self._acted_until = math.inf
        self._place = place or self._place

    def ends(self, at: float) -> None:
        self._acted_until = at + WITHIN_S

    def is_moved_by_seat(self, look: Look) -> bool:
        last, self._last = self._last, look
        if last is None or look.pointer == last.pointer:
            return False
        between = look.at - last.at
        has_input = look.input_age <= LATE_S + between
        in_hand = look.at - self._by_hand <= IN_HAND_S
        if has_input:
            self._by_hand = look.at
        if look.at > self._acted_until:
            return False
        if self._is_at_place(look.pointer) and not self._is_at_place(last.pointer):
            return True
        if between <= JUMP_S and math.dist(last.pointer, look.pointer) > JUMP_PX:
            return True
        if has_input:
            return False
        step = max(abs(a - b) for a, b in zip(look.pointer, last.pointer))
        if step > SMALL_PX or not in_hand:
            return True
        self.late += 1
        logger.info("An input was told late", step=step, age_ms=look.input_age * 1000)
        return False

    def _is_at_place(self, pointer: Point) -> bool:
        """At the place itself, or where it lies on a screen of another size."""
        if self._place is None:
            return False
        scaled = tuple(p * s for p, s in zip(self._place, self._scale))
        return any(math.dist(pointer, one) <= AT_PX for one in (self._place, scaled))


class PointerWatch:
    """Looks at the pointer while creatures work in the seat, and remembers a stop."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._rule: Rule | None = None
        self._until = -math.inf
        self._heard: set[Callable[[], None]] = set()
        self.stopped = False

    @contextmanager
    def during(self, seat: tuple[int, int], place: Point | None) -> Iterator[None]:
        """Look while the block does something in the seat, and a moment longer."""
        with self._lock:
            if self._rule is None:
                with _real_pixels():
                    self._rule = Rule(_own_screen(), seat)
                    self._rule.is_moved_by_seat(look_now())
                threading.Thread(
                    target=self._run, args=(self._rule,), daemon=True
                ).start()
            rule = self._rule
            rule.begins(place)
            self._until = math.inf
        try:
            yield
        finally:
            with self._lock:
                now = time.monotonic()
                rule.ends(now)
                self._until = now + WITHIN_S

    @contextmanager
    def telling(self, tell: Callable[[], None]) -> Iterator[None]:
        """Have ``tell`` called at a stop within the block, from another thread."""
        self._heard.add(tell)
        try:
            yield
        finally:
            self._heard.discard(tell)

    def go_on(self) -> None:
        self.stopped = False

    def _run(self, rule: Rule) -> None:
        with _real_pixels():
            while True:
                time.sleep(LOOK_EVERY_S)
                look = look_now()
                with self._lock:
                    moved = rule.is_moved_by_seat(look)
                    if moved or look.at > self._until:
                        self.stopped = self.stopped or moved
                        self._rule = None
                        break
        if moved:
            for tell in tuple(self._heard):
                tell()


class _LastInput(ctypes.Structure):
    _fields_ = [("size", wintypes.UINT), ("time", wintypes.DWORD)]


@cache
def _windows():
    return ctypes.WinDLL("user32"), ctypes.WinDLL("kernel32")


def look_now() -> Look:
    user, kernel = _windows()
    point, last = wintypes.POINT(), _LastInput(ctypes.sizeof(_LastInput))
    user.GetCursorPos(ctypes.byref(point))
    user.GetLastInputInfo(ctypes.byref(last))
    age = (kernel.GetTickCount() - last.time) & 0xFFFFFFFF
    return Look(time.monotonic(), (point.x, point.y), age / 1000)


def _own_screen() -> tuple[int, int]:
    user, _ = _windows()
    return max(1, user.GetSystemMetrics(0)), max(1, user.GetSystemMetrics(1))


@contextmanager
def _real_pixels() -> Iterator[None]:
    """Have Windows tell this thread places as they are, on scaled monitors too."""
    switch = _windows()[0].SetThreadDpiAwarenessContext
    switch.argtypes, switch.restype = [ctypes.c_void_p], ctypes.c_void_p
    before = switch(_PER_MONITOR)
    try:
        yield
    finally:
        switch(before)
