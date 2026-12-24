"""Whether a session file alone holds the whole session (blocking)."""

import errno
from pathlib import Path

from kohakuterrarium.session.vault.read import wal_path


def needs_its_log(path: Path) -> bool:
    """Whether some of the session is only in the write-ahead log beside the file."""
    try:
        return wal_path(path).stat().st_size > 0
    except FileNotFoundError:
        return False


def require_whole(path: Path) -> None:
    """Raise ``OSError`` unless ``path`` can be moved or sent without its log.

    A closed store leaves a log behind when the disk had no room to fold it in.
    """
    if needs_its_log(path):
        raise OSError(errno.EIO, "The session was not written completely", str(path))


__all__ = ["needs_its_log", "require_whole"]
