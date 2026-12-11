"""Durable workspace move metadata and history."""

import asyncio
from collections.abc import Callable
from pathlib import Path
from typing import Any

from kohakuterrarium.errors import WorkspaceMoveError
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.session.readonly.view import SessionReadView
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.lifecycle.open import open_owned_store
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

PENDING_KEY = "workspace_move_pending"
FAILURE_KEY = "workspace_move_failure"


def was_notified(store: SessionStore, agent: str, pwd: str) -> bool:
    last = None
    for event in store.get_event_fields(agent, frozenset({"type", "pwd"})):
        if event.get("type") == "workspace_moved":
            last = event
    return last is not None and last.get("pwd") == pwd


def commit_workspace_move(
    store: SessionStore, pwd: str, updates: dict[str, Any], notes: dict[str, str]
) -> dict[str, dict]:
    updates = {**updates, "pwd": pwd, PENDING_KEY: None, FAILURE_KEY: None}
    if "workspace_resume_state" in store.meta:
        updates["workspace_resume_state"] = None
    with store._flush.lock:
        store.flush()
        events = [
            store.prepare_workspace_move(name, {"notice": note, "pwd": pwd})
            for name, note in notes.items()
        ]
        if events:
            store.events.put_many(events)
        try:
            store.meta.put_many(list(updates.items()))
        except Exception:
            for key, _ in events:
                try:
                    store.events.delete(key)
                except Exception:
                    logger.warning(
                        "Could not remove uncommitted move event",
                        key=key,
                        exc_info=True,
                    )
            raise
        for key, event in events:
            try:
                store.finish_workspace_move(key, event)
            except Exception:
                logger.warning(
                    "Could not publish committed workspace event",
                    key=key,
                    exc_info=True,
                )
        return {event["agent"]: event for _, event in events}


def record_failure(store: SessionStore, exc: Exception) -> dict:
    error = {
        "code": (
            exc.code if isinstance(exc, WorkspaceMoveError) else "pwd_change_failed"
        ),
        "detail": str(exc),
    }
    if not store._closed:
        store.meta.put_many([(PENDING_KEY, None), (FAILURE_KEY, error)])
    return error


def read_resume_workspace_meta(
    path: Path, *, preview: Callable, reader=read_session_meta
) -> dict:
    """Read the workspace that a pending move would leave on resume."""
    meta = reader(path)
    if pwd := meta.get(PENDING_KEY):
        try:
            with SessionReadView(path) as view:
                return preview(meta, dict(view.items("state")), pwd)
        except Exception:
            logger.warning(
                "Could not preview pending workspace move",
                path=str(path),
                exc_info=True,
            )
    return meta


def _settle(store: SessionStore, apply: Callable) -> None:
    if pwd := store.meta.get(PENDING_KEY):
        try:
            apply(store, pwd)
        except Exception as exc:
            logger.warning(
                "Saved workspace move failed", path=store.path, exc_info=True
            )
            record_failure(store, exc)


async def settle_stopped_path(path: Path, apply: Callable) -> None:
    """Settle a pending move using a privately owned writer."""
    store = await open_owned_store(SessionStore, path, writer_lock=True)
    try:
        await store.run(_settle, store, apply)
    finally:
        await asyncio.to_thread(store.close, update_status=False)
