"""Keys for the part of a window that listens, while another window has the keyboard."""

import ctypes
import time
from ctypes import wintypes

from kohakuterrarium.computer.windows.hand.entrance.keys import key_event

# The user typed this short a time ago: a key held for the creature could meet theirs.
TYPES_MS = 1000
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
_KEY_S, _CHOSEN_S, _AT_ONCE = 0.04, 0.6, 200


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

    def meets_user(self, window: int) -> int:
        """The front window when the user types in it and it shares its keys with this
        one, as two windows of one program do; or 0."""
        front = self._api.front()
        shares = front and self._thread(front) == self._thread(window)
        return front if shares and self._api.idle_ms() < TYPES_MS else 0

    def is_needed(self, window: int) -> bool:
        """Whether the part that listens loses the keys of the driver."""
        part = self._api.listens(self._with_keys(window))
        return self._api.class_of(part) == _FORGETS

    def press(self, window: int, held: list[str], key: str) -> bool:
        event = key_event(held, key)
        part = self._listener(window)
        if event is None or "win" in held or not part:
            return False
        number = event["windowsVirtualKeyCode"]
        if not held:
            self._tap(part, number)
            return True
        own, thread = self._kernel.GetCurrentThreadId(), self._thread(part)
        before = (ctypes.c_ubyte * 256)()
        if not self._user.AttachThreadInput(own, thread, True):
            return False
        try:
            self._user.GetKeyboardState(before)
            during = (ctypes.c_ubyte * 256)(*before)
            for name in held:
                for one in _HELD[name]:
                    during[one] = _PRESSED
            self._user.SetKeyboardState(during)
            self._tap(part, number, "alt" in held and "ctrl" not in held)
            self._user.SetKeyboardState(before)
        finally:
            self._user.AttachThreadInput(own, thread, False)
        return True

    def type(self, window: int, text: str, ms: float = 0) -> bool:
        part = self._listener(window)
        if not part:
            return False
        for number, sign in enumerate(text):
            if sign in _AS_KEYS:
                self.press(window, [], _AS_KEYS[sign])
            else:
                units = sign.encode("utf-16-le")
                for at in range(0, len(units), 2):
                    unit = int.from_bytes(units[at : at + 2], "little")
                    self._user.PostMessageW(part, _CHARACTER, unit, 1)
            if ms:
                time.sleep(ms / 1000)
            elif number % _AT_ONCE == _AT_ONCE - 1:
                # only so many can wait in the queue of a program
                self._took_it(part)
        self._took_it(part)
        return True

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
