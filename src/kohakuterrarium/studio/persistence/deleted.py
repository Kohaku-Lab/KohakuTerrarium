"""Which sessions the user deleted from a folder, for who remembers one of them.

A file in the folder has a line for each: a fingerprint of the session's id, which tells
nothing to who does not know the id.
"""

import hashlib
import threading
from collections.abc import Iterable
from pathlib import Path

from kohakuterrarium.utils.file.atomic import open_to_read
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

DELETED_FILE = ".deleted-sessions"

_lock = threading.Lock()


def note_deleted(session_dir: Path, session_ids: Iterable[str]) -> None:
    """Note that the user deletes these sessions (blocking).

    One whose file is there again counts as saved, whatever is noted.
    """
    path = session_dir / DELETED_FILE
    with _lock:
        try:
            known = _noted(path)
            lines = {_line(one) for one in session_ids if one} - known
            if lines:
                session_dir.mkdir(parents=True, exist_ok=True)
                with path.open("a", encoding="ascii", newline="\n") as file:
                    file.write("".join(f"{line}\n" for line in sorted(lines)))
        except OSError as error:
            logger.warning(
                "It is not noted that a session was deleted",
                path=str(path),
                error=str(error),
            )


def deleted_among(session_dir: Path, session_ids: Iterable[str]) -> set[str]:
    """Those of ``session_ids`` that the user deleted from this folder (blocking)."""
    path = session_dir / DELETED_FILE
    try:
        known = _noted(path)
    except OSError as error:
        logger.warning(
            "Deleted sessions are not known", path=str(path), error=str(error)
        )
        return set()
    return {one for one in session_ids if _line(one) in known}


def _noted(path: Path) -> set[str]:
    try:
        with open_to_read(path, encoding="ascii") as file:
            return set(file.read().split())
    except FileNotFoundError:
        return set()


def _line(session_id: str) -> str:
    return hashlib.sha256(session_id.encode("utf-8")).hexdigest()[:32]


__all__ = ["DELETED_FILE", "deleted_among", "note_deleted"]
