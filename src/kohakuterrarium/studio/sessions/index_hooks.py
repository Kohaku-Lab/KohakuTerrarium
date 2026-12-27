"""Keep saved-session index sidecars synchronized with live stores.

Each live SessionStore receives a debounced :class:`SessionIndexHook`, allowing
activity, preview, and status fields to update without explicit reconciliation.
Who starts or resumes a session attaches its hook; :func:`follow` attaches one to the
stores that an engine makes itself when it joins or splits graphs.
"""

import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.session.readonly.target import SUCCESSOR_KEY
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.persistence.session_index import (
    SessionIndexHook,
    open_session_index,
)
from kohakuterrarium.studio.persistence.session_index.refresh import list_again
from kohakuterrarium.studio.persistence.viewer.paths import listing_folder
from kohakuterrarium.terrarium.session.observers import observe_session_stores
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


# Session stop receives this registry to flush and detach each live hook.
_session_index_hooks: dict[str, SessionIndexHook] = {}
_attaching = threading.RLock()

_FOLLOWED = "_kt_index_follower"
# Files are read and hooks attached here, not on the loop that joins the graphs.
_reader = ThreadPoolExecutor(1, thread_name_prefix="kt-joined-rows")


def attach(sid: str, store: SessionStore) -> None:
    """Bind a debounced hook to ``store`` for the index of the folder its file is in.

    Best-effort: a failure here doesn't break the session — the
    startup reconcile + ``?refresh=true`` paths still keep the
    sidecar honest, just with a delay.  Idempotent on ``sid``: a hook that
    follows ``store`` already stays, and hears that the session changed;
    one of another store is detached first.
    """
    try:
        with _attaching:
            index = open_session_index(listing_folder(store.path))
            existing = _session_index_hooks.get(sid)
            if existing is not None and existing.follows(store, index):
                existing.changed()
                return
            if existing is not None:
                del _session_index_hooks[sid]
                try:
                    existing.detach()
                except Exception as exc:  # noqa: BLE001
                    logger.warning(
                        "prior index-hook detach failed", error=str(exc), exc_info=True
                    )
            _session_index_hooks[sid] = SessionIndexHook(store, index)
    except Exception as exc:  # noqa: BLE001
        logger.warning(
            "session-index hook attach failed", error=str(exc), exc_info=True
        )


def detach(sid: str) -> None:
    """Write the last state of a session's row and stop following it (blocking)."""
    hook = _session_index_hooks.pop(sid, None)
    if hook is None:
        return
    try:
        try:
            hook.flush()
        finally:
            hook.detach()
    except Exception as exc:  # noqa: BLE001 - the session itself has ended
        logger.warning(
            "Failed to detach session-index hook",
            session_id=sid,
            error=str(exc),
            exc_info=True,
        )


def follow(engine: Any) -> None:
    """Keep the rows right of sessions whose graphs ``engine`` changes; idempotent.

    The row follows who is in the session. Once a graph is saved in a store of another
    graph's session, that store gets a hook, and the sessions it came from are read
    again, which are then part of it.
    """
    if engine is None or hasattr(engine, _FOLLOWED):
        return
    given: dict[str, Any] = {}
    left: set[Path] = set()

    def new(graph_id: str, store: Any) -> None:
        before = given.get(graph_id)
        if before is not None and before is not store:
            left.add(Path(before.path))
        if isinstance(store, SessionStore):
            given[graph_id] = store

    def gone(graph_id: str, _store: Any) -> None:
        if (before := given.pop(graph_id, None)) is not None:
            left.add(Path(before.path))

    def saved(graph_id: str, store: Any) -> None:
        hook = _session_index_hooks.get(graph_id)
        if hook is not None and hook.follows(store):
            hook.changed()
        elif isinstance(store, SessionStore) and (
            store.meta.get("merged_at") or store.meta.get("split_at")
        ):
            _reader.submit(_show_made, graph_id, store)
        if left:
            _reader.submit(_renew, left)

    setattr(engine, _FOLLOWED, new)
    there = observe_session_stores(engine, new, saved=saved, gone=gone)
    for graph_id, store in list(there.items()):
        new(graph_id, store)


def _show_made(graph_id: str, store: SessionStore) -> None:
    """Give a session that was joined or split off its row, and a hook while it runs."""
    if getattr(store, "_closed", False):
        list_again(Path(store.path))
        return
    with _attaching:
        hook = _session_index_hooks.get(graph_id)
        if hook is None or not hook.follows(store):
            attach(graph_id, store)


def _renew(left: set[Path]) -> None:
    """Read those sessions of ``left`` again whose successor is complete."""
    for path in list(left):
        try:
            marker = read_session_meta(path, keys=(SUCCESSOR_KEY,)).get(SUCCESSOR_KEY)
        except Exception as exc:  # noqa: BLE001 - a removed file has no row to renew
            logger.debug("Left session not read", path=str(path), error=str(exc))
            marker = None
        if isinstance(marker, dict) and marker.get("state") == "pending":
            continue
        left.discard(path)
        if marker:
            list_again(path)


def registry() -> dict[str, Any]:
    """The index hook of each running session, by session id."""
    return _session_index_hooks
