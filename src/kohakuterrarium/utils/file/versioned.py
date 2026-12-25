"""The part of a session file's name that says its format."""

import re
from pathlib import Path

_VERSION_RE = re.compile(r"(?:(?<=\.kohakutr)|(?<=\.kt))[.-]v([0-9]+)\Z", re.IGNORECASE)


def lasting_path(path: str | Path) -> str:
    """The path that stays the same for a session when its format changes.

    There need not be a file of that name; ``current_file`` finds the real one.
    """
    return _VERSION_RE.sub("", str(path))


def version_in_name(path: str | Path) -> int:
    """The number a session file carries in its name, 0 for one without."""
    match = _VERSION_RE.search(str(path))
    return int(match[1]) if match else 0


__all__ = ["lasting_path", "version_in_name"]
