"""Find the open store of a running session by the names a client uses for it."""

from collections.abc import Mapping
from pathlib import Path
from typing import Any

from kohakuterrarium.errors import NotFoundError
from kohakuterrarium.session.files import normalize_session_stem
from kohakuterrarium.session.store import SessionStore


class SessionNotLiveError(NotFoundError):
    """No running session of the asked node has this name."""


def open_store_entry(engine: Any, name: str) -> tuple[str, SessionStore] | None:
    """The open ``(graph_id, store)`` of a running session.

    ``name`` is a graph id, or the stem of the session's file. Autosession files
    are named by creature id, so the two differ.
    """
    return _entry_in(getattr(engine, "_session_stores", {}) or {}, name)


def restoring_store_entry(engine: Any, name: str) -> tuple[str, SessionStore] | None:
    """Like :func:`open_store_entry`, of a session that is just being resumed."""
    return _entry_in(getattr(engine, "_restoring_stores", {}), name)


def _entry_in(
    stores: Mapping[str, SessionStore], name: str
) -> tuple[str, SessionStore] | None:
    store = stores.get(name)
    if store is not None and not getattr(store, "_closed", False):
        return name, store
    for graph_id, candidate in list(stores.items()):
        if getattr(candidate, "_closed", False):
            continue
        path = getattr(candidate, "_path", None)
        if path and normalize_session_stem(Path(path)) == name:
            return graph_id, candidate
    return None


def require_open_store(engine: Any, name: str) -> tuple[str, SessionStore]:
    """Like :func:`open_store_entry`, or :class:`SessionNotLiveError`."""
    entry = open_store_entry(engine, name)
    if entry is None:
        raise SessionNotLiveError(f"Session is not running: {name}")
    return entry


__all__ = [
    "SessionNotLiveError",
    "open_store_entry",
    "require_open_store",
    "restoring_store_entry",
]
