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
_GET_OF = {_SET_MODE: _GET_MODE, _SET_OPEN: _GET_OPEN}
# The own letters of a language, and letters of full width.
_NOT_PLAIN = 0x1 | 0x8
_IF_NOT_HUNG, _ANSWER_MS = 0x2, 500
# Languages whose keyboards belong to an input method: Chinese, Japanese, Korean.
_COMPOSED = {0x04, 0x11, 0x12}
_CHANGE_LAYOUT = 0x50
_CHANGED_S, _ASK_EVERY_S = 0.5, 0.005
# A program takes keys from its queue later than it hears of the change back.
_KEYS_TAKEN_S = 0.3
# An input method says that it has switched a little before it has.
_SWITCHED_S = 0.1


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
    in front can be taken out of their way.

    One that composes and cannot make way would take the keys of a text: none go then,
    and it is set to plain letters, as a Japanese one composes characters too.
    ``is_slow`` when it leaves them alone but looks at each one, so that a program that
    reads the keys by itself sees Shift too late.
    """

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
        user.PostMessageW.argtypes = [
            *(wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
        ]
        user.SendMessageTimeoutW.argtypes = [
            *(wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM),
            *(wintypes.UINT, wintypes.UINT, ctypes.c_void_p),
        ]
        self._front, self._by_key = 0, True
        self._layouts: dict[int, int] = {}
        self._modes: dict[int, list[tuple[int, int]]] = {}
        self.is_slow = False

    def __enter__(self) -> "Letters":
        self._front, self._layouts, self._modes = 0, {}, {}
        self.is_slow = False
        return self

    def __exit__(self, *_exc) -> None:
        if self._layouts or self._modes:
            time.sleep(_KEYS_TAKEN_S)
        for window, layout in self._layouts.items():
            self._change(window, layout)
        for method, settings in self._modes.items():
            self._switch(method, settings)

    def stroke(self, char: str) -> Stroke | None:
        """The key for ``char``; ``None`` when there is no single one, in a field for
        text, or when an input method would take it."""
        front = self._user.GetForegroundWindow() or 0
        if front != self._front:
            self._front = front
            self._by_key = not self._fields.takes_text() and self._leaves_keys(front)
        if not self._by_key or ord(char) > 0xFFFF:
            return None
        layout = self._layout(self._focus(front))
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

    def make_plain(self) -> None:
        """Take the input method of the window in front out of the way of single keys."""
        window = self._focus(self._user.GetForegroundWindow() or 0)
        if not self._has_plain_layout(window):
            self._to_letters(window)

    def _leaves_keys(self, front: int) -> bool:
        """Whether the program gets the keys as they are."""
        window = self._focus(front)
        if self._has_plain_layout(window):
            return True
        if self._method.ImmGetDefaultIMEWnd(window) in self._modes:
            return False
        leaves = not self._composes(window)
        self._to_letters(window)
        self.is_slow = self.is_slow or leaves
        return leaves

    def _has_plain_layout(self, window: int) -> bool:
        """Whether no input method belongs to its keyboard, now or until the end."""
        layout = self._layout(window)
        if layout & 0xFF not in _COMPOSED:
            return True
        if window not in self._layouts and (plain := self._plain_layout()):
            self._layouts[window] = layout
            if self._change(window, plain):
                return True
        return False

    def _plain_layout(self) -> int:
        """A keyboard of this account without an input method, 0 when it has none."""
        there = (wintypes.HKL * self._user.GetKeyboardLayoutList(0, None))()
        self._user.GetKeyboardLayoutList(len(there), there)
        own = (one for one in there if one and one & 0xFF not in _COMPOSED)
        return next(own, 0)

    def _change(self, window: int, layout: int) -> bool:
        """Ask the program for another layout, which it takes when it comes to it."""
        self._user.PostMessageW(window, _CHANGE_LAYOUT, 0, layout)
        until = time.monotonic() + _CHANGED_S
        while self._layout(window) != layout:
            if time.monotonic() > until:
                return False
            time.sleep(_ASK_EVERY_S)
        return True

    def _composes(self, window: int) -> bool:
        """Whether its input method makes something else of letters, or does not tell."""
        method = self._method.ImmGetDefaultIMEWnd(window)
        if not method:
            return False
        opened, mode = self._ask(method, _GET_OPEN), self._ask(method, _GET_MODE)
        return opened is None or mode is None or bool(opened and mode & _NOT_PLAIN)

    def _to_letters(self, window: int) -> None:
        method = self._method.ImmGetDefaultIMEWnd(window)
        if not method or not self._composes(window):
            return
        opened, mode = self._ask(method, _GET_OPEN), self._ask(method, _GET_MODE)
        if opened is None or mode is None:
            return
        self._modes.setdefault(method, [(_SET_OPEN, opened)])
        if not self._switch(method, [(_SET_OPEN, 0)]):
            self._modes[method].append((_SET_MODE, mode))
            self._switch(method, [(_SET_MODE, mode & ~_NOT_PLAIN)])

    def _switch(self, method: int, settings: list[tuple[int, int]]) -> bool:
        """Change an input method, and wait until it has."""
        for what, value in settings:
            self._ask(method, what, value)
        time.sleep(_SWITCHED_S)
        return all(
            self._ask(method, _GET_OF[what]) == value for what, value in settings
        )

    def _layout(self, window: int) -> int:
        return self._user.GetKeyboardLayout(self._thread(window)) or 0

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
