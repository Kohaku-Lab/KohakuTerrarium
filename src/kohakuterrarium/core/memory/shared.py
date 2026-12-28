"""Notes that more than one conversation reads, as one creature knows them."""

import time
from collections.abc import Callable
from dataclasses import replace
from typing import Any

from kohakuterrarium.core.memory.ids import GONE, gone_id, new_id, split_id
from kohakuterrarium.core.memory.model import CREATURE, OUTSIDE, USER, NoteChange
from kohakuterrarium.core.memory.store import NoteConflict, Notes, replace_once
from kohakuterrarium.core.shown_name import created_name
from kohakuterrarium.utils.secrets import find_secret, mask_secrets

# From a note as it is now, what it becomes; None when there is nothing to do.
Make = Callable[[NoteChange | None], NoteChange | None]


class SharedNotes:
    """What a creature has read of notes that others change too.

    They follow no branch. Nobody writes over a text they have not seen: the
    write raises :class:`NoteConflict` instead. Which texts the creature has
    seen is kept with its session's ``notes``.
    """

    place_name = ""  # KEPT or TEAM

    def __init__(self, agent: Any, notes: Notes) -> None:
        self._agent = agent
        self._notes = notes
        # (sub-agent, change id): what the sub-agents of this run have read.
        self._read_by: set[tuple[str, str]] = set()

    def current(self) -> dict[str, NoteChange]:
        """The notes, the oldest first."""
        raise NotImplementedError

    def get(self, name: str) -> NoteChange | None:
        return self.current().get(name)

    def mark_read(self, change: NoteChange, by: str) -> None:
        """Note that the creature, or one of its sub-agents, has read ``change``."""
        if by == CREATURE:
            self._notes.mark_ids(self.ids(change), self._notes.now())
        else:
            self._read_by.add((by, change.id))

    def ids(self, change: NoteChange) -> list[str]:
        """What the creature has seen once it has read ``change``.

        A deletion ends every text of the note it has read before.
        """
        if change.text is not None:
            return [change.id]
        return [gone_id(i) for i in self._read_texts(change.name)] or [change.id]

    def _read_texts(self, name: str = "") -> list[str]:
        """Ids of the texts the creature has read, of one note or of all."""
        found = []
        for change_id in self._notes.seen_ids():
            place, mark, of = split_id(change_id)
            if place != self.place_name or mark.startswith(GONE):
                continue
            if name in ("", of):
                found.append(change_id)
        return found

    def knows(self, name: str) -> bool:
        """Whether the creature has read a text of the note ``name``."""
        return bool(self._read_texts(name))

    def unseen(self) -> list[NoteChange]:
        """What changed since the creature last read it, deletions included."""
        current = self.current()
        news = [c for c in current.values() if not self._notes.has_seen(c)]
        lost: dict[str, NoteChange] = {}
        for change_id in self._read_texts():
            name = split_id(change_id)[2]
            if name in current or self._notes.has_read(gone_id(change_id)):
                continue
            lost[name] = self._lost(name, change_id)
        return [*news, *lost.values()]

    def _lost(self, name: str, last: str) -> NoteChange:
        """The deletion of a note the creature had read as ``last``."""
        return self._gone(name, last=last)

    # -- changing --------------------------------------------------------

    async def write(
        self, name: str, text: str, by: str, *, base: str | None = None
    ) -> NoteChange:
        """Set the text of a note; a certain key is masked unless the user typed it."""
        secret = find_secret(text)
        if by != USER:
            text, secret = mask_secrets(text)

        def make(now: NoteChange | None) -> NoteChange:
            self._check_seen(now, by, base)
            return self._new(name, text, by, secret)

        return await self._change(name, by, make)

    async def edit(self, name: str, old: str, new: str, by: str) -> NoteChange:
        """Replace the one occurrence of ``old``; raises ``ValueError`` otherwise."""

        def make(now: NoteChange | None) -> NoteChange:
            if now is None:
                raise ValueError(f"There is no {self.place_name} note '{name}'")
            self._check_seen(now, by, None)
            text, secret = mask_secrets(replace_once(now, old, new))
            change = self._new(name, text, by, secret)
            return replace(change, written=now.written or now.at)

        return await self._change(name, by, make)

    async def delete(self, name: str, by: str, *, base: str | None = None) -> bool:
        """Delete a note; return whether there was one."""

        def make(now: NoteChange | None) -> NoteChange | None:
            if now is None:
                return None
            self._check_seen(now, by, base)
            return self._gone(name, self._signed(by), now.id)

        return await self._change(name, by, make) is not None

    async def _change(self, name: str, by: str, make: Make) -> NoteChange | None:
        """Replace the note ``name`` by what ``make`` gives for it as it is now."""
        raise NotImplementedError

    def _gone(self, name: str, by: str = OUTSIDE, last: str = "") -> NoteChange:
        """The deletion of a note whose text had the id ``last``."""
        return NoteChange(
            name=name, text=None, by=by, where=self.place_name, id=gone_id(last)
        )

    def _author(self) -> str:
        """What the others know the creature by."""
        return created_name(self._agent)

    def _new(self, name: str, text: str, by: str, secret: str) -> NoteChange:
        text = text.replace("\r\n", "\n").rstrip("\n")
        return NoteChange(
            name=name, text=text, by=self._signed(by), where=self.place_name,
            secret=secret, after_web=by != USER and self._notes.reads_outside(),
            at=round(time.time(), 3), id=new_id(self.place_name, name),
        )  # fmt: skip

    def _signed(self, by: str) -> str:
        return f"{CREATURE}:{self._author()}" if by == CREATURE else by

    def _check_seen(self, now: NoteChange | None, by: str, base: str | None) -> None:
        if now is None:
            return
        if base is not None:
            known = base == now.id
        elif by == CREATURE:
            known = self._notes.has_seen(now)
        else:
            known = by == USER or (by, now.id) in self._read_by
        if not known:
            raise NoteConflict(now, self._has_read_before(now.name, by))

    def _has_read_before(self, name: str, by: str) -> bool:
        """Whether ``by`` has read any text of the note ``name``."""
        if by in (CREATURE, USER):
            return self.knows(name)
        return any(who == by and split_id(i)[2] == name for who, i in self._read_by)
