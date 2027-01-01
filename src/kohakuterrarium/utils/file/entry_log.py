"""A numbered, append-only file of entries, read in memory."""

import json
from pathlib import Path
from typing import Any

from kohakuterrarium.utils.file.atomic import open_to_read, read_all, write_atomic
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


class EntryLog:
    """Entries with a rising ``seq``, one JSON line each.

    A file longer than ``keep`` entries by half is cut to ``keep`` when it is opened.
    A line that was cut by a crash is skipped.
    """

    def __init__(self, path: Path, *, keep: int = 5000) -> None:
        self._path = path
        self._entries = self._read()
        if len(self._entries) > keep * 1.5:
            self._entries = self._entries[-keep:]
            lines = "".join(_line(entry) for entry in self._entries)
            write_atomic(path, lines.encode("utf-8"))

    @property
    def last_seq(self) -> int:
        return self._entries[-1]["seq"] if self._entries else 0

    def append(self, entry: dict[str, Any]) -> dict[str, Any]:
        """Store ``entry`` with the next number (requires blocking)."""
        numbered = {"seq": self.last_seq + 1, **entry}
        self._entries.append(numbered)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with open(self._path, "ab") as file:
            if file.tell() and not self._ends_with_newline():
                file.write(b"\n")
            file.write(_line(numbered).encode("utf-8"))
        return numbered

    def after(self, seq: int) -> list[dict[str, Any]]:
        """Every entry with a higher number, oldest first."""
        return [entry for entry in self._entries if entry["seq"] > seq]

    def page(self, limit: int, before: int | None = None) -> list[dict[str, Any]]:
        """The newest ``limit`` entries below the number ``before``, newest first."""
        entries = [e for e in self._entries if before is None or e["seq"] < before]
        return entries[::-1][: max(0, limit)]

    def _ends_with_newline(self) -> bool:
        with open_to_read(self._path) as file:
            file.seek(-1, 2)
            return file.read(1) == b"\n"

    def _read(self) -> list[dict[str, Any]]:
        try:
            lines = read_all(self._path).splitlines()
        except FileNotFoundError:
            return []
        entries: list[dict[str, Any]] = []
        for line in lines:
            try:
                entry = json.loads(line)
                if entry["seq"] > (entries[-1]["seq"] if entries else 0):
                    entries.append(entry)
            except (KeyError, TypeError, ValueError):
                logger.warning("Entry skipped, it cannot be read", path=str(self._path))
        return entries


def _line(entry: dict[str, Any]) -> str:
    return json.dumps(entry, ensure_ascii=False, default=str) + "\n"


__all__ = ["EntryLog"]
