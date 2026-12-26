"""Scope Studio session metadata and stores to each runtime.

Everything that reaches an engine of this computer has that engine as its registry
anchor; the metadata of sessions on other machines is kept there too. A service
without an engine is its own anchor. Registries are created lazily on first use.
"""

from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING, Any
from weakref import WeakKeyDictionary

from kohakuterrarium.session.files import session_key
from kohakuterrarium.studio._runtime import host_engine_or_none
from kohakuterrarium.terrarium.channels.channels import register_merge_listener
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.session.store import SessionStore

logger = get_logger(__name__)


class StudioSessionRegistry:
    """Per-runtime session bookkeeping the engine doesn't store.

    ``meta`` holds studio-tier metadata captured at start time
    (config_path / pwd / created_at / remote on_node cache);
    ``stores`` maps ``session_id`` (graph_id) to the attached
    :class:`SessionStore`; ``starting`` has the names of teams that
    other machines are starting.
    """

    __slots__ = ("meta", "stores", "starting")

    def __init__(self) -> None:
        self.meta: dict[str, dict[str, Any]] = {}
        self.stores: dict[str, "SessionStore"] = {}
        self.starting: set[str] = set()


# Slotted or frozen anchors use weak fallback storage so dead runtimes release state.
_FALLBACK: "WeakKeyDictionary[Any, StudioSessionRegistry]" = WeakKeyDictionary()


def registry_for(runtime) -> StudioSessionRegistry:
    """Return (lazily creating) the session registry for ``runtime``.

    ``runtime`` may be a raw :class:`Terrarium`, a
    :class:`LocalTerrariumService`, or a multi-node service — the
    anchor resolution guarantees one registry per scope regardless of
    which form a caller holds.
    """
    engine = host_engine_or_none(runtime)
    # Empty Terrarium instances are falsy because they define ``__len__``.
    anchor = runtime if engine is None else engine
    reg = getattr(anchor, "_studio_sessions", None)
    if isinstance(reg, StudioSessionRegistry):
        return reg
    try:
        reg = _FALLBACK.get(anchor)
    except TypeError:  # Non-weak-referenceable anchors require attribute storage.
        reg = None
    if reg is not None:
        return reg
    reg = StudioSessionRegistry()
    try:
        anchor._studio_sessions = reg
    except (AttributeError, TypeError):
        _FALLBACK[anchor] = reg
    return reg


def meta_for(runtime) -> dict[str, dict[str, Any]]:
    """The per-runtime session-meta dict (``session_id`` → meta)."""
    return registry_for(runtime).meta


def stores_for(runtime) -> "dict[str, SessionStore]":
    """The per-runtime attached-store dict (``session_id`` → store)."""
    return registry_for(runtime).stores


def release_stale_store(runtime, path: str | Path) -> None:
    """Close a store this process still holds for ``path``, freeing its lock.

    A failed resume can leave a handle open. The session then reads as "held by
    another process" on every boot, never resumes, and cannot be deleted.
    Closing it here makes the next attempt — and a delete — succeed.

    Both registries are scanned: Studio keeps its own ``stores`` dict, while the
    engine keeps ``_session_stores``; a resume populates the engine's one first,
    so missing it would leave the file locked with nothing pointing at it.
    """
    target = session_key(path)
    engine = host_engine_or_none(runtime)
    engine_stores = getattr(engine, "_session_stores", None) if engine else None
    groups = [stores_for(runtime)]
    if isinstance(engine_stores, dict):
        groups.append(engine_stores)
    for stores in groups:
        for session_id, store in list(stores.items()):
            if store is None or getattr(store, "_closed", False):
                continue
            store_path = getattr(store, "path", "")
            if not store_path or session_key(store_path) != target:
                continue
            logger.warning(
                "releasing a session store left open by an earlier resume",
                session_id=session_id,
                path=target,
            )
            try:
                store.close(update_status=False)
            except Exception:  # noqa: BLE001 - a stale handle must not block caller
                logger.warning(
                    "stale session store close failed",
                    session_id=session_id,
                    exc_info=True,
                )
            stores.pop(session_id, None)


def get_session_meta(runtime, session_id: str) -> dict[str, Any]:
    """Read-only copy of a session's studio metadata (``{}`` if unknown)."""
    return dict(meta_for(runtime).get(session_id, {}))


def _take_joined(engine: Any, session_id: str) -> None:
    """Go on with the file of a session that another one joined, and with its name there."""
    store = getattr(engine, "_session_stores", {}).get(session_id)
    if store is None:
        return
    if session_id in (stores := stores_for(engine)):
        stores[session_id] = store
    if (known := meta_for(engine).get(session_id)) and (name := store.meta.get("name")):
        known["name"] = name


register_merge_listener(_take_joined)


def register_session_meta(
    runtime, session_id: str, entry: dict[str, Any]
) -> dict[str, Any]:
    """Register (or replace) a session's studio metadata.

    Public write accessor for adapters (e.g. the HTTP resume route's
    remote-node registration) so nothing outside the studio tier
    touches the registry dicts.  ``created_at`` defaults to the
    studio-tier UTC ISO timestamp when the caller sets none.
    Returns the live entry.
    """
    entry = dict(entry)
    entry["created_at"] = (
        entry.get("created_at") or datetime.now(timezone.utc).isoformat()
    )
    meta_for(runtime)[session_id] = entry
    return entry


def session_pwd(runtime, session_id: str) -> str | None:
    """The working folder creatures of ``session_id`` run in.

    The recorded session ``pwd`` when present, else the build folder of a
    live member on the host engine; ``None`` when neither is known.
    """
    recorded = (meta_for(runtime).get(session_id) or {}).get("pwd")
    if recorded:
        return recorded
    engine = host_engine_or_none(runtime)
    if engine is None:
        return None
    for graph in engine.list_graphs():
        if graph.graph_id != session_id:
            continue
        for creature_id in graph.creature_ids:
            build_pwd = getattr(engine.get_creature(creature_id), "build_pwd", "")
            if build_pwd:
                return build_pwd
    return None


def get_session_store(runtime, session_id: str) -> "SessionStore | None":
    """Return the SessionStore attached to ``session_id`` if any."""
    return stores_for(runtime).get(session_id)


def list_session_stores(runtime) -> "list[SessionStore]":
    """Return every live SessionStore the studio attached to ``runtime``."""
    return [s for s in stores_for(runtime).values() if s is not None]


__all__ = [
    "StudioSessionRegistry",
    "get_session_meta",
    "get_session_store",
    "list_session_stores",
    "meta_for",
    "register_session_meta",
    "registry_for",
    "session_pwd",
    "stores_for",
]
