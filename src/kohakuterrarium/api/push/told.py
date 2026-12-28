"""What the devices of an account were told, kept over a restart of KT."""

import uuid
from collections.abc import Iterable, Mapping
from contextlib import suppress
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from kohakuterrarium.api.push.items import Item
from kohakuterrarium.api.remote_access.shared_file import SharedFile
from kohakuterrarium.hosting.records import write_json
from kohakuterrarium.utils.file.lock import FileLock, FileLockBusy
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


@dataclass
class Known:
    """An item that was seen, ``since`` when, and what became of it.

    ``told`` are the devices that were sent it, ``seen`` those whose page was open in
    front. ``over``: nobody is told of it any more.
    """

    item: Item
    since: float
    told: list[str] = field(default_factory=list)
    seen: list[str] = field(default_factory=list)
    over: bool = False


@dataclass(frozen=True)
class Kept:
    """What the server ``by`` looks after, by id, and when each session was asked for
    something."""

    by: str
    known: dict[str, Known] = field(default_factory=dict)
    asked: dict[str, str] = field(default_factory=dict)


def latest(tables: Iterable[Mapping[str, str]]) -> dict[str, str]:
    """Of each session the newest time in any of the ``tables``."""
    found: dict[str, str] = {}
    for table in tables:
        for row, at in table.items():
            found[row] = max(at, found.get(row, ""))
    return found


def _parse(by: str, content: dict[str, Any]) -> Kept:
    known = {}
    for row in content.get("known", ()):
        lists = {key: tuple(row["item"].get(key, ())) for key in ("names", "place")}
        item = Item(**{**row["item"], **lists})
        known[item.id] = Known(**{**row, "item": item})
    return Kept(by, known, dict(content.get("asked", {})))


class Told:
    """The files of one account: each server writes one of its own, ``id``, and locks it
    as long as it runs. Methods block.
    """

    def __init__(self, folder: Path) -> None:
        self.id = uuid.uuid4().hex[:16]
        self._folder = folder
        self._path = folder / f"{self.id}.json"
        self._lock = FileLock(self._path.with_suffix(".lock"))
        self._written: dict[str, Any] | None = None
        self._read: dict[Path, tuple[SharedFile, Kept]] = {}
        # The files of servers that ended, until this one has written what was in them.
        self._left: dict[Path, FileLock] = {}

    def look(self) -> tuple[list[Kept], list[Kept]]:
        """What the other servers that run look after, and what those that ended left.

        What was left belongs to the caller, and is deleted with the next :meth:`save`.
        """
        self._lock.acquire()
        running, left = [], []
        for path in sorted(self._folder.glob("*.json")):
            if path == self._path or path in self._left:
                continue
            lock = FileLock(path.with_suffix(".lock"))
            try:
                lock.acquire()
            except FileLockBusy:
                running.append(self._kept(path))
                continue
            left.append(self._kept(path))
            self._left[path] = lock
        return running, left

    def _kept(self, path: Path) -> Kept:
        file, kept = self._read.get(path) or (SharedFile(path), Kept(path.stem))
        try:
            content = file.news()
            if content is not None:
                kept = _parse(path.stem, content)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            logger.warning("What devices were told is not known", error=str(exc))
        self._read[path] = file, kept
        return kept

    def save(self, known: dict[str, Known], asked: dict[str, str]) -> None:
        """Write the file, if it is this one's: not after :meth:`forget`."""
        if not self._lock.held:
            return
        content = {"known": [asdict(one) for one in known.values()], "asked": asked}
        if content != self._written:
            write_json(self._path, content)
            self._written = content
        for path, lock in self._left.items():
            self._read.pop(path, None)
            _delete(path, lock)
        self._left = {}

    def forget(self) -> None:
        """Keep nothing any more."""
        _delete(self._path, self._lock)
        self._written = None

    def close(self) -> None:
        """Leave the file to the next server."""
        for lock in (self._lock, *self._left.values()):
            lock.release()
        self._left = {}


def _delete(path: Path, lock: FileLock) -> None:
    # The lock last: who gets it finds nothing to take over.
    path.unlink(missing_ok=True)
    lock.release()
    with suppress(OSError):
        lock.path.unlink()


__all__ = ["Kept", "Known", "Told", "latest"]
