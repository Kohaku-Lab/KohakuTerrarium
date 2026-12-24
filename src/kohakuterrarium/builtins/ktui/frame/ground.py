"""What the terminal says of itself: whether its background is light, and how wide it draws a
line character.

The page of every theme is drawn on that background, so the theme ``auto`` follows it. The
terminal is asked once per process, before the UI takes it.
"""

import os
import re
import select
import sys
import time

try:
    import termios
    import tty
except ImportError:  # Windows, whose terminals start dark
    termios = tty = None

AUTO = "auto"
DARK, LIGHT = "kohaku-dark", "kohaku-light"
# a line character and where the cursor is behind it; OSC 11 asks for the background; DA1 is
# answered by every terminal, also one without OSC 11
_ASK = "\r─\x1b[6n\r\x1b[K\x1b]11;?\x1b\\\x1b[c".encode()
_BEHIND = re.compile(rb"\x1b\[\d+;(\d+)R")
_COLOUR = re.compile(rb"\x1b\]11;rgba?:([0-9a-f]+)/([0-9a-f]+)/([0-9a-f]+)", re.I)
_COLOUR_REPLY = re.compile(rb"\x1b\]11;[^\x07\x1b]*(?:\x07|\x1b\\)")
_LAST = re.compile(rb"\x1b\[\?[\d;]*c")
_REPLIES = re.compile(rb"\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\x1b\[[\d;?]*[A-Za-z~]")
_WAIT_S = 1.0
# terminals that would print the question
_MUTE = ("", "dumb", "linux")

_known: dict[str, bool] = {}


def ask() -> str:
    """Asks the terminal; returns what the user typed meanwhile."""
    if "light" in _known:
        return ""
    answer = b""
    if termios and os.environ.get("TERM", "") not in _MUTE:
        # the first stdout: what is printed from here on goes to the Logs tab
        source, target = sys.stdin, sys.__stdout__
        if target and source.isatty() and target.isatty():
            answer = _answer(source.fileno(), target.fileno())
    light = _light(answer)
    _known["light"] = _light_by_env() if light is None else light
    behind = _BEHIND.search(answer)
    _known["wide"] = bool(behind) and behind[1] == b"3"
    typed = _REPLIES.sub(b"", answer).decode("utf-8", "ignore")
    return "".join(c if c.isprintable() else " " for c in typed).strip()


def resolved(theme: str) -> str:
    """``theme``, or for ``auto`` the one for this terminal."""
    if theme != AUTO:
        return theme
    return LIGHT if _known.get("light") else DARK


def draws_lines_wide() -> bool:
    """Whether ``─`` takes two columns here, where every page counts one."""
    return _known.get("wide", False)


def _answer(source: int, target: int) -> bytes:
    got = b""
    try:
        before = termios.tcgetattr(source)
    except termios.error:
        return got
    try:
        tty.setcbreak(source, termios.TCSANOW)
        os.write(target, _ASK)
        until = time.monotonic() + _WAIT_S
        while not _complete(got):
            left = until - time.monotonic()
            if left <= 0 or not select.select([source], [], [], left)[0]:
                break
            more = os.read(source, 1024)
            if not more:
                break
            got += more
    except (OSError, termios.error):
        return got
    finally:
        termios.tcsetattr(source, termios.TCSANOW, before)
    return got


def _complete(got: bytes) -> bool:
    """Whether nothing more comes. GNU screen answers by itself, before the terminal around it
    has said its background."""
    if not _LAST.search(got):
        return False
    return "STY" not in os.environ or bool(_COLOUR_REPLY.search(got))


def _light(answer: bytes) -> bool | None:
    found = _COLOUR.search(answer)
    if not found:
        return None
    red, green, blue = (int(p, 16) / (16 ** len(p) - 1) for p in found.groups())
    return 0.299 * red + 0.587 * green + 0.114 * blue > 0.5


def _light_by_env() -> bool:
    """``COLORFGBG`` is ``text;background`` in the 16 colours (Konsole, rxvt)."""
    return os.environ.get("COLORFGBG", "").rpartition(";")[2] in ("7", "15")


__all__ = ["AUTO", "ask", "draws_lines_wide", "resolved"]
