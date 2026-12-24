"""Scroll in a window that is not in front, where the driver cannot turn the wheel."""

import ctypes
from collections.abc import Callable
from ctypes import wintypes

LINES_A_NOTCH, MOST_LINES = 3, 300
_ACROSS, _DOWN = 0x114, 0x115
_WHEEL, _WHEEL_ACROSS, _NOTCH = 0x20A, 0x20E, 120

Way = Callable[[int, int], None]


class Scrolling:
    """Tells the parts of a window to scroll; none says what comes of it."""

    def __init__(self, api) -> None:
        self._api = api
        self._user = ctypes.WinDLL("user32")
        self._user.PostMessageW.argtypes = [
            *(wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM),
        ]

    def ways(self, window: int, x: int, y: int) -> list[Way]:
        """What to try at a point of the monitors, the likeliest first; each takes the
        notches to the right and down."""
        parts = self._api.parts_at(window, x, y)[:2]
        at = (y & 0xFFFF) << 16 | (x & 0xFFFF)
        lines = [lambda dx, dy, p=part: self._by_lines(p, dx, dy) for part in parts]
        turns = [
            lambda dx, dy, p=part: self._turn(p, at, dx, dy)
            for part in [*parts, window]
        ]
        return lines + turns

    def _by_lines(self, part: int, dx: int, dy: int) -> None:
        for message, notches in ((_DOWN, dy), (_ACROSS, dx)):
            for _ in range(min(MOST_LINES, abs(notches) * LINES_A_NOTCH)):
                self._user.PostMessageW(part, message, int(notches > 0), 0)

    def _turn(self, part: int, at: int, dx: int, dy: int) -> None:
        for message, notches in ((_WHEEL, -dy), (_WHEEL_ACROSS, dx)):
            if notches:
                turned = ((notches * _NOTCH) & 0xFFFF) << 16
                self._user.PostMessageW(part, message, turned, at)
