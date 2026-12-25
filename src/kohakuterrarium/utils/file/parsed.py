"""The parsed content of a small settings file, kept until the file changes."""

import errno
import os
import pickle
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from kohakuterrarium.utils.file.atomic import open_to_read
from kohakuterrarium.utils.file.look import stat_of
from kohakuterrarium.utils.timing.found_at import found_at

# A file changed this recently may change again within one step of its clock.
_SETTLED_NS = 2_000_000_000


class ParsedFile:
    """Parse a text file again only when it is another file than last time."""

    def __init__(self, parse: Callable[[str], Any]) -> None:
        self._parse = parse
        self._kept: tuple[tuple, bytes] | None = None
        # What each path held when it was read or written last.
        self._last: dict[str, bytes] = {}

    def read(self, path: Path) -> Any:
        """What ``path`` holds, as a copy of the caller's own (blocking).

        Raises what opening or parsing the file raises; a failure is not kept.
        """
        found = stat_of(path)
        if found is None:
            self._last.pop(str(path), None)
            raise FileNotFoundError(errno.ENOENT, "No such file", str(path))
        identity = _identity(path, found)
        kept = self._kept
        if kept is not None and kept[0] == identity:
            return pickle.loads(kept[1])
        # The handle is released before parsing, so a Windows writer can replace it.
        with open_to_read(path, encoding="utf-8") as file:
            text = file.read()
        value = self._parse(text)
        self._last[str(path)] = content = pickle.dumps(value)
        settled = time.time_ns() - identity[-1] > _SETTLED_NS
        if settled and _identity(path, os.stat(path)) == identity:
            self._kept = (identity, content)
        return value

    def read_to_show(self, path: Path) -> Any:
        """:meth:`read`, or what ``path`` held last while another program holds it, which
        :func:`found_at` tells. Not for who writes the file back."""
        try:
            return self.read(path)
        except FileNotFoundError:
            raise
        except OSError:
            found_at()
            if (last := self._last.get(str(path))) is None:
                raise
            return pickle.loads(last)

    def wrote(self, path: Path, text: str) -> None:
        """This process has just made ``text`` the content of ``path``."""
        self._last[str(path)] = pickle.dumps(self._parse(text))


def _identity(path: Path, found: os.stat_result) -> tuple:
    return (
        str(path),
        found.st_dev,
        found.st_ino,
        found.st_size,
        found.st_ctime_ns,
        found.st_mtime_ns,
    )


__all__ = ["ParsedFile"]
