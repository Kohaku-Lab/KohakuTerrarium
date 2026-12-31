"""Notes of what a machine that is away still has to do, kept until it is done."""

from collections.abc import Callable, Collection, Hashable, Iterable
from typing import Any, Generic, Protocol, TypeVar

from kohakuterrarium.laboratory.delivery.shelf import ShelfLine
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


class Note(Protocol):
    """Something that a part of a team has to do once it runs again."""

    @property
    def key(self) -> Hashable:
        """What the note is about; a later one with the same key takes its place."""

    @property
    def graph_id(self) -> str:
        """The part it is for."""

    def to_data(self) -> dict[str, Any]: ...


N = TypeVar("N", bound=Note)


class Notes(Generic[N]):
    """The notes of one kind. After :meth:`keep_on` they are on disk too.

    ``on_add`` is called for each new one.
    """

    def __init__(self, read: Callable[[dict[str, Any]], N]) -> None:
        self._read = read
        self._notes: dict[Hashable, tuple[N, int | None]] = {}
        self._line: ShelfLine | None = None
        self.on_add: Callable[[], None] = lambda: None

    def __len__(self) -> int:
        return len(self._notes)

    def keep_on(self, line: ShelfLine) -> None:
        """Keep the notes on ``line``, and go on with those that are there."""
        new = [note for note, number in self._notes.values() if number is None]
        self._line = line
        for one in line.everything():
            try:
                note = self._read(one.message)
            except (KeyError, TypeError) as exc:
                logger.warning("a note cannot be read", line=line.name, error=repr(exc))
                continue
            _known, number = self._notes.get(note.key, (None, None))
            if number != one.number:
                self._notes[note.key] = (note, one.number)
        for note in new:
            self.add(note)

    def add(self, note: N) -> None:
        """Keep a note, in place of an earlier one with its key."""
        self._take_off(note.key)
        number = self._line.put(note.to_data()) if self._line is not None else None
        self._notes[note.key] = (note, number)
        self.on_add()

    def everything(self) -> list[N]:
        """The notes that no other process on the same disk has settled."""
        found = []
        for key, (note, number) in list(self._notes.items()):
            if number is not None and self._line is not None:
                if self._line.is_gone(number):
                    self._notes.pop(key, None)
                    continue
            found.append(note)
        return found

    def has(self, note: N) -> bool:
        """Whether a note still holds: neither settled, taken back nor replaced."""
        return any(one is note for one in self.everything() if one.key == note.key)

    def of(self, graph_ids: Collection[str]) -> list[N]:
        """The notes for these graphs."""
        if not any(
            note.graph_id in graph_ids for note, _n in list(self._notes.values())
        ):
            return []
        return [note for note in self.everything() if note.graph_id in graph_ids]

    def settle(self, note: N) -> None:
        """Drop a note that was carried out, unless a newer one took its place."""
        if note.key in self._notes and self._notes[note.key][0] is note:
            self._take_off(note.key)

    def forget(self, graph_ids: Iterable[str]) -> None:
        """Drop the notes for graphs that are gone for good."""
        gone = set(graph_ids)
        for key, (note, _number) in list(self._notes.items()):
            if note.graph_id in gone:
                self._take_off(key)

    def _take_off(self, key: Hashable) -> None:
        _note, number = self._notes.pop(key, (None, None))
        if number is not None and self._line is not None:
            self._line.take_off(number)


__all__ = ["Note", "Notes"]
