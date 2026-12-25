"""Mouse and keyboard of one X screen, moved through the XTEST extension."""

import threading
import time
from collections.abc import Iterable

from Xlib import X
from Xlib.ext import xtest

from kohakuterrarium.computer.linux.hand import keys

BUTTONS = {"left": 1, "middle": 2, "right": 3}
WHEEL_UP, WHEEL_DOWN, WHEEL_LEFT, WHEEL_RIGHT = 4, 5, 6, 7
MOVE_STEP_S = 0.008
KEY_GAP_S = 0.012
SHIFT = "shift"


class HandError(Exception):
    """Something the screen cannot do; the text says what."""


class Hands:
    """What is pressed now, and the ways to press, move and type."""

    def __init__(self, display, stop: threading.Event) -> None:
        self._display = display
        self._stop = stop
        self._root = display.screen().root
        self._held_keys: list[int] = []
        self._held_buttons: list[int] = []
        self._spare: int | None = None
        # when the next key or button may come after the last key
        self._next_at = 0.0

    def position(self) -> tuple[int, int]:
        at = self._root.query_pointer()
        return at.root_x, at.root_y

    def move(self, x: float, y: float) -> None:
        self._fake(X.MotionNotify, x=round(x), y=round(y))

    def glide(self, path: list[tuple[float, float]], ms: float) -> None:
        """Move through every point of ``path`` at one speed, ``ms`` in all."""
        legs = list(zip(path, path[1:]))
        lengths = [
            max(1e-6, ((b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2) ** 0.5) for a, b in legs
        ]
        whole = sum(lengths) or 1.0
        for (a, b), length in zip(legs, lengths):
            count = max(2, int(ms * length / whole / (MOVE_STEP_S * 1000)))
            for i in range(1, count + 1):
                self._go_on()
                part = i / count
                self.move(a[0] + (b[0] - a[0]) * part, a[1] + (b[1] - a[1]) * part)
                time.sleep(MOVE_STEP_S)

    def button_down(self, name: str) -> None:
        number = BUTTONS[name]
        self._fake(X.ButtonPress, number)
        self._held_buttons.append(number)

    def button_up(self, name: str) -> None:
        number = BUTTONS[name]
        self._fake(X.ButtonRelease, number)
        if number in self._held_buttons:
            self._held_buttons.remove(number)

    def turn_wheel(self, dx: int, dy: int) -> None:
        """Notches right and down; negative ones left and up."""
        for amount, back, on in (
            (dy, WHEEL_UP, WHEEL_DOWN),
            (dx, WHEEL_LEFT, WHEEL_RIGHT),
        ):
            for _ in range(abs(amount)):
                self._go_on()
                number = back if amount < 0 else on
                self._fake(X.ButtonPress, number)
                self._fake(X.ButtonRelease, number)
                time.sleep(0.02)

    def keys_down(self, names: Iterable[str]) -> None:
        for name in names:
            code = self._keycode(name)
            self._fake(X.KeyPress, code)
            self._held_keys.append(code)
            self._next_at = time.monotonic() + KEY_GAP_S

    def keys_up(self, names: Iterable[str]) -> None:
        for name in reversed(list(names)):
            code = self._keycode(name)
            self._fake(X.KeyRelease, code)
            if code in self._held_keys:
                self._held_keys.remove(code)
            self._next_at = time.monotonic() + KEY_GAP_S

    @property
    def holds_keys(self) -> bool:
        return bool(self._held_keys)

    def type_text(self, text: str, gap_ms: float) -> None:
        """Type ``text``; characters the keyboard lacks borrow a spare key."""
        for char in text.replace("\r\n", "\n"):
            self._go_on()
            if char == "\n":
                self._tap(self._keycode("enter"), False)
            else:
                self._type_char(char)
            time.sleep(gap_ms / 1000)

    def let_go(self) -> None:
        """Release every key and button that is still held."""
        while self._held_buttons:
            self._fake(X.ButtonRelease, self._held_buttons.pop())
        while self._held_keys:
            self._fake(X.KeyRelease, self._held_keys.pop())

    def let_all_go(self) -> None:
        """Release what is pressed on the screen, whoever pressed it."""
        self.let_go()
        pressed = self._root.query_pointer().mask
        for number in BUTTONS.values():
            if pressed & (X.Button1Mask << (number - 1)):
                self._fake(X.ButtonRelease, number)
        for place, bits in enumerate(self._display.query_keymap()):
            for bit in range(8):
                if bits & (1 << bit):
                    self._fake(X.KeyRelease, place * 8 + bit)

    def _go_on(self) -> None:
        if self._stop.is_set():
            raise HandError("stopped")

    def _type_char(self, char: str) -> None:
        sym = keys.char_keysym(char)
        for code, index in self._display.keysym_to_keycodes(sym):
            if index in (0, 1):
                self._tap(code, index == 1)
                return
        self._tap(self._borrow_key(sym), False)

    def _borrow_key(self, sym: int) -> int:
        if self._spare is None:
            self._spare = self._find_spare()
        self._display.change_keyboard_mapping(self._spare, [(sym, sym)])
        self._display.sync()
        # programs read the new mapping when they get its notice
        time.sleep(0.03)
        return self._spare

    def _find_spare(self) -> int:
        info = self._display.display.info
        first, last = info.min_keycode, info.max_keycode
        rows = self._display.get_keyboard_mapping(first, last - first + 1)
        for offset in range(len(rows) - 1, -1, -1):
            if not any(rows[offset]):
                return first + offset
        raise HandError("the keyboard has no spare key for this character")

    def _tap(self, code: int, shifted: bool) -> None:
        shift = self._keycode(SHIFT) if shifted else 0
        if shift:
            self._fake(X.KeyPress, shift)
        self._fake(X.KeyPress, code)
        self._fake(X.KeyRelease, code)
        if shift:
            self._fake(X.KeyRelease, shift)

    def _keycode(self, name: str) -> int:
        sym = keys.keysym(name)
        code = self._display.keysym_to_keycode(sym) if sym else 0
        if not code:
            raise HandError(f"there is no key {name!r}")
        return code

    def _fake(self, kind: int, detail: int = 0, **where: int) -> None:
        time.sleep(max(0.0, self._next_at - time.monotonic()))
        xtest.fake_input(self._display, kind, detail, **where)
        self._display.sync()
