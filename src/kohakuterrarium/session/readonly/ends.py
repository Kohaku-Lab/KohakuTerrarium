"""How much a session file has recorded."""

from collections.abc import Mapping
from pathlib import Path

from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.events.append import HOOK_TIMING
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


def saved_event_ends(path: str | Path) -> dict[str, int] | None:
    """How many events each namespace of a session file has. Reads the file.

    None when it cannot be read.
    """
    try:
        store = SessionStore.open_readonly(path)
    except Exception as exc:
        logger.warning("session events not counted", path=str(path), error=str(exc))
        return None
    try:
        return store.event_ends()
    finally:
        store.close(update_status=False)


def has_more_than(path: str | Path, known: Mapping[str, int]) -> bool:
    """Whether a session file went on after its first ``known`` events.

    Timings do not count: stopping a session records some. Reads the file.
    """
    store = SessionStore.open_readonly(path)
    try:
        return any(
            event.get("type") != HOOK_TIMING
            for name in store.event_ends()
            for event in store.get_events_from_seq(name, known.get(name, 0))
        )
    finally:
        store.close(update_status=False)


__all__ = ["has_more_than", "saved_event_ends"]
