"""Keep saved-session index sidecars synchronized with live stores.

Each live SessionStore receives a debounced :class:`SessionIndexHook`, allowing
activity, preview, and status fields to update without explicit reconciliation.
"""

from typing import Any

from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.persistence.session_index import (
    SessionIndexHook,
    open_session_index,
)
from kohakuterrarium.studio.persistence.viewer.paths import listing_folder
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


# Session stop receives this registry to flush and detach each live hook.
_session_index_hooks: dict[str, SessionIndexHook] = {}


def attach(sid: str, store: SessionStore) -> None:
    """Bind a debounced hook to ``store`` for the index of the folder its file is in.

    Best-effort: a failure here doesn't break the session — the
    startup reconcile + ``?refresh=true`` paths still keep the
    sidecar honest, just with a delay.  Idempotent on ``sid`` —
    a re-attach (e.g. cluster member adoption) detaches the prior
    hook first.
    """
    try:
        existing = _session_index_hooks.pop(sid, None)
        if existing is not None:
            try:
                existing.detach()
            except Exception as exc:  # noqa: BLE001
                logger.warning(
                    "prior index-hook detach failed", error=str(exc), exc_info=True
                )
        index = open_session_index(listing_folder(store.path))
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


def registry() -> dict[str, Any]:
    """The index hook of each running session, by session id."""
    return _session_index_hooks
