"""The channels that a part of a team still has to rename once it runs again."""

from dataclasses import dataclass
from typing import Any

from kohakuterrarium.terrarium.multi_node.away.notes import Notes


@dataclass(frozen=True)
class RenamedChannel:
    """A channel that ``graph_id`` knows as ``old`` and its ``team`` as ``new``."""

    graph_id: str
    old: str
    new: str
    team: frozenset[str]

    @property
    def key(self) -> tuple[str, str]:
        return (self.graph_id, self.old)

    def to_data(self) -> dict[str, Any]:
        return {**vars(self), "team": sorted(self.team)}

    @classmethod
    def from_data(cls, data: dict[str, Any]) -> "RenamedChannel":
        return cls(**{**data, "team": frozenset(data["team"])})


class RenamedChannels(Notes[RenamedChannel]):
    """One note for each channel and graph, until the graph has renamed it."""

    def __init__(self) -> None:
        super().__init__(RenamedChannel.from_data)

    def rename(self, graph_id: str, old: str, new: str, team: frozenset[str]) -> None:
        """Note another name, also of a channel that waits for an earlier one."""
        for note in self.of([graph_id]):
            if note.new == old:
                self.settle(note)
                old = note.old
        if old != new:
            self.add(RenamedChannel(graph_id, old, new, team))


__all__ = ["RenamedChannel", "RenamedChannels"]
