"""The keys that give a character in the window in front.

Some programs, Blender and games among them, read the keys themselves and never see a
character that comes without one. A field for text takes it better as text.
"""

import ctypes
import time
from ctypes import wintypes
from typing import NamedTuple

from kohakuterrarium.computer.windows.seat.hand.fields import Fields

_SHIFT, _CTRL, _ALT = 1, 2, 4
_SHIFT_KEY, _CTRL_KEY, _RIGHT_ALT_KEY = 0xA0, 0xA2, 0xA5
# What the state of the keyboard says of them: the number both sides share, and the side.
_STATE_OF = {_SHIFT: (0x10, 0xA0), _CTRL: (0x11, 0xA2), _ALT: (0x12, 0xA5)}
_CAPS_LOCK, _PRESSED, _ON = 0x14, 0x80, 0x01
_TO_SCAN_CODE, _LEAVE_STATE = 4, 0x4

_ASK_METHOD = 0x283
_GET_MODE, _SET_MODE, _GET_OPEN, _SET_OPEN = 0x1, 0x2, 0x5, 0x6
# The own letters of a language, and letters of full width.
_NOT_PLAIN = 0x1 | 0x8
_IF_NOT_HUNG, _ANSWER_MS = 0x2, 500
# A program takes keys from its queue later than it hears of the input method.
_KEYS_TAKEN_S = 0.15


class Stroke(NamedTuple):
    """One key by its place, and the keys that are held with it."""

    code: int
    place: int
    held: tuple[int, ...]


class _Focus(ctypes.Structure):
    _fields_ = [
        *(("size", wintypes.DWORD), ("flags", wintypes.DWORD)),
        *((name, wintypes.HWND) for name in ("active", "focus", "capture")),
        *((name, wintypes.HWND) for name in ("menu", "moving", "caret")),
        ("box", wintypes.RECT),
    ]


class Letters:
    """Which characters go as keys. While it is entered, the input method of the window
    in front can be told to leave keys alone."""

    def __init__(self, fields: Fields | None = None) -> None:
        self._fields = fields or Fields()
        user = self._user = ctypes.WinDLL("user32")
        self._method = ctypes.WinDLL("imm32")
        self._method.ImmGetDefaultIMEWnd.argtypes = [wintypes.HWND]
        self._method.ImmGetDefaultIMEWnd.restype = wintypes.HWND
        user.GetForegroundWindow.restype = wintypes.HWND
        user.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.c_void_p]
        user.GetKeyboardLayout.restype = wintypes.HKL
        user.VkKeyScanExW.argtypes = [wintypes.WCHAR, wintypes.HKL]
        user.VkKeyScanExW.restype = ctypes.c_short
        user.MapVirtualKeyExW.argtypes = [wintypes.UINT, wintypes.UINT, wintypes.HKL]
        user.ToUnicodeEx.argtypes = [
            *(wintypes.UINT, wintypes.UINT, ctypes.c_char_p, wintypes.LPWSTR),
            *(ctypes.c_int, wintypes.UINT, wintypes.HKL),
        ]
        user.SendMessageTimeoutW.argtypes = [
            *(wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM),
            *(wintypes.UINT, wintypes.UINT, ctypes.c_void_p),
        ]
        self._front, self._by_key = 0, True
        self._before: dict[int, list[tuple[int, int]]] = {}

    def __enter__(self) -> "Letters":
        self._front, self._before = 0, {}
        return self

    def __exit__(self, *_exc) -> None:
        if self._before:
            time.sleep(_KEYS_TAKEN_S)
        for method, settings in self._before.items():
            for setting in settings:
                self._ask(method, *setting)

    def stroke(self, char: str) -> Stroke | None:
        """The key for ``char``; ``None`` when there is no single one, or in a field for
        text."""
        front = self._user.GetForegroundWindow() or 0
        if front != self._front:
            self._front = front
            self._by_key = not self._fields.takes_text() and self.make_plain()
        if not self._by_key or ord(char) > 0xFFFF:
            return None
        layout = self._user.GetKeyboardLayout(self._thread(self._focus(front)))
        return self._found(char, layout)

    def stroke_in(self, window: int, char: str) -> Stroke | None:
        """The key for ``char`` on the keyboard of a window that need not be in front."""
        if ord(char) > 0xFFFF:
            return None
        return self._found(char, self._user.GetKeyboardLayout(self._thread(window)))

    def moved_on(self) -> None:
        """Another part of the window may have the keyboard now."""
        self._front = 0

    def _found(self, char: str, layout: int) -> Stroke | None:
        found = self._user.VkKeyScanExW(char, layout)
        code, held = found & 0xFF, found >> 8 & 0xFF
        if found == -1 or held & ~_SHIFT not in (0, _CTRL | _ALT):
            return None
        place = self._user.MapVirtualKeyExW(code, _TO_SCAN_CODE, layout)
        # with caps lock on, a letter needs the other of the two
        for way in (held, held ^ _SHIFT):
            if place and self._gives(code, place, way, layout) == char:
                keys = [_SHIFT_KEY] if way & _SHIFT else []
                keys += [_CTRL_KEY, _RIGHT_ALT_KEY] if way & _ALT else []
                return Stroke(code, place, tuple(keys))
        return None

    def _gives(self, code: int, place: int, held: int, layout: int) -> str:
        """The character of a key, nothing for one that waits for the next key."""
        state = bytearray(256)
        for one, numbers in _STATE_OF.items():
            for number in numbers:
                state[number] = _PRESSED if held & one else 0
        state[_CAPS_LOCK] = self._user.GetKeyState(_CAPS_LOCK) & _ON
        out = ctypes.create_unicode_buffer(8)
        count = self._user.ToUnicodeEx(
            code, place, bytes(state), out, len(out), _LEAVE_STATE, layout
        )
        return out[0] if count == 1 else ""

    def make_plain(self) -> bool:
        """Set the input method of the window in front to plain letters, until the end.

        ``False`` when it does not do so, or does not say.
        """
        front = self._user.GetForegroundWindow() or 0
        method = self._method.ImmGetDefaultIMEWnd(self._focus(front)) if front else 0
        if not method:
            return True
        opened, mode = self._ask(method, _GET_OPEN), self._ask(method, _GET_MODE)
        if opened is None or mode is None:
            return False
        if not opened or not mode & _NOT_PLAIN:
            return True
        self._before.setdefault(method, [(_SET_OPEN, opened), (_SET_MODE, mode)])
        self._ask(method, _SET_MODE, mode & ~_NOT_PLAIN)
        if (self._ask(method, _GET_MODE) or 0) & _NOT_PLAIN:
            self._ask(method, _SET_OPEN, 0)
            return self._ask(method, _GET_OPEN) == 0
        return True

    def _ask(self, method: int, what: int, value: int = 0) -> int | None:
        answer = ctypes.c_size_t()
        done = self._user.SendMessageTimeoutW(
            *(method, _ASK_METHOD, what, value),
            *(_IF_NOT_HUNG, _ANSWER_MS, ctypes.byref(answer)),
        )
        return answer.value if done else None

    def _focus(self, front: int) -> int:
        about = _Focus(size=ctypes.sizeof(_Focus))
        self._user.GetGUIThreadInfo(self._thread(front), ctypes.byref(about))
        return about.focus or front

    def _thread(self, window: int) -> int:
        return self._user.GetWindowThreadProcessId(window, None)
