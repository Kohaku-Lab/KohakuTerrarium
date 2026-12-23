"""The parsed content of a small settings file, kept until the file changes."""

import os
import pickle
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

# A file changed this recently may change again within one step of its clock.
_SETTLED_NS = 2_000_000_000


class ParsedFile:
    """Parse a text file again only when it is another file than last time."""

    def __init__(self, parse: Callable[[str], Any]) -> None:
        self._parse = parse
        self._kept: tuple[tuple, bytes] | None = None

    def read(self, path: Path) -> Any:
        """What ``path`` holds, as a copy of the caller's own (blocking).

        Raises what opening or parsing the file raises; a failure is not kept.
        """
        identity = _identity(path)
        kept = self._kept
        if kept is not None and kept[0] == identity:
            return pickle.loads(kept[1])
        # The handle is released before parsing, so a Windows writer can replace it.
        value = self._parse(path.read_text(encoding="utf-8"))
        settled = time.time_ns() - identity[-1] > _SETTLED_NS
        if settled and _identity(path) == identity:
            self._kept = (identity, pickle.dumps(value))
        return value


def _identity(path: Path) -> tuple:
    found = os.stat(path)
    return (
        str(path),
        found.st_dev,
        found.st_ino,
        found.st_size,
        found.st_ctime_ns,
        found.st_mtime_ns,
    )


__all__ = ["ParsedFile"]
