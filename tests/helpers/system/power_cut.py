"""A disk that keeps of a SQLite file only what it was told to wait for."""

import os
from pathlib import Path
from typing import NamedTuple


class Left(NamedTuple):
    """What a power cut at one moment leaves of a file and its write-ahead log."""

    database: bytes
    log: bytes

    def put_at(self, path: Path) -> Path:
        """Have ``path`` be the file that is found after the cut."""
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(self.database)
        Path(f"{path}-wal").write_bytes(self.log)
        return path


class Disk:
    """Watches one file; a commit that nobody waited for is lost in :meth:`cut`."""

    def __init__(self, path: Path | str, monkeypatch) -> None:
        self._path, self._wal = Path(path), Path(f"{path}-wal")
        self._kept = b""
        self._fsync = os.fsync
        monkeypatch.setattr(os, "fsync", self._wait_for)

    def _wait_for(self, file: int) -> None:
        self._fsync(file)
        if self._wal.exists() and os.path.samestat(os.fstat(file), self._wal.stat()):
            self._kept = self._wal.read_bytes()

    def cut(self) -> Left:
        return Left(self._path.read_bytes(), self._kept)
