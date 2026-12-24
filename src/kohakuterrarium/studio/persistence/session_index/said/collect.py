"""Keep the words of all saved sessions current in the index (blocking)."""

import math
import time
from typing import Any

from kohakuterrarium.session.errors import SessionNotReadyError
from kohakuterrarium.studio.persistence.session_index.joined import JoinedIndex
from kohakuterrarium.studio.persistence.session_index.said.blocks import (
    SaidSince,
    read_said,
)
from kohakuterrarium.studio.persistence.session_index.store import SessionIndex
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


def collect_said(joined: JoinedIndex, *, seconds: float) -> int:
    """Read what was said in the sessions ``joined`` lists; returns how many are left.

    Those active last go first, until ``seconds`` are over; the next call goes on from
    there. Of a session that went on only what is new is read.
    """
    due = due_files(joined)
    if not seconds:
        return len(due)
    until = time.monotonic() + seconds
    done = 0
    for index, row in due:
        if not read_on(index, row, until=until):
            break
        done += 1
        if time.monotonic() >= until:
            break
    return len(due) - done


def due_files(joined: JoinedIndex) -> list[tuple[SessionIndex, dict[str, Any]]]:
    """The session files whose words are not all read, those active last first."""
    due = [
        (index, row)
        for index, row in joined.placed(every_file=True)
        if not row.get("damage") and not _is_current(index, row)
    ]
    due.sort(key=lambda one: one[1].get("last_active") or "", reverse=True)
    return due


def _stamp(row: dict[str, Any]) -> list[Any]:
    return [row.get("file_mtime"), row.get("file_size")]


def _is_current(index: SessionIndex, row: dict[str, Any]) -> bool:
    known = index.known_said(row["filename"])
    return known is not None and known["stamp"] == _stamp(row)


def read_on(
    index: SessionIndex, row: dict[str, Any], *, until: float = math.inf
) -> bool:
    """Read on in one session until the time ``until``; whether nothing more is to do now.

    An unreadable session is tried again once it changed.
    """
    known = index.known_said(row["filename"])
    after = known["after"] if known else {}
    path = index.path_of(row["filename"])
    try:
        said = read_said(path, after, until=until)
    except (SessionNotReadyError, FileNotFoundError) as exc:
        logger.debug("Words not read", path=str(path), error=str(exc))
        return True
    except Exception as exc:  # noqa: BLE001 - one session never hides the others
        logger.warning("Words not read", path=str(path), error=str(exc), exc_info=True)
        said = SaidSince([], after)
    # Without the stamp of the file the rest stays due.
    index.keep_said(row["filename"], _stamp(row) if said.whole else [], said, known)
    # Nothing is kept of a session that left the index meanwhile.
    return said.whole or index.known_said(row["filename"]) == known


__all__ = ["collect_said", "due_files", "read_on"]
