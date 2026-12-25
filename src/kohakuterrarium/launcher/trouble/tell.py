"""Show a person why KT did not start: in the terminal, else in a message box."""

import ctypes
import os
import shutil
import stat
import subprocess
import sys

from kohakuterrarium.launcher.log import get_logger
from kohakuterrarium.launcher.splash.dpi import configure_process_dpi
from kohakuterrarium.launcher.terminal import in_terminal

TITLE = "KohakuTerrarium"

_MB_ICONERROR = 0x10
_MB_SETFOREGROUND = 0x10000

# how these programs end when the box was closed with its button or its cross
_CLOSED = (0, 1)

_ALERT = (
    "on run argv",
    "activate",
    "display alert (item 1 of argv) message (item 2 of argv) as critical",
    "end run",
)


def stderr_is_read() -> bool:
    """Whether stderr is a terminal, or a pipe or a file that somebody reads."""
    if in_terminal():
        return True
    if sys.stderr is None:
        return False
    try:
        mode = os.fstat(sys.stderr.fileno()).st_mode
    except (AttributeError, OSError, ValueError):
        return True
    return sys.stderr.isatty() or stat.S_ISFIFO(mode) or stat.S_ISREG(mode)


def _windows_box(text: str) -> None:
    configure_process_dpi()
    box = ctypes.WinDLL("user32").MessageBoxW
    box.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_uint]
    box(None, text, TITLE, _MB_ICONERROR | _MB_SETFOREGROUND)


def box_commands(text: str) -> list[list[str]]:
    """The programs that show ``text`` in a box on macOS or a Linux desktop, best first."""
    if sys.platform == "darwin":
        lines = [part for line in _ALERT for part in ("-e", line)]
        return [["/usr/bin/osascript", *lines, TITLE, text]]
    if not (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY")):
        return []
    known = (
        ["zenity", "--error", "--no-markup", f"--title={TITLE}", f"--text={text}"],
        ["kdialog", "--title", TITLE, "--error", text],
        ["xmessage", "-center", text],
    )
    return [command for command in known if shutil.which(command[0])]


def show_box(text: str) -> None:
    """A message box with ``text``; returns when the person closed it."""
    try:
        if sys.platform == "win32":
            _windows_box(text)
            return
        for command in box_commands(text):
            shown = subprocess.run(command, check=False, stdin=subprocess.DEVNULL)
            if shown.returncode in _CLOSED:
                return
    except OSError as e:
        get_logger().warning("launcher: no message box could be shown: %s", e)


def tell(sentence: str, reason: str = "", *, windowed: bool = False) -> None:
    """Say ``sentence``; a box, which has no log beside it, also gives the ``reason``.

    ``windowed`` is for a program that never has a terminal.
    """
    if sys.stderr is not None:
        print(sentence, file=sys.stderr)
    if windowed or not stderr_is_read():
        show_box("\n\n".join(part for part in (sentence, reason) if part))


__all__ = ["box_commands", "show_box", "stderr_is_read", "tell"]
