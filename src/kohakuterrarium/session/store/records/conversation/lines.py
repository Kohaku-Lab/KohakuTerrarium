"""What became of a conversation, row by row (blocking I/O).

A row ``l:<agent>:<number>`` in the ``messages`` table is one of a creature, and
``s:<job>:<number>`` one of a sub-agent. It says how the conversation goes on from an
earlier row: of which ranges of its messages and which new ones it is made. No
row is ever changed, so every conversation that ever was is there: before a compaction,
before an edit, and on each branch.
"""

import threading
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from typing import Any

from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.core.conversation.sent_prompt import SENT_KEY
from kohakuterrarium.core.conversation.slips import loaded_messages
from kohakuterrarium.session.vault.io import key_text, scan_keys
from kohakuterrarium.session.store.records.conversation.key_order import (
    keep_message_order,
    message_in_order,
)
from kohakuterrarium.session.store.records.conversation.place import (
    BLOCK,
    is_told_whole,
    placed,
    told,
)

logger = get_logger(__name__)

PREFIX = "l:"
# Rows of sub-agents.
RUN_PREFIX = "s:"
# What stands in a row that was taken away.
EMPTIED = b""
# The number of the row that says behind which one the rows do not count yet.
_UNTIL = 0

# A range of the messages of the row before, or a new message.
Piece = tuple[int, int] | dict[str, Any]


class LineLostError(ValueError):
    """A row that a conversation is made of is missing or damaged."""


@dataclass(frozen=True, slots=True)
class LineRow:
    """One step of a conversation.

    ``of`` is the number of the row it goes on from, 0 for none. The first row of a
    sub-agent may have a ``beginning`` instead: a creature, the number of a row of it, and
    how many messages that has. ``path`` is the turn it
    stands in with the ones before it. What the log has up
    to the event ``after`` is in the conversation, but for the ends of calls that it still
    waits for. ``upto`` is the newest event it can know of, where that is another one.
    """

    of: int
    pieces: list[Piece]
    path: list[list[int]]
    after: int
    compact: dict[str, Any]
    cutoff: int = 0
    sent: dict[str, Any] | None = None
    sent_at: float | None = None
    upto: int = 0
    beginning: tuple[str, int, int] | None = None

    def as_row(self) -> dict[str, Any]:
        """The row as :meth:`Lines.heads` gives it."""
        pieces: list[Any] = []
        sent, sent_at = self.sent, self.sent_at
        for one in self.pieces:
            if not isinstance(one, dict):
                pieces.append(list(one))
                continue
            metadata = one.get("metadata") or {}
            if isinstance(metadata.get(SENT_KEY), dict):
                metadata = dict(metadata)
                told = dict(metadata.pop(SENT_KEY))
                sent_at = told.pop("at", None) if sent_at is None else sent_at
                sent = told if sent is None else sent
                one = {**one, "metadata": metadata}
            pieces.append(keep_message_order(one))
        row = {
            "of": self.of,
            "pieces": pieces,
            "path": self.path,
            "after": self.after,
            "compact": self.compact,
        }
        if self.cutoff:
            row["cutoff"] = self.cutoff
        if sent is not None:
            row["sent"] = sent
        if sent_at is not None:
            row["sent_at"] = sent_at
        if self.upto > self.after:
            row["upto"] = self.upto
        if self.beginning is not None:
            row["from"] = list(self.beginning)
        return row


@dataclass(slots=True)
class SavedLine:
    """A conversation as the row ``number`` left it.

    ``lost`` is how many messages of a creature it began with are not there any more.
    """

    number: int
    row: dict[str, Any]
    messages: list[dict] = field(default_factory=list)
    lost: int = 0

    @property
    def path(self) -> dict[int, int]:
        return {turn: branch for turn, branch in self.row["path"]}


def begins_anew(pieces: Iterable[Any], known: int) -> bool:
    """Whether so few of ``known`` messages stay that a row holds all of its own.

    Who reads it needs no row before it, so a session that was compacted often opens
    as fast as another one.
    """
    kept = sum(last - first for first, last in filter(_is_range, pieces))
    return 2 * kept < known


def _is_range(piece: Any) -> bool:
    return isinstance(piece, (tuple, list))


def known_until(row: dict[str, Any]) -> int:
    """The newest event that a stored ``row`` can know of."""
    return row.get("upto", row["after"])


def _number(key: str) -> int:
    number = key.rpartition(":")[2]
    return int(number) if number.isdigit() else 0


