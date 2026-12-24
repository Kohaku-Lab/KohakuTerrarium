"""What a store has written: the write-ahead log of its file."""

from pathlib import Path
from typing import Any


def _frames(store: Any) -> tuple[int, list[int]]:
    """Bytes of one frame, and of each frame the database size it commits, or 0."""
    data = Path(f"{store.path}-wal").read_bytes()
    size = int.from_bytes(data[8:12], "big") + 24
    ends = range(32, len(data) - size + 1, size)
    return size, [int.from_bytes(data[at + 4 : at + 8], "big") for at in ends]


def wal_frames(store: Any) -> int:
    """Pages written since the last checkpoint."""
    return len(_frames(store)[1])


def wal_bytes(store: Any) -> int:
    size, frames = _frames(store)
    return size * len(frames)


def wal_commits(store: Any) -> int:
    """Commits since the last checkpoint."""
    return sum(map(bool, _frames(store)[1]))
