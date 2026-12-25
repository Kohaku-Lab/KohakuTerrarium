"""The kept notes of one creature: read from their folder, changed in it."""

import asyncio
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from kohakuterrarium.core.memory.kept.earlier import Past
from kohakuterrarium.core.memory.kept.folder import KeptFolder
from kohakuterrarium.core.memory.kept.former import FormerProject, former_projects
from kohakuterrarium.core.memory.kept.place import Place, place_of
from kohakuterrarium.core.memory.model import KEPT, USER, NoteChange, check_name
from kohakuterrarium.core.memory.shared import Make, SharedNotes
from kohakuterrarium.core.memory.store import NoteConflict, Notes
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


@dataclass(frozen=True, slots=True)
class KeptHost:
    """How kept notes tell an agent: of a change made here, and of one made elsewhere."""

    changed: Callable[[Any, NoteChange], None]
    noticed: Callable[[Any, NoteChange], None]


class KeptNotes(SharedNotes):
    """What the folder says, as last read, and the ways to change it.

    Every session that uses the folder reads the same notes.
    """

    place_name = KEPT

    def __init__(self, agent: Any, notes: Notes, host: KeptHost) -> None:
        super().__init__(agent, notes)
        self._host = host
        self._current: dict[str, NoteChange] = {}
        self._past: dict[str, Past] = {}
        self._placed_for: tuple[Path, str | None] | None = None
        self._folder: KeptFolder | None = None
        self.place: Place | None = None
        self._lock = asyncio.Lock()

    # -- reading ---------------------------------------------------------

    def current(self) -> dict[str, NoteChange]:
        """The notes as last read, the oldest first."""
        return dict(self._current)

    def get(self, name: str) -> NoteChange | None:
        return self._current.get(name)

    def past(self) -> dict[str, Past]:
        """What notes said before, by name, as last read; deleted ones too."""
        return dict(self._past)

    def unread(self) -> list[str]:
        """Files in the folder that could not be read as notes."""
        return self._folder.unread() if self._folder is not None else []

    async def former(self) -> list[FormerProject]:
        """Projects whose folder is gone and whose notes may be meant for this one."""
        if self._current or self.place is None or self._account_dir() is not None:
            return []
        working_dir = Path(self._agent.executor._working_dir)
        return await asyncio.to_thread(former_projects, self.place, working_dir)

    async def take_over(self, folder: str) -> bool:
        """Go on with the notes of the former project at ``folder``.

        KT remembers that the folder was moved here, also for its sessions.
        """
        one = next((o for o in await self.former() if o.folder == folder), None)
        if one is None:
            return False
        await asyncio.to_thread(one.moved_to, Path(self._agent.executor._working_dir))
        self._placed_for = None
        await self.refresh()
        return True

    def _account_dir(self) -> Any:
        return getattr(self._agent, "account_dir", None)

    async def refresh(self) -> None:
        """Read what changed in the folder; clients hear of what others changed."""
        async with self._lock:
            before, first = self._current, self._folder is None
            try:
                folder = await self._place()
                self._current = await asyncio.to_thread(folder.notes)
                self._past = await asyncio.to_thread(folder.earlier)
            except (OSError, ValueError) as e:
                logger.warning("Kept notes not read", error=str(e))
                return
        ids = {name: note.id for name, note in self._current.items()}
        others = before.items() if not first else ()
        lost = [self._gone(name, last=c.id) for name, c in others if name not in ids]
        known = {note.id for note in before.values()}
        fresh = [note for note in self._current.values() if note.id not in known]
        if not first and (news := fresh + lost):
            self._host.noticed(self._agent, news[-1])

    async def _place(self) -> KeptFolder:
        """The folder that belongs to the account and to where the creature works."""
        working_dir = Path(self._agent.executor._working_dir)
        now = working_dir, self._account_dir()
        if self._folder is None or now != self._placed_for:
            place = await asyncio.to_thread(place_of, self._agent, working_dir)
            if self.place is None or place.path != self.place.path:
                self._folder = KeptFolder(place.path, place.about)
            self.place, self._placed_for = place, now
        return self._folder

    # -- changing --------------------------------------------------------

    async def _change(self, name: str, by: str, make: Make) -> NoteChange | None:
        check_name(name)
        async with self._lock:
            folder = await self._place()
            try:
                change = await asyncio.to_thread(folder.change, name, make)
                self._past = await asyncio.to_thread(folder.earlier)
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
