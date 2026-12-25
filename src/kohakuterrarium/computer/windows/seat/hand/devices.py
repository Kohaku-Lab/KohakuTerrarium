"""Mouse and keyboard input into the session this process runs in."""

import ctypes
import time
from collections.abc import Callable
from ctypes import wintypes

from kohakuterrarium.computer.windows.seat.hand.letters import Letters, Stroke

_MOUSE, _KEYBOARD = 0, 1
_MOVE, _ABSOLUTE, _WHEEL, _TILT = 0x1, 0x8000, 0x800, 0x1000
_BUTTONS = {"left": (0x2, 0x4), "right": (0x8, 0x10), "middle": (0x20, 0x40)}
_EXTENDED, _UP, _UNICODE, _BY_PLACE = 0x1, 0x2, 0x4, 0x8
_NOTCH = 120
_FULL = 65535
_TO_SCAN_CODE = 4
KEY_GAP_S = 0.012
# Between the keys of a text; those held for one, as Shift, are read a moment later.
STROKE_GAP_S, HELD_GAP_S = 0.004, 0.01
# Windows names the place of another key for print screen.
_PLACES = {0x2C: 0x37}
# Apart from the number pad, which has the same places: page up to down, insert, delete,
# print screen, the Windows and the menu key, the right Alt.
_APART = frozenset({*range(0x21, 0x29), 0x2C, 0x2D, 0x2E, 0x5B, 0x5C, 0x5D, 0xA5})
_SET_FRONT_WAIT = 0x2001
_MAY_ASK_ALL = 0x400
NOT_LISTENING = (
    "the window in front takes no keys: it does not respond, or it runs as "
    "administrator; click another window first"
)

KEYS = {
    **{"ctrl": 0xA2, "control": 0xA2, "shift": 0xA0, "alt": 0xA4, "option": 0xA4},
    **{"win": 0x5B, "super": 0x5B, "meta": 0x5B, "cmd": 0x5B, "menu": 0x5D},
    **{"enter": 0x0D, "return": 0x0D, "esc": 0x1B, "escape": 0x1B, "tab": 0x09},
    **{"space": 0x20, "backspace": 0x08, "delete": 0x2E, "del": 0x2E},
    **{"insert": 0x2D, "home": 0x24, "end": 0x23, "capslock": 0x14},
    **{"pageup": 0x21, "page_up": 0x21, "pagedown": 0x22, "page_down": 0x22},
    **{"left": 0x25, "up": 0x26, "right": 0x27, "down": 0x28},
    **{"arrowleft": 0x25, "arrowup": 0x26, "arrowright": 0x27, "arrowdown": 0x28},
    **{"printscreen": 0x2C, "plus": 0xBB, "minus": 0xBD},
    **{f"f{number}": 0x6F + number for number in range(1, 25)},
}


class _MouseInput(ctypes.Structure):
    _fields_ = [
        *(("dx", wintypes.LONG), ("dy", wintypes.LONG), ("data", wintypes.DWORD)),
        *(("flags", wintypes.DWORD), ("time", wintypes.DWORD)),
        ("extra", ctypes.c_size_t),
    ]


class _KeyInput(ctypes.Structure):
    _fields_ = [
        *(("key", wintypes.WORD), ("scan", wintypes.WORD), ("flags", wintypes.DWORD)),
        *(("time", wintypes.DWORD), ("extra", ctypes.c_size_t)),
    ]


class _Either(ctypes.Union):
    _fields_ = [("mouse", _MouseInput), ("keyboard", _KeyInput)]


class _Input(ctypes.Structure):
    _fields_ = [("kind", wintypes.DWORD), ("what", _Either)]


class DeviceError(Exception):
    """Input that Windows did not take; the text says why."""


