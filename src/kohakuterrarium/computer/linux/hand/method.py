"""The input method of a desktop, which makes words of its language out of letters."""

import subprocess
import time

from Xlib import X

ANSWER_S, ASK_EVERY_S = 2.0, 0.02
# A program hears of its keys later than they are pressed.
TAKEN_S = 0.15
ACTIVE = "2"
LETTERS = "xkb:"
# The programs that ask fcitx, of its newer and its older kind.
FCITX = ("fcitx5-remote", "fcitx-remote")


class InputMethod:
    """While it is entered, the input method leaves the keys to the program.

    It can be entered again inside, and comes back at the last exit.
    """

    def __init__(self, display) -> None:
        self._display = display
        self._back: list[str] = []
        self._entered = 0

    def __enter__(self) -> "InputMethod":
        self._entered += 1
        if self._entered > 1:
            return self
        if self._runs("fcitx"):
            self._leave_fcitx()
        elif self._runs("ibus"):
            self._leave_ibus()
        return self

    def __exit__(self, *_exc) -> None:
        self._entered -= 1
        if self._back and not self._entered:
            time.sleep(TAKEN_S)
            _said(*self._back)
            self._back = []

    def _runs(self, name: str) -> bool:
        atom = self._display.intern_atom(f"@server={name}")
        return self._display.get_selection_owner(atom) != X.NONE

    def _leave_fcitx(self) -> None:
        for remote in FCITX:
            if _said(remote) != ACTIVE:
                continue
            _said(remote, "-c")
            self._back = [remote, "-o"]
            until = time.monotonic() + ANSWER_S
            while _said(remote) == ACTIVE and time.monotonic() < until:
                time.sleep(ASK_EVERY_S)
            return

    def _leave_ibus(self) -> None:
        engine = _said("ibus", "engine")
        if not engine or engine.startswith(LETTERS):
            return
        if plain := self._plain_engine():
            _said("ibus", "engine", plain)
            self._back = ["ibus", "engine", engine]

    def _plain_engine(self) -> str:
        """The engine of ibus that gives the letters of the keyboard as it is set."""
        atom = self._display.intern_atom("_XKB_RULES_NAMES")
        found = self._display.screen().root.get_full_property(atom, X.AnyPropertyType)
        parts = found.value if found is not None else b""
        parts = parts.decode() if isinstance(parts, bytes) else parts
        layout = (parts.split("\0") + [""] * 3)[2].split(",")[0] or "us"
        names = [word for word in _said("ibus", "list-engine").split() if ":" in word]
        ours = [name for name in names if name.startswith(f"{LETTERS}{layout}:")]
        return min(ours, key=len, default="")


def _said(*command: str) -> str:
    """What a program answers, nothing when it is not there or does not answer."""
    try:
        done = subprocess.run(command, capture_output=True, timeout=ANSWER_S)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return done.stdout.decode("utf-8", "replace").strip()
