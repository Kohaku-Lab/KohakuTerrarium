"""The spawn limits that a part of a line still has to take once it runs again."""

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Any

from kohakuterrarium.terrarium.multi_node.away.notes import Notes

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.service.dto import CreatureInfo


@dataclass(frozen=True)
class LineLimits:
    """``rule``, the ``first`` and ``ratio`` of a creature and the line below it."""

    graph_id: str
    creature_id: str
    former_ids: frozenset[str]
    rule: dict[str, Any]

    @property
    def key(self) -> str:
        return self.creature_id

    def to_data(self) -> dict[str, Any]:
        return {**vars(self), "former_ids": sorted(self.former_ids)}

    @classmethod
    def from_data(cls, data: dict[str, Any]) -> "LineLimits":
        return cls(**{**data, "former_ids": frozenset(data["former_ids"])})

    def is_it(self, one: "CreatureInfo") -> bool:
        """Whether this is the creature, perhaps under a new id after a resume."""
        ids = {self.creature_id, *self.former_ids}
        return not ids.isdisjoint({one.creature_id, *one.former_ids})


class WaitingLineLimits(Notes[LineLimits]):
    """One note for each creature, until its machine has taken the values."""

    def __init__(self) -> None:
        super().__init__(LineLimits.from_data)

    def wait(self, note: LineLimits) -> None:
        """Keep a note beside the other values that wait for its creature."""
        for one in self.everything():
            if one.key == note.key:
                note = replace(note, rule={**one.rule, **note.rule})
        self.add(note)

    def drop(self, creature_id: str, names: set[str]) -> None:
        """Forget these values for a creature: it has newer ones."""
        for one in self.everything():
            if one.key == creature_id and names & one.rule.keys():
                self.settle(one)
                if left := {k: v for k, v in one.rule.items() if k not in names}:
                    self.add(replace(one, rule=left))


__all__ = ["LineLimits", "WaitingLineLimits"]
