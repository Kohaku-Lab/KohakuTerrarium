"""What the user decided about workers by name, kept for as long as it holds."""

import time
from collections.abc import Collection
from typing import Any

from kohakuterrarium.laboratory.delivery.shelf import ShelfLine


class NamedMachines:
    """One note per worker name; after :meth:`keep_on` the notes are on disk too.

    A note holds for the machine it was made for: another one that takes the name is
    not meant, where both are known.
    """

    def __init__(self) -> None:
        self._notes: dict[str, dict[str, Any]] = {}
        self._numbers: dict[str, int] = {}
        self._line: ShelfLine | None = None

    def keep_on(self, line: ShelfLine) -> None:
        """Keep the notes on ``line``, and go on with those that are there."""
        new = {n: note for n, note in self._notes.items() if n not in self._numbers}
        self._notes, self._numbers, self._line = {}, {}, line
        for one in line.everything():
            if name := str(one.message.get("name") or ""):
                self._notes[name], self._numbers[name] = one.message, one.number
        for name, note in new.items():
            self._keep(name, note)

    def add(self, name: str, machine: str = "") -> None:
        """Make the note for ``name``, of now."""
        self._keep(name, {"name": name, "machine": machine, "at": time.time()})

    def remove(self, name: str) -> bool:
        """Drop the note for ``name``; whether there was one."""
        number = self._numbers.pop(name, None)
        if number is not None and self._line is not None:
            self._line.take_off(number)
        return self._notes.pop(name, None) is not None

    def since(self) -> dict[str, float]:
        """The names with a note, and when each was made."""
        return {name: float(one.get("at") or 0) for name, one in self._notes.items()}

    def holds(self, name: str, machine: str = "") -> bool:
        """Whether there is a note for this worker."""
        note = self._notes.get(name)
        meant = str((note or {}).get("machine") or "")
        return note is not None and (not meant or not machine or meant == machine)

    def had_by(self, name: str) -> str | None:
        """The machine that the note for ``name`` was made for, empty when that is not
        known; None without a note."""
        note = self._notes.get(name)
        return None if note is None else str(note.get("machine") or "")

    def ids(self) -> set[str]:
        """The machines that the notes were made for, where that is known."""
        return {str(note.get("machine") or "") for note in self._notes.values()} - {""}

    def means(self, name: str, machine: str) -> bool:
        """Whether there is a note for this machine under any name, or for ``name``
        where the machine of either is not known."""
        return machine in self.ids() or self.holds(name, machine)

    def keep_only(self, names: Collection[str]) -> None:
        """Drop every note but those for ``names``."""
        for name in self._notes.keys() - set(names):
            self.remove(name)

    def _keep(self, name: str, note: dict[str, Any]) -> None:
        self.remove(name)
        self._notes[name] = note
        if self._line is not None:
            self._numbers[name] = self._line.put(note)


__all__ = ["NamedMachines"]
