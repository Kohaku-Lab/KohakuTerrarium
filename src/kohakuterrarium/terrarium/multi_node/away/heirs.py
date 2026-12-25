"""Who has the children of a creature that was removed."""

from collections.abc import Collection, Iterable
from dataclasses import dataclass, replace
from typing import Any

from kohakuterrarium.laboratory.delivery.shelf import ShelfLine
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


@dataclass(frozen=True)
class Heir:
    """``heir`` has the children of the removed creature that had these ``ids``.

    ``graphs`` did not run then and may hold such children.
    """

    ids: tuple[str, ...]
    heir: str | None
    graphs: frozenset[str]

    def to_data(self) -> dict[str, Any]:
        return {
            "ids": list(self.ids),
            "heir": self.heir,
            "graphs": sorted(self.graphs),
        }

    @classmethod
    def from_data(cls, data: dict[str, Any]) -> "Heir":
        return cls(tuple(data["ids"]), data["heir"], frozenset(data["graphs"]))


class Heirs:
    """The heir of each removed creature, by its ids, as long as this process runs.

    After :meth:`keep_on` those that a graph still waits for are on disk too.
    """

    def __init__(self) -> None:
        self.known: dict[str, str | None] = {}
        self._waiting: list[tuple[Heir, int | None]] = []
        self._line: ShelfLine | None = None

    def __len__(self) -> int:
        """How many a graph still waits for."""
        return len(self._waiting)

    def keep_on(self, line: ShelfLine) -> None:
        """Keep them on ``line``, and go on with those that are there."""
        new = [note for note, number in self._waiting if number is None]
        self._waiting, self._line = [], line
        for one in line.everything():
            try:
                note = Heir.from_data(one.message)
            except (KeyError, TypeError) as exc:
                logger.warning("an heir cannot be read", error=repr(exc))
                continue
            self.known = dict.fromkeys(note.ids, note.heir) | self.known
            self._waiting.append((note, one.number))
        for note in new:
            self._wait(note)

    def add(
        self, ids: Iterable[str], heir: str | None, absent: Collection[str] = ()
    ) -> None:
        """A creature was removed while the ``absent`` graphs of its team did not run.

        What waits for a creature that inherited waits for the new heir too.
        """
        ids = tuple(ids)
        self.known |= dict.fromkeys(ids, heir)
        graphs = frozenset(absent).union(
            *(note.graphs for note, _number in self._waiting if note.heir in ids)
        )
        if graphs:
            self._wait(Heir(ids, heir, graphs))

    def settle(self, graph_ids: Collection[str]) -> None:
        """Nothing in these graphs waits: the heir has the children, or they are deleted."""
        waiting, self._waiting = self._waiting, []
        for note, number in waiting:
            left = replace(note, graphs=note.graphs.difference(graph_ids))
            if left.graphs:
                self._waiting.append((left, number))
            if number is None or self._line is None or left == note:
                continue
            if left.graphs:
                self._line.change(number, left.to_data())
            else:
                self._line.take_off(number)

    def _wait(self, note: Heir) -> None:
        number = self._line.put(note.to_data()) if self._line is not None else None
        self._waiting.append((note, number))


__all__ = ["Heir", "Heirs"]
