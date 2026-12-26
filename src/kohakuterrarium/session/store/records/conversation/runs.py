"""The conversations of sub-agents, row by row (blocking I/O)."""

import json
from collections.abc import Callable, Iterable
from typing import Any
from uuid import uuid4

from kohakuterrarium.core.conversation.sent_prompt import SENT_KEY
from kohakuterrarium.session.store.records.conversation.lines import (
    RUN_PREFIX,
    LineLostError,
    LineRow,
    Lines,
    SavedLine,
    begins_anew,
)

NOT_COMPACTED = {"compact_count": 0, "last_compact_time": 0.0}


class RunLines(Lines):
    """The rows of the sub-agents of a session, each under the name of its job.

    One that was forked begins with the messages of its creature, which are in the file
    once: its first row names the row of the creature it goes on from.
    """

    _prefix = RUN_PREFIX

    def __init__(self, table: Any, creatures: Lines) -> None:
        super().__init__(table)
        self._creatures = creatures

    def _beginning(self, first: dict[str, Any]) -> list[Any]:
        if "from" not in first:
            return []
        creature, number, count = first["from"]
        return self._of_creature(creature, number, count) or [None] * count

    def _of_creature(self, name: str, number: int, count: int) -> list[dict] | None:
        try:
            line = self._creatures.read(name, number)
        except LineLostError:
            return None
        return line.messages if line and len(line.messages) == count else None

    def newest(self, name: str) -> SavedLine | None:
        """The conversation of a run as far as it can be read; None without rows."""
        for number, _ in self.heads(name):
            try:
                return self.read(name, number)
            except LineLostError:
                continue
        return None

    def follow(
        self,
        name: str,
        messages: list[dict],
        creature: str = "",
        compact: dict[str, Any] | None = None,
        sent: dict[str, Any] | None = None,
    ) -> int:
        """Write ``messages`` as what the conversation is now, and return the number.

        It goes on from its own newest row, or without one from the newest row of
        ``creature``, where that has messages of it.
        """
        before = self.newest(name)
        beginning, begun = None, before is None and creature
        if begun and self._creatures.last(creature):
            try:
                before = self._creatures.read(creature)
            except LineLostError:
                before = None
        known = before.messages if before is not None else []
        pieces = _pieces(messages, known)
        if begins_anew(pieces, len(known)) and not begun:
            pieces = list(messages)
        shared = any(isinstance(one, tuple) for one in pieces)
        if begun and shared:
            beginning = creature, before.number, len(known)
        of = before.number if before is not None and not begun and shared else 0
        if beginning and sent == _sent_with(known):
            sent = None
        state = compact or NOT_COMPACTED
        row = LineRow(of, pieces, [], 0, state, sent=sent, beginning=beginning)
        return self.add(name, row)

    def is_forked(self, name: str) -> bool:
        """Whether the run begins with a row of its creature."""
        return any("from" in row for _, row in self.stored(name) if row)

    def a_name_like(self, name: str) -> str:
        """``name``, or one made of it that no rows have where some have that."""
        return f"{name}~{uuid4().hex[:8]}" if self.last(name) else name

    def carry(
        self,
        source: "RunLines",
        name: str,
        into: str,
        renamed: Callable[[str], str] = str,
    ) -> str:
        """Take over the rows of ``name`` from another file, behind those of ``into``.

        Returns the name they have here: another one where ``into`` goes on in another
        way. A beginning stays shared when this file has the same messages in the row
        of the creature, which is called ``renamed`` here.
        """
        end = source.last(name)
        if end == self.last(into) and (
            not end or source.stored(name, end - 1) == self.stored(into, end - 1)
        ):
            return into
        rows = [
            (number, source.at_home(row, self, renamed))
            for number, row in source.stored(name)
        ]
        held = self.stored(into)
        if held[: len(rows)] == rows:
            return into
        if rows[: len(held)] != held:
            into, held = self.a_name_like(into), []
        self.store(into, rows[len(held) :])
        return into

    def at_home(
        self, row: Any, there: "RunLines | None", renamed: Callable[[str], str] = str
    ) -> Any:
        """A stored ``row`` for the file of ``there``, or for one that has no creature."""
        if not isinstance(row, dict) or "from" not in row:
            return row
        creature, number, count = row["from"]
        known = self._of_creature(creature, number, count)
        name = renamed(creature)
        if there is not None and known is not None:
            others = there._of_creature(name, number, count) or ()
            if list(map(_words, others)) == list(map(_words, known)):
                return {**row, "from": [name, number, count]}
        pieces: list[Any] = []
        for one in row["pieces"]:
            if isinstance(one, dict):
                pieces.append(one)
            elif known is not None:
                pieces += known[slice(*one)]
        whole = LineRow(0, pieces, [], 0, row["compact"], sent=row.get("sent"))
        return {**whole.as_row(), "path": row["path"]}


def _bare(message: dict[str, Any]) -> dict[str, Any]:
    """``message`` without what is noted beside its text about requests."""
    metadata = message.get("metadata") or {}
    kept = {key: value for key, value in metadata.items() if key != SENT_KEY}
    rest = {key: value for key, value in message.items() if key != "metadata"}
    return {**rest, "metadata": kept} if kept else rest


def _words(message: dict[str, Any]) -> tuple[Any, ...]:
    """What a message says, without what is noted beside it."""
    return tuple(message.get(k) for k in ("role", "content", "tool_calls"))


def _sent_with(messages: list[dict]) -> dict[str, Any] | None:
    """The record of the prompt that saved ``messages`` have, without its time."""
    for message in messages:
        if record := (message.get("metadata") or {}).get(SENT_KEY):
            return {key: value for key, value in record.items() if key != "at"}
    return None


def _pieces(messages: Iterable[dict], known: list[dict]) -> list[Any]:
    """``messages`` as ranges of ``known`` and as messages that are not in it."""
    bare = [_bare(message) for message in known]
    places: dict[str, list[int]] = {}
    found: list[Any] = []
    at = 0
    for message in messages:
        plain = _bare(message)
        place = at if at < len(bare) and bare[at] == plain else None
        if place is None and at < len(bare):
            if not places:
                for number, one in enumerate(bare):
                    places.setdefault(_text(one), []).append(number)
            later = (n for n in places.get(_text(plain), ()) if n >= at)
            place = next(later, None)
        if place is None:
            found.append(message)
            continue
        at = place + 1
        if found and isinstance(found[-1], tuple) and found[-1][1] == place:
            found[-1] = found[-1][0], at
        else:
            found.append((place, at))
    return found


def _text(message: dict[str, Any]) -> str:
    return json.dumps(message, sort_keys=True, default=str)


__all__ = ["NOT_COMPACTED", "RunLines"]
