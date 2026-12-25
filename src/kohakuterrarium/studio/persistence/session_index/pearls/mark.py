"""Whether the pearls of the sessions in a folder are others than before (blocking)."""

import json
import threading
import time
from collections.abc import Collection
from typing import Any
from weakref import WeakKeyDictionary

from kohakuterrarium.studio.persistence.session_index.pearls.collect import pearls_in
from kohakuterrarium.studio.persistence.session_index.store import SessionIndex

# So often every file is looked at, whatever the index tells.
WHOLE_SECONDS = 60.0
# Fields of a row that change with its file, and those that a list of pearls shows.
_OF_FILE = ("file_mtime", "file_size")
_SHOWN = ("name", "title", "summary", "pwd")


class _Mark:
    """The mark of one folder and what it was made of.

    A file is looked at when its row changed, and once more after that: the row can be
    there before the file has it on disk.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._revision: int | None = None
        self._whole_at = float("-inf")
        # Filename -> what its row said, and a number for its pearls (0: none).
        self._rows: dict[str, tuple[tuple[Any, ...], int]] = {}
        self._once_more: set[str] = set()
        self._value = 0

    def look(
        self, index: SessionIndex, written: Collection[str], seconds: float
    ) -> int:
        with self._lock:
            until = time.monotonic() + seconds
            whole = time.monotonic() - self._whole_at >= WHOLE_SECONDS
            revision = index.revision
            due = self._once_more | set(written)
            if not whole and not due and revision == self._revision:
                return self._value
            rows, changed, left = {}, set(written), False
            for row in index.matching(every_file=True):
                name = row["filename"]
                said = tuple(row.get(field) for field in (*_OF_FILE, *_SHOWN))
                before = self._rows.get(name)
                is_new = before is None or before[0] != said
                if is_new or whole or name in due:
                    if time.monotonic() >= until:
                        left = True
                        rows |= {} if before is None else {name: ((), before[1])}
                        continue
                    found = pearls_in(index, row)
                    number = _number_of(found, said[len(_OF_FILE) :]) if found else 0
                    before = said, number
                    changed |= {name} if is_new else set()
                rows[name] = before
            self._rows, self._once_more = rows, changed & rows.keys()
            self._revision = None if left else revision
            if whole and not left:
                self._whole_at = time.monotonic()
            told = sorted(
                (name, number) for name, (_, number) in rows.items() if number
            )
            self._value = hash(tuple(told))
            return self._value


def _number_of(pearls: list[dict[str, Any]], shown: tuple[Any, ...]) -> int:
    """The same for pearls just read from a file and for those the index keeps."""
    return hash(json.dumps([pearls, shown], sort_keys=True, default=str))


_marks: "WeakKeyDictionary[SessionIndex, _Mark]" = WeakKeyDictionary()
_marks_lock = threading.Lock()


def mark_of_pearls(
    index: SessionIndex, written: Collection[str], seconds: float
) -> int:
    """Another number once a pearl of a listed session, or its session's name, changed.

    ``written`` are the names of files whose changes no row tells: copies of what runs
    on other machines. Looking ends after about ``seconds`` and goes on the next time.
    """
    with _marks_lock:
        mark = _marks.setdefault(index, _Mark())
    return mark.look(index, written, seconds)


__all__ = ["mark_of_pearls"]
