"""The open conversations of one caller, kept so that a page is told only what changed.

All windows of a caller share a list. Requests that come together share a reading, and
one that names the ``mark`` of an earlier answer gets the rows that differ since.
"""

import asyncio
import math
import time
import uuid
from collections.abc import Awaitable, Callable, Hashable
from itertools import count
from typing import Any
from weakref import WeakKeyDictionary

from kohakuterrarium.utils.file.look import Look, one_look
from kohakuterrarium.utils.timing.found_at import Reading, found_at, reading

Row = dict[str, Any]

# Beyond this many ended rows an old mark gets the whole list again.
_MOST_GONE = 1000


def _still(row: Row | None) -> Row | None:
    """``row`` without the server's clock, which goes on while nothing happens."""
    turn = (row or {}).get("turn")
    if not turn:
        return row
    return {**row, "turn": {k: v for k, v in turn.items() if k != "now"}}


class OpenList:
    """Rows by id, each with the number of the change it came with."""

    def __init__(self) -> None:
        self._name = uuid.uuid4().hex[:8]
        self._rows: dict[str, Row] = {}
        self._number = 0
        self._changed: dict[str, int] = {}
        self._gone: dict[str, int] = {}
        # The oldest number that the ended rows are still known since.
        self._floor = 0
        self._readings = count(1)
        self._newest = 0
        self._read_at = float("-inf")
        # The moment whose state the rows have for certain.
        self._as_of = -math.inf
        # When a file that was refused for them is worth to be asked for again.
        self._again_at = math.inf
        self._now: asyncio.Task | None = None
        self._next: asyncio.Task | None = None

    @property
    def mark(self) -> str:
        """What stands for the list as it is now; another one once a row differs."""
        return f"{self._name}.{self._number}"

    @property
    def rows(self) -> list[Row]:
        """What was read last."""
        return list(self._rows.values())

    async def refresh(
        self, read: Callable[[], Awaitable[list[Row]]], *, within: float = 0.0
    ) -> None:
        """Bring the list up to what ``read`` gives, unless that was done ``within``
        so many seconds.

        A reading that began before the call may lack what the caller did, so callers
        wait for the next one, together. A reading of somebody else is told as what
        it is, see :func:`found_at`.
        """
        if time.monotonic() - self._read_at >= within:
            if self._next is None:
                self._next = asyncio.create_task(self._turn(read, self._now))
            await asyncio.shield(self._next)
        found_at(self._as_of, again_at=self._again_at)

    async def _turn(
        self, read: Callable[[], Awaitable[list[Row]]], before: asyncio.Task | None
    ) -> None:
        if before is not None and not before.done():
            await asyncio.wait([before])
        self._now, self._next = self._next, None
        began = self.begin()
        # What the caller saw of the disk may be older than this reading.
        with one_look(Look()), reading() as this:
            rows = await read()
        self.take(rows, began, this)

    def begin(self) -> int:
        """The number of a reading that begins now, for :meth:`take`."""
        return next(self._readings)

    def take(self, rows: list[Row], began: int, this: Reading | None = None) -> None:
        """Put in what reading ``began`` found; one overtaken by a later one is left."""
        if began < self._newest:
            return
        self._newest, self._read_at = began, time.monotonic()
        self._as_of = this.as_of if this else -math.inf
        self._again_at = this.again_at if this else math.inf
        fresh = {str(row["id"]): row for row in rows}
        differ = [
            key
            for key, row in fresh.items()
            if _still(self._rows.get(key)) != _still(row)
        ]
        gone = self._rows.keys() - fresh.keys()
        self._rows = fresh
        if not differ and not gone:
            return
        self._number += 1
        self._changed.update(dict.fromkeys(differ, self._number))
        for key in gone:
            del self._changed[key]
            self._gone[key] = self._number
        for key in differ:
            self._gone.pop(key, None)
        if len(self._gone) > _MOST_GONE:
            self._gone.clear()
            self._floor = self._number

    def _known(self, mark: str) -> int | None:
        """The number of ``mark``; None when nobody knows what changed since it."""
        name, _, number = mark.partition(".")
        if name != self._name or not number.isdecimal():
            return None
        return int(number) if self._floor <= int(number) <= self._number else None

    def is_behind(self, mark: str) -> bool:
        """Whether the list, as it was read last, has news for who has ``mark``."""
        return self._known(mark) not in (None, self._number)

    def since(self, mark: str) -> dict[str, Any]:
        """``{mark, whole, rows, gone}``: the rows that differ since ``mark`` and the ids
        of those that ended; all rows (``whole``) for a mark that is not known."""
        known = self._known(mark)
        after = 0 if known is None else known
        return {
            "mark": self.mark,
            "whole": known is None,
            "rows": [r for key, r in self._rows.items() if self._changed[key] > after],
            "gone": [
                key
                for key, at in self._gone.items()
                if known is not None and at > after
            ],
        }


_lists: "WeakKeyDictionary[Any, dict[Hashable, OpenList]]" = WeakKeyDictionary()


def open_list_of(service: Any, caller: Hashable) -> OpenList:
    """The one list of ``caller`` for the sessions of ``service``."""
    return _lists.setdefault(service, {}).setdefault(caller, OpenList())


__all__ = ["OpenList", "open_list_of"]
