"""Keep the words of all saved sessions current in the index (blocking)."""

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

    Those active last go first, until ``seconds`` are over. With any time at least one
    is read; of a session that went on only what is new.
    """
    due = [
        (index, row)
        for index, row in joined.placed(every_file=True)
        if not row.get("damage") and not _is_current(index, row)
    ]
    if not seconds:
        return len(due)
    due.sort(key=lambda one: one[1].get("last_active") or "", reverse=True)
    until = time.monotonic() + seconds
    done = 0
    for index, row in due:
        if done and time.monotonic() >= until:
            break
        _read(index, row)
        done += 1
    return len(due) - done


def _stamp(row: dict[str, Any]) -> list[Any]:
    return [row.get("file_mtime"), row.get("file_size")]


def _is_current(index: SessionIndex, row: dict[str, Any]) -> bool:
    known = index.known_said(row["filename"])
    return known is not None and known["stamp"] == _stamp(row)


def _read(index: SessionIndex, row: dict[str, Any]) -> None:
    """Read on in one session; an unreadable one is tried again once it changed."""
    known = index.known_said(row["filename"])
    after = known["after"] if known else {}
    path = index.path_of(row["filename"])
    try:
        said = read_said(path, after)
    except (SessionNotReadyError, FileNotFoundError) as exc:
        logger.debug("Words not read", path=str(path), error=str(exc))
        return
    except Exception as exc:  # noqa: BLE001 - one session never hides the others
        logger.warning("Words not read", path=str(path), error=str(exc), exc_info=True)
        said = SaidSince([], after)
    index.keep_said(row["filename"], _stamp(row), said, known)


__all__ = ["collect_said"]
