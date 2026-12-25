"""Whether a command names a place outside the folders it was given.

It keeps the question for what a command says openly; it does not confine the command.
"""

import re
from collections.abc import Iterable
from pathlib import Path

_PLACE = re.compile(
    r"""(?<![\w./\\:-])(?:[A-Za-z]:[\\/]|~|/(?=[A-Za-z]))[^\s"'`;|&<>(),]*"""
)
_UP = re.compile(r"""(?:^|[\s"'=/\\(])\.\.(?=[/\\\s"')]|$)""")
_HOME = re.compile(r"\$HOME|\$\{HOME|%\w*(PROFILE|APPDATA)%|\$env:|expanduser|\.home\(")
_INSTALLS = re.compile(
    r"\b(pip3?|npm|pnpm|yarn|uv|apt|apt-get|brew|winget|choco|conda|cargo|gem|kt)\s+"
    r"(install|add|i)\b"
)
_ENTERS = re.compile(r"""^\s*cd\s+("[^"]+"|'[^']+'|[^\s;&|]+)\s*(&&|;|\n)""")


def stays_in(command: str, at: Path, folders: Iterable[Path]) -> bool:
    """Whether ``command``, run in ``at``, works in ``folders`` only and installs nothing."""
    homes = [one.resolve() for one in folders]
    for number, home in enumerate(homes):
        for written in _ways_to_write(home):
            mark = f"@{number}@"
            command = re.sub(
                re.escape(written) + r"(?![\w.-])", mark, command, flags=re.IGNORECASE
            )
    if entered := _ENTERS.match(command):
        target = entered[1].strip("\"'")
        if known := re.match(r"@(\d+)@", target):
            at, target = homes[int(known[1])], "." + target[known.end() :]
        at, command = at / target, command[entered.end() :]
    if not any(at.resolve().is_relative_to(one) for one in homes):
        return False
    if any(one.search(command) for one in (_UP, _HOME, _INSTALLS)):
        return False
    return not any(map(_is_outside, _PLACE.findall(command)))


def _ways_to_write(folder: Path) -> list[str]:
    """``folder`` as Python, JSON, Windows and Git Bash write it, the longest first."""
    plain, posix = str(folder), folder.as_posix()
    ways = {plain, posix, plain.replace("\\", "\\\\")}
    if folder.drive:
        ways.add(f"/{folder.drive[0]}{posix[2:]}")
    return sorted(ways, key=len, reverse=True)


def _is_outside(place: str) -> bool:
    if not place.startswith("/"):
        return True
    top = place.split("/")[1]
    return top != "dev" and (len(top) == 1 or Path("/", top).exists())


__all__ = ["stays_in"]
