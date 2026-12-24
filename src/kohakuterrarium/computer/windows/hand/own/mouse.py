"""Clicks and drags told to a window, while the pointer stays with the user."""

import ctypes
import time
from ctypes import wintypes

_MOVE = 0x200
# Down and up of a button, and what says that it is held.
_BUTTONS = {
    "left": (0x201, 0x202, 0x1),
    "right": (0x204, 0x205, 0x2),
    "middle": (0x207, 0x208, 0x10),
}
_BETWEEN_S = 0.05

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
