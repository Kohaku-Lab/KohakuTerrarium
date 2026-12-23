"""The channels that a part of a team still has to delete once it runs again."""

from collections.abc import Collection, Iterable
from dataclasses import dataclass
from typing import Any

from kohakuterrarium.laboratory.delivery.shelf import ShelfLine
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


@dataclass(frozen=True)
class DeletedChannel:
    """A channel its team deleted while ``graph_id`` did not run.

    ``team`` are the graphs of the team then, ``users`` its creatures on the channel.
    """

    graph_id: str
    name: str
    users: frozenset[str]
    team: frozenset[str]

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


class DeletedChannels:
    """One note for each channel and graph, until the graph has deleted it.

    After :meth:`keep_on` the notes are on disk too.
    """

    def __init__(self) -> None:
        self._notes: dict[tuple[str, str], tuple[DeletedChannel, int | None]] = {}
        self._line: ShelfLine | None = None

    def __len__(self) -> int:
        return len(self._notes)

    def keep_on(self, line: ShelfLine) -> None:
        """Keep the notes on ``line``, and go on with those of the process before."""
        new = self.of([graph_id for graph_id, _name in self._notes])
        self._line = line
        for one in line.everything():
            try:
                note = DeletedChannel.from_data(one.message)
            except (KeyError, TypeError) as exc:
                logger.warning("a deleted channel cannot be read", error=repr(exc))
                continue
            self._notes[note.graph_id, note.name] = (note, one.number)
        for note in new:
            self.add(note)

    def add(self, note: DeletedChannel) -> None:
        """Note a channel, in place of an earlier one of that name."""
        self._take_off((note.graph_id, note.name))
        number = self._line.put(note.to_data()) if self._line is not None else None
        self._notes[note.graph_id, note.name] = (note, number)

    def of(self, graph_ids: Collection[str]) -> list[DeletedChannel]:
        """The notes of these graphs that no other process on the same disk has settled."""
        found = []
        for key, (note, number) in list(self._notes.items()):
            if note.graph_id not in graph_ids:
                continue
            if number is not None and self._line is not None:
                if self._line.is_gone(number):
                    del self._notes[key]
                    continue
            found.append(note)
        return found

    def settle(self, note: DeletedChannel) -> None:
        """Drop a note that was carried out, unless a newer one took its place."""
        key = (note.graph_id, note.name)
        if key in self._notes and self._notes[key][0] is note:
            self._take_off(key)

    def forget(self, graph_ids: Iterable[str]) -> None:
        """Drop the notes of graphs that are gone for good."""
        gone = set(graph_ids)
        for key in [key for key in self._notes if key[0] in gone]:
            self._take_off(key)

    def _take_off(self, key: tuple[str, str]) -> None:
        _note, number = self._notes.pop(key, (None, None))
        if number is not None and self._line is not None:
            self._line.take_off(number)


__all__ = ["DeletedChannel", "DeletedChannels"]
