"""The pearls of all saved sessions, kept in the session index (blocking).

A session file is opened once per change of the file, and only to be read.
"""

import os
import time
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from kohakuterrarium.session.errors import SessionNotReadyError
from kohakuterrarium.session.machines.holder import MIRROR_FOLDER
from kohakuterrarium.session.pearls.shelf import pearls_of_file
from kohakuterrarium.studio.persistence.session_index.entry import _max_mtime_with_wal
from kohakuterrarium.studio.persistence.session_index.joined import JoinedIndex
from kohakuterrarium.studio.persistence.session_index.store import SessionIndex
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# Bump when the rows of ``pearls_of_file`` change.
ROWS_VERSION = 6
RETRY_SECONDS = 600


@dataclass(frozen=True)
class Shelf:
    """Pearl rows, the listing row of each session by name, and what is left to read.

    Of two copies of a pearl, that of the newest session comes first. ``unread``
    counts the sessions that did not fit into the time of this call, and those that
    somebody is just opening. ``places`` has the index and the file name of each session.
    """

    pearls: list[dict[str, Any]]
    sessions: dict[str, dict[str, Any]]
    unread: int
    places: dict[str, tuple[SessionIndex, str]]


def collect_pearls(joined: JoinedIndex, *, seconds: float) -> Shelf:
    """The pearls of every session ``joined`` lists, those changed last first.

    Session files never read go first, then those that changed, the most recent
    before the others, until ``seconds`` are over. At least one is read, so asking
    again always gets further.
    """
    placed = joined.placed(every_file=True)
    placed.sort(key=lambda one: one[1].get("last_active") or "", reverse=True)
    until = time.monotonic() + seconds
    folders: dict[int, _Files] = {}
    known: dict[int, dict[str, Any] | None] = {}
    due: list[tuple[int, SessionIndex, Path, list[Any]]] = []
    for at, (index, row) in enumerate(placed):
        if id(index) not in folders:
            folders[id(index)] = _Files(index.folders[0])
        path, stamp = folders[id(index)].found(row["filename"])
        known[at] = _of_this_version(index.known_pearls(row["filename"]))
        if not row.get("damage") and not _is_current(known[at], stamp):
            due.append((at, index, path, stamp))
    due.sort(key=lambda one: known[one[0]] is not None)
    unread = len(due)
    for number, (at, index, path, stamp) in enumerate(due):
        if number and time.monotonic() >= until:
            break
        with suppress(SessionNotReadyError):
            known[at] = _read(index, path, stamp, known[at]) or known[at]
            unread -= 1
    pearls: list[dict[str, Any]] = []
    sessions: dict[str, dict[str, Any]] = {}
    places: dict[str, tuple[SessionIndex, str]] = {}
    for at, (index, row) in enumerate(placed):
        if found := (known[at] or {}).get("pearls"):
            sessions[row["name"]] = row
            places[row["name"]] = (index, row["filename"])
            pearls += [{**pearl, "session": row["name"]} for pearl in found]
    pearls.sort(key=lambda pearl: pearl.get("made_at") or 0, reverse=True)
    return Shelf(pearls, sessions, unread, places)


def pearls_in(index: SessionIndex, row: dict[str, Any]) -> list[dict[str, Any]]:
    """The pearls of one listed session, read from its file if that changed."""
    path = index.path_of(row["filename"])
    stamp = _stamp(path)
    known = _of_this_version(index.known_pearls(row["filename"]))
    if not row.get("damage") and not _is_current(known, stamp):
        with suppress(SessionNotReadyError):
            known = _read(index, path, stamp, known) or known
    return (known or {}).get("pearls") or []


class _Files:
    """The files of a session folder as one listing has them, without a look at each."""

    def __init__(self, folder: Path) -> None:
        self._folder = folder
        # Here first, then the copies of the sessions of other machines.
        self._parts = [_listing(folder), _listing(folder / MIRROR_FOLDER)]

    def found(self, filename: str) -> tuple[Path, list[Any]]:
        """Where a file lies, and what tells whether it changed."""
        for part in self._parts:
            if (entry := part.get(filename)) is None:
                continue
            path = Path(entry.path)
            if filename + "-wal" in part:
                # It is open somewhere: the listing may be behind.
                return path, _stamp(path)
            try:
                stat = entry.stat()
            except OSError:
                break
            return path, [ROWS_VERSION, stat.st_mtime, stat.st_size]
        path = self._folder / filename
        return path, _stamp(path)


def _listing(folder: Path) -> dict[str, os.DirEntry]:
    try:
        with os.scandir(folder) as entries:
            return {entry.name: entry for entry in entries}
    except OSError:
        return {}


def _stamp(path: Path) -> list[Any]:
    try:
        size = path.stat().st_size
    except OSError:
        size = -1
    return [ROWS_VERSION, _max_mtime_with_wal(path), size]


def _of_this_version(known: dict[str, Any] | None) -> dict[str, Any] | None:
    """``known`` unless another KT version kept it, whose rows may lack fields."""
    return known if known and known["stamp"][0] == ROWS_VERSION else None


def _is_current(known: dict[str, Any] | None, stamp: list[Any]) -> bool:
    if known is None or known.get("stamp") != stamp:
        return False
    return time.time() < known.get("again_at", float("inf"))


def _read(
    index: SessionIndex, path: Path, stamp: list[Any], known: dict[str, Any] | None
) -> dict[str, Any] | None:
    """Read and keep the pearls of one file.

    An unreadable file keeps what is known of it and is tried again later. Raises
    :class:`SessionNotReadyError` for one that somebody is just opening.
    """
    record: dict[str, Any] = {"stamp": stamp}
    try:
        record["pearls"] = pearls_of_file(path)
    except SessionNotReadyError:
        raise
    except FileNotFoundError as exc:
        logger.debug("Pearls not read", path=str(path), error=str(exc))
        return None
    except Exception as exc:  # noqa: BLE001 - one session never hides the others
        logger.warning("Pearls not read", path=str(path), error=str(exc), exc_info=True)
        record["pearls"] = (known or {}).get("pearls") or []
        record["again_at"] = time.time() + RETRY_SECONDS
    index.keep_pearls(path.name, record)
    return record


__all__ = ["Shelf", "collect_pearls", "pearls_in"]
