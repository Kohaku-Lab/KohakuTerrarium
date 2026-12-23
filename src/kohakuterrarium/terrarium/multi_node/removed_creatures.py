"""The creatures that a machine still has to remove once it is back."""

import asyncio
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from kohakuterrarium.terrarium.multi_node.notes import Notes

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.service.dto import CreatureInfo


@dataclass(frozen=True)
class RemovedCreature:
    """A creature that was removed while its ``machine`` could not be reached.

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

    @property
    def key(self) -> str:
        return self.creature_id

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
        self.under_way: set[str] = set()

    def names(self) -> set[str]:
        """What the creatures are called, by id and by name."""
        notes = self.everything()
        return {called for one in notes for called in (one.creature_id, one.name)}

    def graphs(self) -> set[str]:
        """The graphs that wait for such a creature to be removed."""
        notes = self.everything()
        return {one.graph_id for one in notes if one.key not in self.under_way}


__all__ = ["RemovedCreature", "RemovedCreatures"]