class Devices:
    """The mouse and the keyboard of this session."""

    def __init__(self) -> None:
        user = ctypes.WinDLL("user32", use_last_error=True)
        user.GetForegroundWindow.restype = wintypes.HWND
        user.GetShellWindow.restype = wintypes.HWND
        user.SetForegroundWindow.argtypes = [wintypes.HWND]
        user.GetWindowThreadProcessId.argtypes = [
            *(wintypes.HWND, ctypes.POINTER(wintypes.DWORD))
        ]
        self._user = user
        self._stepped_aside = False
        self.letters = Letters()
        self._kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        self._kernel.OpenProcess.restype = wintypes.HANDLE
        self._kernel.CloseHandle.argtypes = [wintypes.HANDLE]

    @property
    def size(self) -> tuple[int, int]:
        return self._user.GetSystemMetrics(0), self._user.GetSystemMetrics(1)

    def position(self) -> tuple[int, int]:
        at = wintypes.POINT()
        self._user.GetCursorPos(ctypes.byref(at))
        return at.x, at.y

    def let_windows_come_forward(self) -> bool:
        """Let a program that is started here open in front, for as long as this
        session is signed in; Windows else keeps it behind the window in use."""
        # Windows takes the call only from whoever gave the last input
        self._mouse(0)
        return bool(self._user.SystemParametersInfoW(_SET_FRONT_WAIT, 0, None, 0))

    def move(self, x: float, y: float) -> None:
        width, height = self.size
        across = round(x * _FULL / max(1, width - 1))
        down = round(y * _FULL / max(1, height - 1))
        self._mouse(_MOVE | _ABSOLUTE, across, down)

    def button(self, name: str, down: bool) -> None:
        if down:
            self._mouse(_BUTTONS[name][0])
        else:
            self._release(lambda: self._mouse(_BUTTONS[name][1]))

    def wheel(self, notches: int, sideways: bool = False) -> None:
        """Positive is up, or right when ``sideways``."""
        amount = (notches * _NOTCH) & 0xFFFFFFFF
        self._mouse(_TILT if sideways else _WHEEL, data=amount)

    def key(self, code: int, down: bool, gap: float = KEY_GAP_S) -> None:
        """Press or release a key by its place, which games read too."""
        if down:
            self._check_front()
        place = _PLACES.get(code) or self._user.MapVirtualKeyW(code, _TO_SCAN_CODE)
        flags = _BY_PLACE if place & 0xFF else 0
        flags |= _EXTENDED if place & 0xFF00 or code in _APART else 0
        if down:
            self._keyboard(code, place & 0xFF, flags, gap)
        else:
            self._release(lambda: self._keyboard(code, place & 0xFF, flags | _UP, gap))

    def stroke(self, one: Stroke) -> None:
        """Press and release a key together with those that are held for it."""
        held: list[int] = []
        try:
            for code in one.held:
                held.append(code)
                self.key(code, True, HELD_GAP_S)
            self._check_front()
            flags = _BY_PLACE | (_EXTENDED if one.place & 0xFF00 else 0)
            place = one.place & 0xFF
            self._keyboard(one.code, place, flags, STROKE_GAP_S)
            self._release(
                lambda: self._keyboard(one.code, place, flags | _UP, STROKE_GAP_S)
            )
        finally:
            for code in reversed(held):
                self.key(code, False, HELD_GAP_S)

    def character(self, char: str) -> None:
        """Give the program in front a character without a key."""
        self._check_front()
        units = char.encode("utf-16-le")
        codes = [
            int.from_bytes(units[at : at + 2], "little")
            for at in range(0, len(units), 2)
        ]
        for up in (0, _UP):
            for code in codes:
                self._keyboard(0, code, _UNICODE | up)

    def code_of(self, name: str) -> int:
        """The key called ``name``, 0 when there is none."""
        if known := KEYS.get(name.lower()):
            return known
        if len(name) != 1:
            return 0
        found = self._user.VkKeyScanW(ord(name.lower()))
        return 0 if found & 0xFFFF == 0xFFFF else found & 0xFF

    def _release(self, send: Callable[[], None]) -> None:
        """Let go, with the bare desktop in front when the window there takes no input:
        Windows drops the release then without a word, and the key stays pressed."""
        for _ in range(2):
            if not self._front_listens():
                self._user.SetForegroundWindow(self._user.GetShellWindow())
                self._stepped_aside = True
            send()
            if self._front_listens():
                return

    def _check_front(self) -> None:
        """Refuse a key that would be lost, or that would reach the desktop although it
        was meant for the window that takes none."""
        if self._user.GetForegroundWindow() != self._user.GetShellWindow():
            self._stepped_aside = False
        if self._stepped_aside or not self._front_listens():
            raise DeviceError(NOT_LISTENING)

    def _front_listens(self) -> bool:
        """Whether the window in front belongs to a program this one may send input to."""
        if not (window := self._user.GetForegroundWindow()):
            return True
        process = wintypes.DWORD()
        self._user.GetWindowThreadProcessId(window, ctypes.byref(process))
        handle = self._kernel.OpenProcess(_MAY_ASK_ALL, False, process.value)
        if handle:
            self._kernel.CloseHandle(handle)
        return bool(handle)

    def _mouse(self, flags: int, dx: int = 0, dy: int = 0, data: int = 0) -> None:
        self._send(_Input(_MOUSE, _Either(mouse=_MouseInput(dx, dy, data, flags))))

    def _keyboard(self, code: int, scan: int, flags: int, gap: float = 0) -> None:
        self._send(_Input(_KEYBOARD, _Either(keyboard=_KeyInput(code, scan, flags))))
        time.sleep(gap)

    def _send(self, what: _Input) -> None:
        sent = self._user.SendInput(1, ctypes.byref(what), ctypes.sizeof(_Input))
        if sent != 1:
            raise DeviceError(
                f"Windows did not take the input ({ctypes.get_last_error()})"
            )
