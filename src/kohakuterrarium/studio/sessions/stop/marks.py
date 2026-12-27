"""Mark the files of a session as paused or ended, and put the marks back."""

from pathlib import Path
from typing import Any

from kohakuterrarium.session.files import session_key
from kohakuterrarium.session.machines.told import changed_here
from kohakuterrarium.session.readonly.target import current_file
from kohakuterrarium.session.run_state import (
    STOP_USER,
    read_lifecycle,
    set_lifecycle,
    stop_reason,
)
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# What a file said before it was marked: whether it was open, and its status.
Mark = tuple[bool, str]


def read_mark(store: SessionStore) -> Mark:
    return (
        bool(store.meta.get("conversation_open")),
        str(store.meta.get("status") or "running"),
    )


def set_mark(store: SessionStore, mark: Mark) -> None:
    is_open, status = mark
    store.set_conversation_open(is_open)
    store.update_status(status)
    changed_here(store.meta, "conversation_open", "status")
    store.checkpoint(hold=True)


def stopped_mark(*, end_conversation: bool) -> Mark:
    """A paused conversation stays open; an ended one is closed and completed."""
    return (False, "completed") if end_conversation else (True, "paused")


def host_copies(
    session_ids: list[str],
    meta: dict[str, dict[str, Any]],
    mirror_dir: Path,
    *,
    live_store: SessionStore | None = None,
) -> list[Path]:
    """Each distinct saved copy of the sessions on this machine, but the live one."""
    seen = {session_key(live_store.path)} if live_store is not None else set()
    copies: list[Path] = []
    for session_id in session_ids:
        resumed_from = str((meta.get(session_id) or {}).get("resumed_from") or "")
        for candidate in (resumed_from, str(mirror_dir / f"{session_id}.kohakutr")):
            if not candidate or not (file := current_file(candidate)).is_file():
                continue
            key = session_key(candidate)
            if key not in seen:
                seen.add(key)
                copies.append(file)
    return copies


def mark_copies(paths: list[Path], mark: Mark) -> list[tuple[Path, Mark]]:
    """Mark saved copies and return what they said; a failure puts all back."""
    before: list[tuple[Path, Mark]] = []
    try:
        for path in paths:
            if not path.is_file():
                continue
            store = SessionStore.open_readonly(path)
            try:
                original = read_mark(store)
            finally:
                store.close(update_status=False)
            _mark_copy(path, mark)
            before.append((path, original))
    except Exception:
        restore_copies(before)
        raise
    return before


def note_stopped(paths: list[Path]) -> None:
    """Have the files of sessions that nobody runs say that the user stopped them."""
    for path in paths:
        if not path.is_file():
            continue
        try:
            store = SessionStore(path)
            try:
                if stop_reason(read_lifecycle(store)) != STOP_USER:
                    set_lifecycle(store, live=False, stop_reason=STOP_USER)
            finally:
                store.close(update_status=False)
        except Exception as exc:  # noqa: BLE001 - the stop itself holds
            logger.warning("stop not noted", path=str(path), error=str(exc))


def restore_copies(before: list[tuple[Path, Mark]]) -> None:
    for path, mark in reversed(before):
        _mark_copy(path, mark)


def _mark_copy(path: Path, mark: Mark) -> None:
    if not path.is_file():
        return
    store = SessionStore(path)
    try:
        set_mark(store, mark)
    finally:
        store.close(update_status=False)


__all__ = [
    "Mark",
    "host_copies",
    "mark_copies",
    "note_stopped",
    "read_mark",
    "restore_copies",
    "set_mark",
    "stopped_mark",
]
