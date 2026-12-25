"""Keys for the part of a window that listens, while another window has the keyboard."""

import ctypes
import time
from collections.abc import Callable
from ctypes import wintypes

from kohakuterrarium.computer.windows.hand.entrance.keys import key_event
from kohakuterrarium.computer.windows.seat.hand.letters import Letters, Stroke

_DOWN, _UP, _CHARACTER = 0x100, 0x101, 0x102
_DOWN_WITH_ALT, _UP_WITH_ALT, _ALT_IS_HELD = 0x104, 0x105, 0x20000000
_RELEASED, _EXTENDED = 0xC0000000, 0x01000000
# For each held key the number both sides share, and that of the left one.
_HELD = {"shift": (0x10, 0xA0), "ctrl": (0x11, 0xA2), "alt": (0x12, 0xA4)}
_PRESSED = 0x80
# page up to down arrow, insert and delete, beside those of the number block
_BESIDE = {*range(0x21, 0x29), 0x2D, 0x2E}
_AS_KEYS = {"\n": "return", "\t": "tab"}
# The part of newer programs of Windows that takes nothing while its window is not
# the chosen one.
_FORGETS = "Windows.UI.Input.InputSite.WindowClass"
# A menu of such a program: the window below it gets the keys meanwhile.
_MENU = "Xaml_WindowedPopupClass"
_NOTHING, _IF_NOT_HUNG, _ANSWER_MS = 0x0, 0x2, 3000
_KEY_S, _CHOSEN_S, _AT_ONCE = 0.04, 0.6, 50
_TURNS, _SETTLED_S = 3, 0.12
# The number both sides of a held key share, by that of the side.
_BOTH_SIDES = {0xA0: 0x10, 0xA2: 0x11, 0xA5: 0x12}
# What a program takes from its queue for one character: down, the character and up,
# each of which it may look at once before. Then it still has to do the last one.
_LOOKS, _DONE_S = 6, 0.02
# So long a busy program may leave everything without an answer.
_BUSY_S = 10.0