class Lines:
    """The rows of all conversations of one session file.

    A row that was taken away stands empty in the table, and its number is not used again.
    Rows between :meth:`begin` and :meth:`finish` may be committed one after the other:
    none of them counts for a reader before the last is there. The rows of a creature
    have one writer at a time: where it is attached, the thread of its store.
    """

    _prefix = PREFIX

    def __init__(self, table: Any) -> None:
        self._table = table
        # The numbers of the newest row, and of the newest that says something.
        self._ends: dict[str, tuple[int, int]] = {}
        # Held to look at them or change them, never while the file is read or written.
        self._lock = threading.Lock()
        self._changes = 0
        # The row that was written last, by which the next one tells its place.
        self._before: dict[str, tuple[int, dict[str, Any]]] = {}
        # The last row that counts of those that are being written here.
        self._until: dict[str, int] = {}

    def _key(self, agent: str, number: int) -> str:
        return f"{self._prefix}{agent}:{number:08d}"

    def _changed(self, agent: str, end: tuple[int, int] | None = None) -> None:
        with self._lock:
            self._changes += 1
            if end is None:
                self._before.pop(agent, None)
                self._ends.pop(agent, None)
            else:
                self._ends[agent] = end

    def forget(self) -> None:
        """Look into the file again before the next row."""
        with self._lock:
            self._changes += 1
            self._ends.clear()
            self._before.clear()

    def last(self, agent: str) -> int:
        """The number of the newest row of ``agent``, 0 without one."""
        return self._end(agent)[1]

    def _end(self, agent: str) -> tuple[int, int]:
        with self._lock:
            known, seen = self._ends.get(agent), self._changes
        if known is None:
            newest = max(self._every(agent), default=0)
            known = newest, next(self.heads(agent), (0, None))[0]
            with self._lock:
                # Another thread may have written a row meanwhile.
                if seen == self._changes:
                    self._ends[agent] = known
        return known

    def _every(self, agent: str) -> Iterator[int]:
        """The numbers of all rows in the table, in their order."""
        prefix = f"{self._prefix}{agent}:"
        for key in map(key_text, scan_keys(self._table, prefix)):
            if key.rpartition(":")[0] + ":" == prefix:
                yield _number(key)

    def _numbers(self, agent: str) -> list[int]:
        """The numbers of the rows that count, in their order."""
        numbers = list(self._every(agent))
        if _UNTIL in numbers:
            (mark,) = self._rows(agent, [_UNTIL])
            if isinstance(mark, dict):
                numbers = [one for one in numbers if one <= mark["until"]]
        return [one for one in numbers if one != _UNTIL]

    def agents(self) -> list[str]:
        """The creatures that have rows."""
        prefix = self._prefix
        keys = map(key_text, scan_keys(self._table, prefix))
        names = dict.fromkeys(key[len(prefix) :].rpartition(":")[0] for key in keys)
        return [name for name in names if self.last(name)]

    def add(self, agent: str, row: LineRow) -> int:
        """Write ``row`` behind the others and return its number."""
        number = self._end(agent)[0] + 1
        self._write(agent, number, row.as_row())
        self._changed(agent, (number, self._until.get(agent, number)))
        return number

    def begin(self, agent: str) -> None:
        """Let no row that follows count before :meth:`finish`.

        Those of an earlier beginning that was not finished are taken away.
        """
        until = self.last(agent)
        self.empty(agent, [one for one in self._every(agent) if one > until])
        self._put({self._key(agent, _UNTIL): {"until": until}})
        self._changed(agent)
        self._until[agent] = until

    def finish(self, agent: str) -> None:
        """Let the rows since :meth:`begin` count; in one commit with the last of them."""
        self._put({self._key(agent, _UNTIL): EMPTIED})
        self._until.pop(agent, None)
        self._changed(agent)

    def empty(self, agent: str, numbers: Iterable[int]) -> None:
        """Take the rows ``numbers`` away; the others do not go on from them."""
        if rows := {self._key(agent, number): EMPTIED for number in numbers}:
            self._put(rows)
            self._changed(agent)

    def copy(self, agent: str, number: int, row: dict[str, Any]) -> None:
        """Write a ``row`` that :meth:`heads` of another file gave under its ``number``.

        The rows of a creature come in the order of their numbers.
        """
        self._write(agent, number, row)
        with self._lock:
            self._changes += 1
            self._ends.pop(agent, None)

    def _write(self, agent: str, number: int, row: dict[str, Any]) -> None:
        of, before = row["of"], None
        # One that holds all of its messages is read without another one.
        if any(map(_is_range, row["pieces"])) and not is_told_whole(number, of):
            at, before = self._before.get(agent, (0, None))
            if at != of:
                before = self._block(agent, of).get(of)
        self._put({self._key(agent, number): told(row, before)})
        place = {"path": [list(pair) for pair in row["path"]]}
        with self._lock:
            self._before[agent] = number, {**place, "compact": row["compact"]}

    def _put(self, rows: dict[str, Any]) -> None:
        self._table.put_many(list(rows.items()))

    def remove(self, agent: str) -> None:
        """Forget every conversation of ``agent``."""
        self.empty(agent, list(self._every(agent)))
        self._until.pop(agent, None)

    def heads(
        self, agent: str, *, oldest_first: bool = False
    ) -> Iterator[tuple[int, Any]]:
        """The rows of ``agent``, newest first; a damaged one is None."""
        blocks: dict[int, list[int]] = {}
        for number in self._numbers(agent):
            blocks.setdefault(number // BLOCK, []).append(number)
        for block in sorted(blocks, reverse=not oldest_first):
            rows = list(self._placed(agent, blocks[block]).items())
            yield from rows if oldest_first else reversed(rows)

    def _placed(self, agent: str, numbers: list[int]) -> dict[int, Any]:
        """The rows of a block in their order, without those that were taken away."""
        rows = dict(zip(numbers, self._rows(agent, numbers)))
        return placed({n: row for n, row in rows.items() if row != EMPTIED})

    def _block(self, agent: str, number: int) -> dict[int, Any]:
        """The rows of the block of ``number``; None is one that is not there, too."""
        first = number // BLOCK * BLOCK
        return self._placed(agent, list(range(first, first + BLOCK)))

    def _rows(self, agent: str, numbers: Iterable[int]) -> list[Any]:
        return self._table.get_many([self._key(agent, one) for one in numbers], None)

    def head(self, agent: str, number: int) -> dict[str, Any] | None:
        """The row ``number`` as :meth:`heads` gives it; None when it is lost."""
        return self._block(agent, number).get(number)

    def compact_at(self, agent: str, number: int = 0) -> dict[str, Any]:
        """How often the conversation of a row, or of the newest, was compacted."""
        if number := number or self.last(agent):
            at, row = self._before.get(agent, (0, None))
            if at != number:
                row = self._block(agent, number).get(number)
            if row is not None:
                return row["compact"]
        return {"compact_count": 0, "last_compact_time": 0.0}

    def read(self, agent: str, number: int = 0) -> SavedLine | None:
        """The conversation at the row ``number``, or at the newest; None without rows."""
        number = number or self.last(agent)
        if not number:
            return None
        chain: list[dict[str, Any]] = []
        known: dict[int, Any] = {}
        at = number
        while at:
            if at not in known:
                known = self._block(agent, at)
            row = known.get(at)
            if row is None or not row["of"] < at:
                raise LineLostError(f"Row {at} of the conversation of {agent}")
            chain.append(row)
            at = row["of"] if any(map(_is_range, row["pieces"])) else 0
        messages = self._beginning(chain[-1])
        for row in reversed(chain):
            messages = _grown(messages, row["pieces"])
        there = [message for message in messages if message is not None]
        sent = next((row["sent"] for row in chain if "sent" in row), None)
        if sent:
            sent = {
                **sent,
                "at": next((r["sent_at"] for r in chain if "sent_at" in r), 0),
            }
        whole = _with_sent(loaded_messages(there), sent)
        return SavedLine(number, chain[0], whole, len(messages) - len(there))

    def _beginning(self, first: dict[str, Any]) -> list[Any]:
        """The messages in front of the ``first`` row; None for each that is lost."""
        return []

    def stored(
        self, agent: str, since: int = 0, most: int | None = None
    ) -> list[tuple[int, Any]]:
        """The rows behind ``since`` as the file has them, without damaged ones, or the
        first of them, of ``most`` numbers."""
        numbers = sorted(one for one in self._numbers(agent) if one > since)[:most]
        rows = zip(numbers, self._rows(agent, numbers))
        return [(n, row) for n, row in rows if row is not None and row != EMPTIED]

    def store(self, agent: str, rows: Iterable[tuple[int, Any]]) -> None:
        """Write rows as :meth:`stored` of another file gave them."""
        if kept := {self._key(agent, number): row for number, row in rows}:
            self._put(kept)
            self._changed(agent)


def _grown(messages: list[dict], pieces: list[Any]) -> list[dict]:
    """The messages of the next row; ``messages`` itself where it only grows."""
    if pieces and pieces[0] == [0, len(messages)]:
        grown, pieces = messages, pieces[1:]
        if any(not isinstance(one, dict) for one in pieces):
            messages = list(messages)
    else:
        grown = []
    for one in pieces:
        if isinstance(one, dict):
            grown.append(message_in_order(one))
            continue
        first, last = one
        if last > len(messages):
            raise LineLostError(f"Only {len(messages)} of {last} messages")
        grown.extend(messages[first:last])
    return grown


def _with_sent(messages: list[dict], sent: dict[str, Any] | None) -> list[dict]:
    """``messages`` with the record of their prompt, as a saved conversation has it."""
    for at, message in enumerate(messages):
        if sent and message.get("role") == "system":
            metadata = {**(message.get("metadata") or {}), SENT_KEY: sent}
            return [
                *messages[:at],
                {**message, "metadata": metadata},
                *messages[at + 1 :],
            ]
    return messages


class HeldLines(Lines):
    """Rows that are in no file."""

    def __init__(self) -> None:
        super().__init__(None)
        self._held: dict[str, Any] = {}

    def _every(self, agent: str) -> Iterator[int]:
        prefix = f"{self._prefix}{agent}:"
        yield from (_number(key) for key in self._held if key.startswith(prefix))

    def _put(self, rows: dict[str, Any]) -> None:
        self._held.update(rows)

    def _rows(self, agent: str, numbers: Iterable[int]) -> list[Any]:
        return [self._held.get(self._key(agent, one)) for one in numbers]


__all__ = [
    "EMPTIED",
    "PREFIX",
    "RUN_PREFIX",
    "HeldLines",
    "LineLostError",
    "LineRow",
    "Lines",
    "Piece",
    "SavedLine",
    "begins_anew",
    "known_until",
]
