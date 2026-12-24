"""What WSL adds for a distribution outside of it: a start menu entry, a terminal profile."""

import os
from collections.abc import Iterator
from contextlib import suppress
from pathlib import Path

try:
    import winreg
except ImportError:  # not Windows
    winreg = None

LIST = r"Software\Microsoft\Windows\CurrentVersion\Lxss"
PROGRAMS = "Microsoft/Windows/Start Menu/Programs"
ENTRIES = ("ShortcutPath", "TerminalProfilePath")


def hide(name: str) -> None:
    """Delete them for the distribution ``name``, which is not for the user to open."""
    for known in distributions():
        if known.get("DistributionName") == name:
            for entry in ENTRIES:
                if path := known.get(entry):
                    with suppress(OSError):
                        Path(path).unlink()
    if roaming := os.environ.get("APPDATA"):
        # made for its programs; only an empty folder goes
        with suppress(OSError):
            Path(roaming, PROGRAMS, name).rmdir()


def distributions() -> Iterator[dict[str, object]]:
    """What Windows has written down about each distribution of this user."""
    if winreg is None:
        return
    try:
        listed = winreg.OpenKey(winreg.HKEY_CURRENT_USER, LIST)
    except FileNotFoundError:  # WSL was never used by this user
        return
    with listed:
        for number in range(winreg.QueryInfoKey(listed)[0]):
            with winreg.OpenKey(listed, winreg.EnumKey(listed, number)) as one:
                values = range(winreg.QueryInfoKey(one)[1])
                yield {
                    name: value
                    for name, value, _ in (winreg.EnumValue(one, n) for n in values)
                }
