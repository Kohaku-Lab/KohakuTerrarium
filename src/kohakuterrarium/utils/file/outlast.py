"""Have what was written outlast a power cut."""

import os
from pathlib import Path

from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


def force_to_disk(path: Path) -> bool:
    """Wait until the disk has all of ``path``; False when it refuses (requires blocking)."""
    try:
        file = os.open(path, os.O_RDWR | getattr(os, "O_BINARY", 0))
    except FileNotFoundError:
        return True
    except OSError as error:
        logger.warning("File not forced to disk", path=str(path), error=str(error))
        return False
    try:
        os.fsync(file)
    except OSError as error:
        logger.warning("File not forced to disk", path=str(path), error=str(error))
        return False
    finally:
        os.close(file)
    return True


def force_commits_to_disk(database: str | Path) -> bool:
    """Have every commit to a SQLite file outlast a power cut (requires blocking).

    In WAL mode a commit is only handed to the system, which writes it seconds later.
    Without a WAL SQLite itself waits for the disk. The database file is not opened:
    closing it would drop the locks that this process has on it.
    """
    return force_to_disk(Path(f"{database}-wal"))


__all__ = ["force_commits_to_disk", "force_to_disk"]
