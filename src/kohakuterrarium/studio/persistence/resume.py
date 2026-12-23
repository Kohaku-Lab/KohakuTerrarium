"""Saved-session resume — Studio wiring layer.

Engine primitives reconstruct creatures and attach saved stores. This Studio
layer adds lifecycle metadata, returns a ``Session`` handle, and provides a
shared migration announcement for CLI and HTTP callers.
"""

import asyncio
import os
from collections.abc import Collection
from pathlib import Path

from kohakuterrarium.errors import SessionNotFoundError
from kohakuterrarium.session.migrations import (
    MAX_SUPPORTED_VERSION,
    discover_versions,
    path_for_version,
)
from kohakuterrarium.session.resume.resume import _open_store_with_migration
from kohakuterrarium.session.resume.images import MissingImagesPolicy
from kohakuterrarium.session.resume.target import resolve_resume_path
from kohakuterrarium.studio.sessions.handles import Session
from kohakuterrarium.studio.sessions import index_hooks as _index_hooks
from kohakuterrarium.studio.sessions import live as _live
from kohakuterrarium.studio.sessions import summary as _summary
from kohakuterrarium.studio.sessions.live.run_classes import (
    apply_run_classes,
    read_run_classes,
)
from kohakuterrarium.studio.sessions.lifecycle import (
    _build_session_handle,
    now_iso as _now_iso,
)
from kohakuterrarium.studio.sessions.registry import meta_for, stores_for
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.terrarium import TerrariumService
from kohakuterrarium.studio._runtime import as_engine

logger = get_logger(__name__)


def announce_migration_if_needed(path: Path) -> None:
    """Announce when resume will create a migrated session file.

    Migration remains the responsibility of the session resume layer; this
    function only makes the additional versioned file visible to the user.
    """
    candidates = discover_versions(path)
    if not candidates:
        return
    best_version, best_path = candidates[0]
    if best_version >= MAX_SUPPORTED_VERSION:
        return
    target = path_for_version(best_path, MAX_SUPPORTED_VERSION)
    logger.info(
        "Upgrading session format",
        source=str(best_path),
        source_version=best_version,
        target=str(target),
        target_version=MAX_SUPPORTED_VERSION,
    )
    print(
        f"[session.migration] upgrading {best_path.name} -> {target.name}",
    )


async def resume_session(
    service: "TerrariumService",
    path: Path | str,
    *,
    pwd_override: str | None = None,
    workspace_overrides: dict[str, str] | None = None,
    llm: str | None = None,
    restore_runs: bool = True,
    missing_images: MissingImagesPolicy = "warn",
    image_repair_confirmation: str | None = None,
    closed_members: Collection[str] = (),
) -> Session:
    """Adopt a saved session and register it with Studio lifecycle state.

    The returned handle is indistinguishable from a freshly started session to
    Studio listing and lookup APIs. With ``restore_runs``, creatures whose run
    record says ``stopped`` are stopped again after adoption. ``closed_members`` are
    creatures that may not resume in their saved folder.
    """
    engine = as_engine(service)
    path = Path(path)
    # Reject missing paths before the resume layer can create an empty SQLite
    # file as a side effect of opening it.
    if not path.exists() and not discover_versions(path):
        raise SessionNotFoundError(f"Session not found: {path}")
    path = await asyncio.to_thread(resolve_resume_path, path)
    classes = (
        await asyncio.to_thread(_read_classes_or_empty, path) if restore_runs else {}
    )
    sid = await engine.adopt_session(
        path,
        pwd=pwd_override,
        workspace_overrides=workspace_overrides,
        llm=llm,
        missing_images=missing_images,
        image_repair_confirmation=image_repair_confirmation,
        **({"closed_members": closed_members} if closed_members else {}),
    )
    _drop_replay_history(engine, sid)

    # Lifecycle registries must contain resumed graphs so listing and lookup
    # treat them like newly started sessions.
    store = engine._session_stores.get(sid)
    meta = await store.run(store.load_meta) if store is not None else {}
    kind = _resolve_session_kind(meta)
    meta_for(service)[sid] = {
        "kind": kind,
        "name": meta.get("name")
        or meta.get("terrarium_name")
        or _first_agent_name(meta)
        or sid,
        "config_path": meta.get("config_path", ""),
        "pwd": meta.get("pwd", os.getcwd()),
        "created_at": _now_iso(),
        "has_root": kind == "terrarium" and _graph_has_recipe_root(engine, sid),
        "resumed_from": str(path),
    }
    if store is not None:
        stores_for(service)[sid] = store
        index_dir = Path(store.path).parent
        if index_dir.name == "mirror":
            index_dir = index_dir.parent
        await asyncio.to_thread(_index_hooks.attach, sid, store, index_dir)
    _live.track(engine)
    _summary.track(engine)
    if classes:
        await apply_run_classes(engine, sid, classes, nudge=False)

    logger.info(
        "Resumed session registered with studio",
        session_id=sid,
        kind=kind,
        path=str(path),
    )
    return _build_session_handle(engine, sid, meta_for(service))


def _read_classes_or_empty(path: Path) -> dict[str, str]:
    """Run classes of a session file; ``{}`` when it has none or cannot be read (requires blocking)."""
    try:
        return read_run_classes(path)
    except (
        Exception
    ) as exc:  # noqa: BLE001 - resume proceeds with every creature running
        logger.warning(
            "run records unreadable; resuming every creature",
            path=str(path),
            error=str(exc),
        )
        return {}


def _drop_replay_history(engine, sid: str) -> None:
    """Release the history a resumed creature holds for a terminal front end.

    Studio clients page history from the session store, so nothing reads it.
    """
    for cid in engine.get_graph(sid).creature_ids:
        try:
            creature = engine.get_creature(cid)
        except KeyError:
            continue
        agent = getattr(creature, "agent", None)
        if agent is not None:
            agent._pending_resume_events = None


def _graph_has_recipe_root(engine, sid: str) -> bool:
    """Whether the resumed graph holds the privileged creature a recipe ``root:`` builds."""
    for cid in engine.get_graph(sid).creature_ids:
        try:
            creature = engine.get_creature(cid)
        except KeyError:
            continue
        if creature.name == "root" and getattr(creature, "is_privileged", False):
            return True
    return False


def _first_agent_name(meta: dict) -> str | None:
    agents = meta.get("agents")
    if agents and isinstance(agents, list):
        return agents[0]
    return None


def _resolve_session_kind(meta: dict) -> str:
    """Classify the resumed graph from its final recorded shape.

    Non-terrarium configs are creatures. A terrarium that ended with at most
    one agent is also surfaced as a creature so UI routing and hot-plug behavior
    match the graph being restored.
    """
    if meta.get("config_type") != "terrarium":
        return "creature"
    agents = meta.get("agents") or []
    if isinstance(agents, list) and len(agents) <= 1:
        # Final graph shape takes precedence over the original config type.
        return "creature"
    return "terrarium"


def open_store(path: Path | str):
    """Open a saved-session store with automatic format migration."""
    return _open_store_with_migration(path)
