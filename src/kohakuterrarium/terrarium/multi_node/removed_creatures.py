"""The creatures that a machine still has to remove or stop once it is back."""

import asyncio
from collections.abc import Collection, Hashable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Any

from kohakuterrarium.terrarium.multi_node.notes import Notes
from kohakuterrarium.terrarium.tools.changes import SESSION_STOPS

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

    def names(self) -> set[str]:
        """What the creatures to remove are called, by id and by name."""
        gone = [one for one in self.everything() if not one.is_hold]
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

    def withdraw(self, creature_id: str) -> None:
        """Drop the note of a creature that was started or controlled since."""
        self._take_off((creature_id, False))


__all__ = ["RemovedCreature", "RemovedCreatures"]
