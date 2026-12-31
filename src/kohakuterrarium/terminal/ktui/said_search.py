"""What was said in the saved sessions, looked for while the user types in a list of them."""

import asyncio
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass, replace
from pathlib import Path

from kohakuterrarium.studio.persistence.session_index.said.finding import (
    SaidPlaces,
    find_said,
)
from kohakuterrarium.terminal.ktui.format import said_line
from kohakuterrarium.terminal.ktui.palette.entry import Entry
from kohakuterrarium.terminal.ktui.palette.rank import found
from kohakuterrarium.terminal.ktui.words import say

# Who types a word is not between two of its letters for longer.
PAUSE_SECONDS = 0.15
PART_CELLS = 200


@dataclass(frozen=True)
class SavedEntry(Entry):
    """A saved session in a list; ``files`` names every file that the row stands for,
    ``here`` says that it works in the project of the folder ktui was started in."""

    files: tuple[str, ...] = ()
    pinned: bool = False
    here: bool = False

    @property
    def marks(self) -> str:
        """What the user marked it with, in words; "" for nothing."""
        words = (("pinned", self.pinned), ("archived", self.apart))
        return " · ".join(say(word) for word, on in words if on)

    def telling(self, about: str) -> "SavedEntry":
        """The row with ``about`` behind its marks."""
        return replace(self, about=" · ".join(filter(None, (self.marks, about))))


# Answers where some words were said, again and again until every session is read.
Look = Callable[[str], AsyncIterator[SaidPlaces]]


def said_in(folder: Path) -> Look:
    """What was said in the sessions in ``folder``."""

    async def look(query: str) -> AsyncIterator[SaidPlaces]:
        answers = find_said(folder, query)
        while (answer := await asyncio.to_thread(next, answers, None)) is not None:
            yield answer

    return look


class SaidSearch:
    """The ``rows`` of a list of sessions, and where what is typed was said, by ``look``.

    ``changed`` is called when :attr:`entries` or :attr:`still` says something new.
    """

    def __init__(self, look: Look, changed: Callable[[], None]) -> None:
        self.rows: list[SavedEntry] = []
        self._answers = look
        self._changed = changed
        self._query = ""
        self._found = SaidPlaces()
        self._task: asyncio.Task | None = None
        self._closed = False

    @property
    def still(self) -> str:
        """How many sessions are still being read, in words; "" for none."""
        left = self._found.unread
        if not left:
            return ""
        return say("reading what was said · sessions left: {n}", n=left)

    @property
    def entries(self) -> list[Entry]:
        """The rows; one on which the words typed cannot be read shows where they were said."""
        as_shown = (replace(row, words="") for row in self.rows)
        plain = {row.action for row in found(as_shown, self._query)}
        return [
            row if row.action in plain else self._with_part(row) for row in self.rows
        ]

    def _with_part(self, row: SavedEntry) -> SavedEntry:
        parts = [self._found.parts[f] for f in row.files if f in self._found.parts]
        if not parts:
            return row
        part = next(filter(None, parts), "")
        if about := said_line(part, PART_CELLS):
            row = row.telling(about)
        return replace(row, words=f"{row.words} {part} {self._query}")

    @property
    def last_row(self) -> list[Entry]:
        """The row under :attr:`entries` that says :attr:`still`; it chooses nothing."""
        if not self.still:
            return []
        return [Entry(name=self.still, tone="muted", words=self._query)]

    def typed(self, query: str) -> None:
        """Looks for ``query`` in place of what was typed before."""
        if self._closed:
            return
        self._stop()
        shown, self._found, self._query = self._found, SaidPlaces(), query
        if query.strip():
            self._task = asyncio.create_task(self._look(query))
        elif shown != self._found:
            self._changed()

    async def _look(self, query: str) -> None:
        await asyncio.sleep(PAUSE_SECONDS)
        before = None
        async for answer in self._answers(query):
            if answer != before:
                self._found = before = answer
                self._changed()

    def close(self) -> None:
        """The list is gone: looks for nothing more."""
        self._closed = True
        self._stop()

    def _stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            self._task = None
