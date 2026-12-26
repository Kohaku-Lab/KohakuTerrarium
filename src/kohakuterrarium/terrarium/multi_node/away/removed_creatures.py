"""The creatures that a machine still has to remove or stop once it is back."""

import asyncio
from collections.abc import AsyncIterator, Collection, Hashable, Iterator
from contextlib import asynccontextmanager, contextmanager
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Any

from kohakuterrarium.terrarium.multi_node.away.notes import Notes
from kohakuterrarium.terrarium.tools.changes import SESSION_STOPS, ChangeRefused

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.service.dto import CreatureInfo


@dataclass(frozen=True)
class RemovedCreature:
    """A creature that was removed while its ``machine`` could not be reached.

    With another ``action`` (of :data:`HOLDS` or :data:`SESSION_STOPS`) it was not
    removed but held back, or its whole session is to stop.
    ``process`` is the process of the machine that ran it in ``graph_id``.
    ``subtree``: with everything below it. ``by_user``: also when it is privileged.
    """

    creature_id: str
    former_ids: frozenset[str]
    name: str
    machine: str
    process: str
    graph_id: str
    subtree: bool = False
    by_user: bool = False
    action: str = "remove"

    @property
    def is_hold(self) -> bool:
        return self.action != "remove"

    @property
    def is_session_stop(self) -> bool:
        return self.action in SESSION_STOPS

    @property
    def key(self) -> Hashable:
        return (self.creature_id, self.is_session_stop)

    def to_data(self) -> dict[str, Any]:
        return {**vars(self), "former_ids": sorted(self.former_ids)}

    @classmethod
    def from_data(cls, data: dict[str, Any]) -> "RemovedCreature":
        return cls(**{**data, "former_ids": frozenset(data["former_ids"])})

    def is_it(self, one: "CreatureInfo", machine: str) -> bool:
        """Whether this is the creature, perhaps under a new id after a resume.

        A copy of its session elsewhere may have a creature with the same id.
        """
        if one.graph_id == self.graph_id:
            ids = {self.creature_id, *self.former_ids}
            return not ids.isdisjoint({one.creature_id, *one.former_ids})
        return machine == self.machine and one.creature_id == self.creature_id


class RemovedCreatures(Notes[RemovedCreature]):
    """One note for each creature, until its machine has removed it."""

    def __init__(self) -> None:
        super().__init__(RemovedCreature.from_data)
        #: Held by who carries notes out; ``under_way`` are those of that run.
        self.lock = asyncio.Lock()
        self.under_way: set[Hashable] = set()
        self._returning: set[str] = set()
        # Those that their machine is told at this moment, set once it has answered.
        self._being_told: dict[str, asyncio.Event] = {}

    def names(self, graph_ids: Collection[str]) -> set[str]:
        """What the creatures to remove from these graphs are called, by id and name."""
        gone = [one for one in self.of(graph_ids) if not one.is_hold]
        return {called for one in gone for called in (one.creature_id, one.name)}

    def graphs(self) -> set[str]:
        """The graphs that wait for a creature to be removed."""
        gone = [one for one in self.everything() if not one.is_hold]
        return {one.graph_id for one in gone if one.key not in self.under_way}

    def held_back(self, graph_id: str) -> dict[str, str]:
        """Creatures of a graph -> what is to be done to them that is no removal.

        A stop of the whole session goes before what was asked for one of them.
        """
        held = [note for note in self.of([graph_id]) if note.is_hold]
        held.sort(key=lambda note: note.is_session_stop)
        return {note.creature_id: note.action for note in held}

    def session_stops(self, graph_ids: Collection[str]) -> dict[str, str]:
        """Those of these graphs that stop as a whole -> how."""
        notes = self.of(graph_ids)
        return {note.graph_id: note.action for note in notes if note.is_session_stop}

    def withdraw_sessions(self, graph_ids: Collection[str]) -> bool:
        """Drop the stops of these whole sessions; whether there was one."""
        stops = [note for note in self.of(graph_ids) if note.is_session_stop]
        for note in stops:
            self._take_off(note.key)
        return bool(stops)

    async def call_off_sessions(self, graph_ids: Collection[str]) -> bool:
        """Drop the stops of these whole sessions, which somebody wants to go on;
        whether there was one. A stop that is just carried out ends first.

        Sessions that come back by themselves stay as they were asked to be.
        """
        wanted = set(graph_ids) - self._returning
        stops = [note for note in self.of(wanted) if note.is_session_stop]
        if any(note.key in self.under_way for note in stops):
            async with self.lock:
                pass
        self.withdraw_sessions(wanted)
        return bool(stops)

    @contextmanager
    def returning(self, graph_ids: Collection[str]) -> Iterator[None]:
        """These graphs come back by themselves: their creatures stay held back."""
        before = self._returning
        self._returning = before | set(graph_ids)
        try:
            yield
        finally:
            self._returning = before

    def resumed(self, graph_id: str, machine: str, process: str) -> None:
        """Drop what was asked of the run before of a session that is resumed.

        Where nobody asked for the resume, it is asked of the new run instead.
        """
        for note in self.of([graph_id]):
            if not note.is_hold:
                continue
            if graph_id in self._returning and note.machine == machine:
                self.add(replace(note, process=process))
            else:
                self._take_off(note.key)

    @asynccontextmanager
    async def telling(self, note: RemovedCreature) -> AsyncIterator[None]:
        """While the machine is told to carry out a note."""
        answered = self._being_told[note.creature_id] = asyncio.Event()
        try:
            yield
        finally:
            del self._being_told[note.creature_id]
            answered.set()

    @asynccontextmanager
    async def set_aside(self, creature_id: str) -> AsyncIterator[None]:
        """While a creature is told something newer than its note, which is dropped then.

        One that its machine is being told goes first. When the machine gives no answer
        to the newer, the note holds again.
        """
        key = (creature_id, False)
        note, _number = self._notes.get(key, (None, None))
        self._take_off(key)
        if creature_id in self._being_told:
            await self._being_told[creature_id].wait()
            note = None
        try:
            yield
        except ChangeRefused:
            raise
        except BaseException:
            if note is not None and key not in self._notes:
                self.add(note)
            raise

    def withdraw(self, creature_id: str) -> None:
        """Drop the note of a creature that was started or controlled since."""
        self._take_off((creature_id, False))


__all__ = ["RemovedCreature", "RemovedCreatures"]
