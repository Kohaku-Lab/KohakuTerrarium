"""What each creature did here: the files it read and the paths it was told about."""

from pathlib import Path
from typing import Any

from kohakuterrarium.utils.file.guard import FileReadState, PathBoundaryGuard

ROOT = Path("/")


class CreatureState:
    """The memory of one creature, or of one of its sub-agents, on this line."""

    def __init__(self) -> None:
        self.reads = FileReadState()
        self._told: dict[str, tuple] = {}
        self._guards: dict[tuple[str, str], PathBoundaryGuard] = {}
        self._allowed: set[str] = set()

    def guard(self, folder: str, mode: str) -> PathBoundaryGuard:
        """The guard for ``folder``, which notes each path outside once."""
        key = (folder, mode)
        if key not in self._guards:
            guard = self._guards[key] = PathBoundaryGuard(folder, mode)
            for path in self._allowed:
                guard.allow_session_path(path)
        return self._guards[key]

    def allow(self, path: str) -> None:
        """Let the creature read a file of KT's own, whatever the guard says."""
        self._allowed.add(path)
        for guard in self._guards.values():
            guard.allow_session_path(path)

    def news(self) -> list[list[Any]]:
        """The reads KT has not heard of, to send them again on a new line."""
        rows = [row for row in self.reads.rows(ROOT) if self._told.get(row[0]) != row]
        self._told.update((row[0], row) for row in rows)
        return rows


CREATURES: dict[str, CreatureState] = {}


def creature(who: str) -> CreatureState:
    """The state of ``who``, made at its first call."""
    return CREATURES.setdefault(who, CreatureState())


def remember(who: str, rows: list[list[Any]]) -> None:
    """Take in what ``who`` had read on an earlier line."""
    state = creature(who)
    state.reads.load(rows, ROOT)
    state.news()


def forget(who: str) -> None:
    """The creature is gone, or begins anew."""
    CREATURES.pop(who, None)


__all__ = ["CREATURES", "CreatureState", "creature", "forget", "remember"]
