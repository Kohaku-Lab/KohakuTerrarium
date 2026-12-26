"""The parsed content of a small settings file: kept until the file changes, and without
the single values that mean nothing."""

import errno
import os
import pickle
import time
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any, TypeVar

from kohakuterrarium.utils.file.atomic import (
    keep_damaged,
    read_all,
    read_json_to_change,
)
from kohakuterrarium.utils.file.look import stat_of
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

T = TypeVar("T")

# A file changed this recently may change again within one step of its clock.
_SETTLED_NS = 2_000_000_000
_NOTHING: Mapping[str, Any] = {}
# The refused values that the log has named: file, setting, value.
_told: set[tuple[Path, str, str]] = set()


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
        value = self._parse(read_all(path, encoding="utf-8"))
        self._last[str(path)] = content = pickle.dumps(value)
        settled = time.time_ns() - identity[-1] > _SETTLED_NS
        if settled and _identity(path, os.stat(path)) == identity:
            self._kept = (identity, content)
        return value

    def read_to_show(self, path: Path) -> Any:
        """:meth:`read`, or what ``path`` held last while another program holds it.
        Not for who writes the file back."""
        try:
            return self.read(path)
        except FileNotFoundError:
            raise
        except OSError:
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


def parse_known(
    path: Path,
    found: Any,
    parse: Callable[[Any], T],
    instead: Mapping[str, Any] = _NOTHING,
) -> T:
    """``found``, the content of ``path``, as ``parse`` gives it, without the entries
    that it refuses with a ``ValueError``; the log names each of them once.

    ``parse`` takes any part of the entries and judges each one by itself. ``instead``
    has what a refused entry counts as, by its key; any other counts as not set.
    """
    try:
        return parse(found)
    except ValueError as error:
        if not isinstance(found, dict):
            _tell(path, "", found, None, error)
            return parse(None)
    known = {}
    for key, value in found.items():
        try:
            parse({key: value})
        except ValueError as error:
            _tell(path, key, value, instead.get(key), error)
            if key in instead:
                known[key] = instead[key]
        else:
            known[key] = value
    return parse(known)


def _tell(path: Path, key: str, value: Any, taken: Any, error: ValueError) -> None:
    this = (path, key, repr(value))
    if this not in _told:
        _told.add(this)
        logger.warning(
            "A setting has a value that means nothing",
            path=str(path),
            setting=key,
            value=this[-1],
            counts_as="not set" if taken is None else taken,
            error=str(error),
        )


def read_known_to_change(
    path: Path, parse: Callable[[Any], T], instead: Mapping[str, Any] = _NOTHING
) -> T:
    """:func:`parse_known` of the JSON in ``path`` for who writes it back.

    What the file held is kept beside it unless all of it was taken. Raises ``OSError``
    when it cannot be read, so that it is not written over then.
    """
    found = read_json_to_change(path)
    try:
        return parse(found)
    except ValueError:
        keep_damaged(path, read_all(path))
        return parse_known(path, found, parse, instead)


__all__ = ["ParsedFile", "parse_known", "read_known_to_change"]
