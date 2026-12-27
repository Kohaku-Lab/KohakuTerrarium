"""End a conversation that does not run."""

from collections.abc import Callable
from pathlib import Path

from kohakuterrarium.session.machines.told import changed_here
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.persistence.teams.teams import parts_of
from kohakuterrarium.studio.sessions.live.registry import live_sessions


def end_saved(path: Path, find: Callable[[str], Path | None]) -> list[str]:
    """End every part of the session's team, rolling back partial marker writes.

    ``find`` gives the file of a part by its name. None of them comes back by itself
    any more. Gives the names of the parts (requires blocking).
    """
    parts = [part for part in parts_of(path, find) if part.path]
    updated: list[tuple[Path, bool, str]] = []
    try:
        for part in parts:
            store = SessionStore(part.path)
            try:
                was_open = bool(store.meta.get("conversation_open"))
                status = str(store.meta.get("status") or "running")
                updated.append((part.path, was_open, status))
                _mark(store, False, "completed")
            finally:
                store.close(update_status=False)
    except Exception:
        for member, was_open, status in reversed(updated):
            store = SessionStore(member)
            try:
                _mark(store, was_open, status)
            finally:
                store.close(update_status=False)
        raise
    for member, _open, _status in updated:
        live_sessions().remove(member)
    return [part.name for part in parts]


def _mark(store: SessionStore, is_open: bool, status: str) -> None:
    store.set_conversation_open(is_open)
    store.update_status(status)
    changed_here(store.meta, "conversation_open", "status")
    store.checkpoint()


__all__ = ["end_saved"]
