"""What a creature has read at another place, kept here for the next line."""

from pathlib import Path
from typing import Any

from kohakuterrarium.utils.file.guard import MAX_KEPT_READS, FileReadState


class ReadsThere(FileReadState):
    """The record of reads whose paths are of another computer.

    They are carried and saved as they came; nothing looks for them on this disk.
    """

    def __init__(self) -> None:
        super().__init__()
        self._rows: dict[str, list[Any]] = {}

    def take(self, rows: list[list[Any]]) -> None:
        """Add what the other side told."""
        for row in rows:
            self._rows.pop(row[0], None)
            self._rows[row[0]] = row
        while len(self._rows) > MAX_KEPT_READS:
            del self._rows[next(iter(self._rows))]
        if rows and self.on_read is not None:
            self.on_read()

    def record_read(
        self, path: str, mtime_ns: int, partial: bool, timestamp: float
    ) -> None:
        """A file of this computer is none of there."""

    def rows(self, folder: str | Path = "/") -> list[list[Any]]:
        return list(self._rows.values())

    def load(self, rows: Any, folder: str | Path) -> None:
        newer, self._rows = self._rows, {}
        for row in rows if isinstance(rows, list) else ():
            if isinstance(row, list) and len(row) == 5:
                self._rows[str(row[0])] = row
        for path, row in newer.items():
            self._rows.pop(path, None)
            self._rows[path] = row

    def clear(self) -> None:
        super().clear()
        self._rows.clear()


__all__ = ["ReadsThere"]
