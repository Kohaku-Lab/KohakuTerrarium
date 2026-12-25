"""Clicks and drags told to a window, while the pointer stays with the user."""

import ctypes
import time
from ctypes import wintypes

from kohakuterrarium.computer.windows.hand import qt

_MOVE = 0x200
# Down and up of a button, and what says that it is held.
_BUTTONS = {
    "left": (0x201, 0x202, 0x1),
    "right": (0x204, 0x205, 0x2),
    "middle": (0x207, 0x208, 0x10),
}
_BETWEEN_S = 0.05
# Two presses count as two only when the clock of Windows moved on, which takes 16 ms.
_HELD_S = 0.02
# A menu that opens brings up the user's pointer again.
_STAYS = 3

Spot = tuple[int, int]


class Mouse:
    """Tells the part of a window at a point of the monitors; nothing says what comes
    of it."""

    def __init__(self, api) -> None:
        self._api = api
        user = self._user = ctypes.WinDLL("user32")
        user.ScreenToClient.argtypes = [wintypes.HWND, ctypes.c_void_p]
        user.PostMessageW.argtypes = [
            *(wintypes.HWND, wintypes.UINT, wintypes.WPARAM, ctypes.c_long),
        ]

    def click(self, window: int, at: Spot, button: str, count: int) -> bool:
        part = self._part(window, at)
        down, up, held = _BUTTONS[button]
        self._tell(part, _MOVE, 0, at)
        for _ in range(count):
            time.sleep(_BETWEEN_S)
            self._tell(part, down, held, at)
            self._tell(part, up, 0, at)
        return True

    def click_in_qt(self, window: int, at: Spot, button: str, count: int) -> bool:
        """Qt also hears where the pointer of the user is, after a release and when a
        menu opens, so the last it is told of is this place. A menu forgets its entry
        by it, and takes only a move to another point for one."""
        part = self._part(window, at)
        in_menu = qt.drops_down(self._api.class_of(part))
        down, up, held = _BUTTONS[button]
        self._tell(part, _MOVE, 0, at)
        time.sleep(_BETWEEN_S)
        for number in range(count):
            if number:
                time.sleep(_HELD_S)
                self._tell(part, up, 0, at)
            self._tell(part, down, held, at)
        if in_menu:
            self._tell(part, _MOVE, held, (at[0] + 1, at[1]))
        self._tell(part, up, 0, at)
        for _ in range(_STAYS):
            time.sleep(_BETWEEN_S)
            self._tell(part, _MOVE, 0, at)
        return True

    def drag(
        self, window: int, start: Spot, end: Spot, button: str, ms: int, steps: int
    ) -> bool:
        part = self._part(window, start)
        down, up, held = _BUTTONS[button]
        self._tell(part, _MOVE, 0, start)
        self._tell(part, down, held, start)
        for step in range(1, steps + 1):
            time.sleep(ms / 1000 / steps)
            x, y = (round(a + (b - a) * step / steps) for a, b in zip(start, end))
            self._tell(part, _MOVE, held, (x, y))
        self._tell(part, up, 0, end)
        return True

    def _part(self, window: int, at: Spot) -> int:
        return next(iter(self._api.parts_at(window, *at)), window)

    def _tell(self, part: int, message: int, held: int, at: Spot) -> None:
        point = wintypes.POINT(*at)
        self._user.ScreenToClient(part, ctypes.byref(point))
        packed = ctypes.c_long((point.y & 0xFFFF) << 16 | point.x & 0xFFFF).value
        self._user.PostMessageW(part, message, held, packed)
