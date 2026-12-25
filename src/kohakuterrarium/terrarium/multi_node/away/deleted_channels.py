"""The channels that a part of a team still has to delete once it runs again."""

from dataclasses import dataclass
from typing import Any

from kohakuterrarium.terrarium.multi_node.away.notes import Notes


@dataclass(frozen=True)
class DeletedChannel:
    """A channel its team deleted while ``graph_id`` did not run.

    ``team`` are the graphs of the team then, ``users`` its creatures on the channel.
    """

    graph_id: str
    name: str
    users: frozenset[str]
    team: frozenset[str]

    @property
    def key(self) -> tuple[str, str]:
        return (self.graph_id, self.name)

    def to_data(self) -> dict[str, Any]:
        return {
            "graph_id": self.graph_id,
            "name": self.name,
            "users": sorted(self.users),
            "team": sorted(self.team),
        }

    @classmethod
    def from_data(cls, data: dict[str, Any]) -> "DeletedChannel":
        users, team = frozenset(data["users"]), frozenset(data["team"])
        return cls(data["graph_id"], data["name"], users, team)


class DeletedChannels(Notes[DeletedChannel]):
    """One note for each channel and graph, until the graph has deleted it."""

    def __init__(self) -> None:
        super().__init__(DeletedChannel.from_data)

    def is_back(self, graph_id: str, name: str) -> None:
        """The graph is given a channel of that name again: nothing is to be deleted."""
        for note in self.of([graph_id]):
            if note.name == name:
                self.settle(note)


__all__ = ["DeletedChannel", "DeletedChannels"]
