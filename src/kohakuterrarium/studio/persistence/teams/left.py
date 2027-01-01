"""What the page asks of every member that was removed on another machine, each in a file
of its own. That file changes no more, so its answers are kept in the session index."""

import sys
import threading
import time
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

from kohakuterrarium.studio.persistence.session_index import open_session_index
from kohakuterrarium.studio.persistence.session_index.store import SessionIndex
from kohakuterrarium.studio.persistence.teams.teams import Part
from kohakuterrarium.studio.persistence.viewer.paths import listing_folder
from kohakuterrarium.studio.persistence.viewer.views import read_view, read_views
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

Answer = dict[str, Any]

# What is asked each time that a session is shown; all of it is read at once.
_ALWAYS: dict[str, dict[str, Any]] = {
    "summary": {"agent": None},
    "subagent_usage": {"gone": True},
    "tree": {},
    "turns": {
        "agent": None,
        "from_turn": None,
        "to_turn": None,
        "limit": sys.maxsize,
        "offset": 0,
        "aggregate": True,
    },
}
# Another number has all of it read again, when a view tells something else than before.
_MADE = 1
# How many answers are written at once.
_TOGETHER = 50
# How long one search looks through those who were removed.
SEARCH_SECONDS = 4.0
# The page asks for several of these at the same time.
_reading = threading.Lock()


def views_of(
    parts: Sequence[Part], view: str, args: Mapping[str, Any]
) -> list[tuple[Part, Answer]]:
    """The ``view`` of each of the removed ``parts`` that can be read (blocking)."""
    found: list[tuple[Part, Answer]] = []
    if not parts:
        return found
    if _ALWAYS.get(view) == args:
        with _reading:
            return _kept_views(parts, view)
    for part in parts:
        try:
            found.append((part, read_view(part.path, view, dict(args))))
        except Exception as error:  # noqa: BLE001 - the others are shown without it
            _left_out(part, error)
    return found


def _kept_views(parts: Sequence[Part], view: str) -> list[tuple[Part, Answer]]:
    index = open_session_index(listing_folder(parts[0].path))
    found: list[tuple[Part, Answer]] = []
    new: dict[str, dict[str, Any]] = {}
    for part in parts:
        try:
            stamp, known = _stamp(part.path), index.known_views(part.path.name)
            if known is None or known["stamp"] != stamp or view not in known["views"]:
                views = read_views(part.path, _ALWAYS.items())
                known = {"stamp": stamp, "views": dict(zip(_ALWAYS, views))}
                new[part.path.name] = known
            found.append((part, known["views"][view]))
        except Exception as error:  # noqa: BLE001 - the others are shown without it
            _left_out(part, error)
        if len(new) >= _TOGETHER:
            index.keep_views(new)
            new = {}
    if new:
        index.keep_views(new)
    return found


def _left_out(part: Part, error: Exception) -> None:
    logger.info("A part is left out", path=str(part.path), error=str(error))


def _stamp(path: Path) -> list[Any]:
    at = path.stat()
    return [_MADE, at.st_mtime, at.st_size]


def search_order(parts: Sequence[Part], query: str) -> list[Part]:
    """The removed ``parts`` in the order to search them: those in which the words of
    ``query`` were said, or that may have them, then the others, each the newest first
    (blocking)."""
    if not parts:
        return []
    index = open_session_index(listing_folder(parts[0].path))
    said = index.said_with(query)
    first, others = [], []
    for part in reversed(parts):
        name = part.path.name
        is_first = name in said or not _words_are_known(index, name)
        (first if is_first else others).append(part)
    return [*first, *others]


def _words_are_known(index: SessionIndex, filename: str) -> bool:
    known, row = index.known_said(filename), index.stored_row(filename)
    now = [row.get("file_mtime"), row.get("file_size")] if row else None
    return known is not None and known["stamp"] == now


def until_searched() -> Callable[[], bool]:
    """Whether the time of one search is over."""
    end = time.monotonic() + SEARCH_SECONDS
    return lambda: time.monotonic() >= end


__all__ = ["search_order", "until_searched", "views_of"]