class Keyboard:
    """Sends keys to a window; ``False`` when it cannot get this one."""

    def __init__(self, api) -> None:
        self._api = api
        user = self._user = ctypes.WinDLL("user32")
        self._kernel = ctypes.WinDLL("kernel32")
        message = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, ctypes.c_long]
        user.PostMessageW.argtypes = message
        user.SendMessageTimeoutW.argtypes = [
            *(*message, wintypes.UINT, wintypes.UINT),
            ctypes.c_void_p,
        ]
        user.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.c_void_p]
        self._letters = Letters()

    def shared_with(self, window: int) -> int:
        """The front window when it shares its keys with this one, as two windows of one
        program do; or 0."""
        front = self._api.front()
        shares = front and self._thread(front) == self._thread(window)
        return front if shares else 0

    def turn_to(self, window: int) -> bool:
        """Make it the window its program works in, as Windows does before a click of
        the user; ``False`` when it does not stay so."""
        for _ in range(_TURNS):
            if self._api.listens(window):
                return True
            self._listener(window)
            # a program that comes to the front by it is sent back, and has to turn anew
            time.sleep(_SETTLED_S)
        return bool(self._api.listens(window))

    def press(self, window: int, held: list[str], key: str) -> bool:
        event = key_event(held, key)
        part = self._listener(window)
        if event is None or "win" in held or not part:
            return False
        number = event["windowsVirtualKeyCode"]
        if not held:
            self._tap(part, number)
            return True
        numbers = [one for name in held for one in _HELD[name]]
        with_alt = "alt" in held and "ctrl" not in held
        return self._holding(
            part, numbers, lambda: self._tap(part, number, with_alt=with_alt)
        )

    def _holding(self, part: int, numbers: list[int], tap: Callable[[], None]) -> bool:
        """Do ``tap`` while the program believes that these keys are held."""
        own, thread = self._kernel.GetCurrentThreadId(), self._thread(part)
        before = (ctypes.c_ubyte * 256)()
        if not self._user.AttachThreadInput(own, thread, True):
            return False
        try:
            self._user.GetKeyboardState(before)
            during = (ctypes.c_ubyte * 256)(*before)
            for one in numbers:
                during[one] = _PRESSED
            self._user.SetKeyboardState(during)
            tap()
            self._user.SetKeyboardState(before)
        finally:
            self._user.AttachThreadInput(own, thread, False)
        return True

    def type(self, window: int, text: str, ms: float = 0) -> bool:
        """Type with keys, and what has no key as a character without one.

        An input method makes no words of keys that are sent to a window.
        """
        part = self._listener(window)
        if not part:
            return False
        waiting, before = 0, None
        for sign in text:
            stroke = None if sign in _AS_KEYS else self._letters.stroke_in(part, sign)
            # a character would overtake keys, and keys meet what the next one holds
            alone = sign in _AS_KEYS or bool(stroke and stroke.held)
            kind = alone or stroke is None
            if ms or alone or kind != before or waiting == _AT_ONCE:
                waiting = self._took_all(part, waiting)
            before = kind
            if sign in _AS_KEYS:
                self.press(window, [], _AS_KEYS[sign])
                part = self._listener(window) or part
            elif stroke is not None and not stroke.held:
                self._post(part, stroke.code, stroke.place)
                waiting += 1
            elif stroke is None or not self._stroke_holding(part, stroke):
                self._send(part, sign)
                waiting += 1
            time.sleep(ms / 1000)
        self._took_all(part, waiting)
        return True

    def _stroke_holding(self, part: int, stroke: Stroke) -> bool:
        def tap() -> None:
            self._post(part, stroke.code, stroke.place)
            self._took_all(part, 1)

        numbers = [one for key in stroke.held for one in (key, _BOTH_SIDES[key])]
        return self._holding(part, numbers, tap)

    def _send(self, part: int, sign: str) -> None:
        """Give the program a character without a key."""
        units = sign.encode("utf-16-le")
        for at in range(0, len(units), 2):
            unit = int.from_bytes(units[at : at + 2], "little")
            self._user.PostMessageW(part, _CHARACTER, unit, 1)

    def _post(self, part: int, number: int, place: int) -> None:
        """Press and release a key without waiting for the program."""
        about = 1 | (place & 0xFF) << 16
        self._user.PostMessageW(part, _DOWN, number, about)
        about_it = ctypes.c_long(about | _RELEASED).value
        self._user.PostMessageW(part, _UP, number, about_it)

    def _took_all(self, part: int, characters: int) -> int:
        """Wait until the program took this many characters; how many are left, none.

        It answers between two of the things that wait for it.
        """
        until, left = time.monotonic() + _BUSY_S, characters * _LOOKS
        while left and time.monotonic() < until:
            if self._took_it(part):
                left -= 1
                until = time.monotonic() + _BUSY_S
        if characters:
            time.sleep(_DONE_S)
            self._took_it(part)
        return 0

    def _tap(self, part: int, number: int, with_alt: bool = False) -> None:
        """Press and release, and wait until the program has seen both."""
        about = 1 | self._user.MapVirtualKeyW(number, 0) << 16
        about |= _EXTENDED if number in _BESIDE else 0
        about |= _ALT_IS_HELD if with_alt else 0
        down, up = (_DOWN_WITH_ALT, _UP_WITH_ALT) if with_alt else (_DOWN, _UP)
        for message, more in ((down, 0), (up, _RELEASED)):
            about_it = ctypes.c_long(about | more).value
            self._user.PostMessageW(part, message, number, about_it)
            time.sleep(_KEY_S)
            self._took_it(part)

    def _with_keys(self, window: int) -> int:
        is_menu = self._api.class_of(window) == _MENU
        return self._api.main_of(window) if is_menu else window

    def _listener(self, window: int) -> int:
        window = self._with_keys(window)
        part = self._api.listens(window)
        # one of the same program in front would lose the keyboard by it
        if not part and self._thread(self._api.front()) != self._thread(window):
            self._api.let_listen(window, window)
            until = time.monotonic() + _CHOSEN_S
            while not (part := self._api.listens(window)):
                if time.monotonic() > until:
                    break
                time.sleep(_KEY_S)
        if (
            part
            and self._api.class_of(part) == _FORGETS
            and not self._api.is_chosen(window)
        ):
            self._api.let_listen(window, part)
        return part if part and self._took_it(part) else 0

    def _took_it(self, part: int) -> bool:
        """Whether the program came to look at what it was sent."""
        return bool(
            self._user.SendMessageTimeoutW(
                *(part, _NOTHING, 0, 0, _IF_NOT_HUNG, _ANSWER_MS, None)
            )
        )

    def _thread(self, window: int) -> int:
        return self._user.GetWindowThreadProcessId(window, None)
