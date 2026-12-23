"""The kept notes of one creature: read from their folder, changed in it."""

import asyncio
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from kohakuterrarium.core.memory.kept.folder import KeptFolder, Make
from kohakuterrarium.core.memory.kept.form import GONE, gone_id, new_id, split_id
from kohakuterrarium.core.memory.kept.place import Place, place_of
from kohakuterrarium.core.memory.model import (
    CREATURE,
    KEPT,
    OUTSIDE,
    USER,
    NoteChange,
    check_name,
)
from kohakuterrarium.core.memory.store import NoteConflict, Notes, replace_once
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.secrets import find_secret, mask_secrets

logger = get_logger(__name__)


@dataclass(frozen=True, slots=True)
class KeptHost:
    """How kept notes tell an agent: of a change made here, and of one made elsewhere."""

    changed: Callable[[Any, NoteChange], None]
    noticed: Callable[[Any, NoteChange], None]


def _gone(name: str, by: str = OUTSIDE, last: str = "") -> NoteChange:
    """The deletion of a kept note whose text had the id ``last``."""
    return NoteChange(name=name, text=None, by=by, where=KEPT, id=gone_id(last))


class KeptNotes:
    """What the folder says, as last read, and the ways to change it.

    Every session that uses the folder reads the same notes. Nobody writes over
    a text they have not seen: the write raises :class:`NoteConflict` instead.
    Which texts the creature has seen is kept with its session's ``notes``.
    """

    def __init__(self, agent: Any, notes: Notes, host: KeptHost) -> None:
        self._agent = agent
        self._notes = notes
        self._host = host
        self._current: dict[str, NoteChange] = {}
        self._placed_for: tuple[Path, str | None] | None = None
        self._folder: KeptFolder | None = None
        self.place: Place | None = None
        self._lock = asyncio.Lock()
        # (sub-agent, change id): what the sub-agents of this run have read.
        self._read_by: set[tuple[str, str]] = set()

    # -- reading ---------------------------------------------------------

    def current(self) -> dict[str, NoteChange]:
        """The notes as last read, the oldest first."""
        return dict(self._current)

    def get(self, name: str) -> NoteChange | None:
        return self._current.get(name)

    async def refresh(self) -> None:
        """Read what changed in the folder; clients hear of what others changed."""
        async with self._lock:
            before, first = self._current, self._folder is None
            try:
                folder = await self._place()
                self._current = await asyncio.to_thread(folder.notes)
            except (OSError, ValueError) as e:
                logger.warning("Kept notes not read", error=str(e))
                return
        ids = {name: note.id for name, note in self._current.items()}
        others = before.items() if not first else ()
        lost = [_gone(name, last=c.id) for name, c in others if name not in ids]
        known = {note.id for note in before.values()}
        fresh = [note for note in self._current.values() if note.id not in known]
        if not first and (news := fresh + lost):
            self._host.noticed(self._agent, news[-1])

    async def _place(self) -> KeptFolder:
        """The folder that belongs to the account and to where the creature works."""
        working_dir = Path(self._agent.executor._working_dir)
        now = working_dir, getattr(self._agent, "account_dir", None)
        if self._folder is None or now != self._placed_for:
            place = await asyncio.to_thread(place_of, self._agent, working_dir)
            if self.place is None or place.path != self.place.path:
                self._folder = KeptFolder(place.path, place.about)
            self.place, self._placed_for = place, now
        return self._folder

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
            mark, of = split_id(change_id)
            if of and not mark.startswith(GONE) and name in ("", of):
                found.append(change_id)
        return found

    def knows(self, name: str) -> bool:
        """Whether the creature has read a text of the note ``name``."""
        return bool(self._read_texts(name))

    def unseen(self) -> list[NoteChange]:
        """What changed since the creature last read it, deletions included."""
        news = [c for c in self._current.values() if not self._notes.has_seen(c)]
        lost: dict[str, NoteChange] = {}
        for change_id in self._read_texts():
            name = split_id(change_id)[1]
            if name in self._current or self._notes.has_read(gone_id(change_id)):
                continue
            lost[name] = _gone(name, last=change_id)
        return [*news, *lost.values()]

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
                raise ValueError(f"There is no kept note '{name}'")
            self._check_seen(now, by, None)
            text, secret = mask_secrets(replace_once(now, old, new))
            return self._new(name, text, by, secret)

        return await self._change(name, by, make)

    async def delete(self, name: str, by: str, *, base: str | None = None) -> bool:
        """Delete a note; return whether there was one."""

        def make(now: NoteChange | None) -> NoteChange | None:
            if now is None:
                return None
            self._check_seen(now, by, base)
            return _gone(name, by, now.id)

        return await self._change(name, by, make) is not None

    def _new(self, name: str, text: str, by: str, secret: str) -> NoteChange:
        text = text.replace("\r\n", "\n").rstrip("\n")
        who = f"{CREATURE}:{self._agent.config.name}" if by == CREATURE else by
        return NoteChange(
            name=name, text=text, by=who, where=KEPT, secret=secret,
            after_web=by != USER and self._notes.reads_outside(),
            at=round(time.time(), 3), id=new_id(name),
        )  # fmt: skip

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
            raise NoteConflict(now)

    async def _change(self, name: str, by: str, make: Make) -> NoteChange | None:
        check_name(name)
        async with self._lock:
            folder = await self._place()
            try:
                change = await asyncio.to_thread(folder.change, name, make)
            except NoteConflict as conflict:
                self._take(conflict.current)
                self.mark_read(conflict.current, by)
                raise
            except OSError as e:
                raise ValueError(f"The kept note was not saved: {e}") from e
            if change is None:
                self._current.pop(name, None)
                return None
            self._take(change)
        if by != USER:
            self.mark_read(change, by)
        try:
            self._host.changed(self._agent, change)
        except Exception as e:  # recording must not lose the note itself
            logger.warning("Note change not recorded", note=name, error=str(e))
        return change

    def _take(self, change: NoteChange) -> None:
        self._current.pop(change.name, None)
        if change.text is not None:
            self._current[change.name] = change


def kept_of(agent: Any) -> KeptNotes | None:
    """The kept notes of a running agent, or None when its memory is off."""
    return getattr(agent, "kept_notes", None)


__all__ = ["KeptHost", "KeptNotes", "kept_of"]
