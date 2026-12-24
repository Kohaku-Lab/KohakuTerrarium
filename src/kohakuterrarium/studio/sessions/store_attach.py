"""Attach session stores and channel persistence to managed creatures.

Creatures reuse their graph store when available; otherwise the engine's
autosession layer mints one. The lifecycle module re-exports the public attach
function for callers that share this behavior.
"""

import os
from pathlib import Path
from types import SimpleNamespace

import kohakuterrarium.terrarium.session.autosession as _autosession
import kohakuterrarium.terrarium.channels.channels as channel_module
import kohakuterrarium.terrarium.graph.manifest as _manifest
from kohakuterrarium.studio._runtime import as_engine, host_engine_or_none
from kohakuterrarium.studio.sessions import index_hooks as _index_hooks
from kohakuterrarium.studio.sessions.registry import stores_for
from kohakuterrarium.terrarium import TerrariumService
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.utils.config_dir import config_dir
from kohakuterrarium.utils.file.path import env_fs_path_text
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


def session_dir() -> str:
    """Return ``KT_SESSION_DIR`` or the config-local session directory."""
    # Deriving the fallback from config_dir keeps isolated config roots self-contained.
    raw = os.environ.get("KT_SESSION_DIR") or str(config_dir() / "sessions")
    return env_fs_path_text(raw)


def mirror_dir(service: "TerrariumService") -> Path:
    """Where the copies of the sessions that workers of ``service`` run are kept."""
    if (mirror := getattr(service, "mirror", None)) is not None:
        return mirror.folder
    engine = host_engine_or_none(service)
    own = getattr(engine, "_session_dir", None)
    return Path(own or session_dir()) / "mirror"


async def attach_session_store_for_creature(
    service: "TerrariumService",
    creature,
    *,
    config_path: str = "",
    config_type: str = "agent",
) -> None:
    """Attach a session store to ``creature``. Reuses the graph-level
    store when present, else mints ``<cid>.kohakutr``."""
    engine = as_engine(service)
    session_stores = stores_for(service)
    minted: _autosession.MintedSession | None = None
    try:
        # A merge while the file opens can bring the graph a store.
        while (
            existing := _live_store(engine, session_stores, creature.graph_id)
        ) is None and minted is None:
            minted = await _mint(engine, creature, config_path, config_type)
        sid = creature.graph_id
        if minted is not None and engine._creatures.get(creature.creature_id) is None:
            raise KeyError(f"creature {creature.creature_id!r} was removed")
        if existing is not None:
            creature.agent.attach_session_store(existing)
            session_stores[sid] = existing
            engine._session_stores[sid] = existing
            try:
                _autosession.register_agents_in_meta(
                    existing, [creature.agent.config.name]
                )
            except Exception:
                logger.warning("meta agent-list update skipped", exc_info=True)
            # Autosession stores also need the Studio index hook so saved-session
            # listings update without an explicit reconciliation.
            _index_hooks.attach(sid, existing, session_dir())
            _retro_install_channel_persistence(engine, sid)
            if sid in getattr(engine, "_topology", SimpleNamespace(graphs={})).graphs:
                _manifest.checkpoint_graph(engine, sid)
            if getattr(engine, "_drive_runtime", None) is not None:
                await engine._drive_runtime.bind_graph_store(sid, existing)
            return

        store = minted.store
        creature.agent.attach_session_store(store)
        session_stores[sid] = store
        # Channel persistence resolves stores through the engine-owned map.
        engine._session_stores[sid] = store
        engine._owned_sessions.add(sid)
        if minted.created:
            creature.created_session = str(store.path)
        minted = None
        if getattr(engine, "_drive_runtime", None) is not None:
            await engine._drive_runtime.bind_graph_store(sid, store)
        _index_hooks.attach(sid, store, session_dir())
        _retro_install_channel_persistence(engine, sid)
        if sid in getattr(engine, "_topology", SimpleNamespace(graphs={})).graphs:
            _manifest.checkpoint_graph(engine, sid)
    except Exception as e:
        logger.warning("Session store creation failed", error=str(e))
        raise
    finally:
        if minted is not None:
            await minted.discard()


async def _mint(
    engine: Terrarium, creature, config_path: str, config_type: str
) -> _autosession.MintedSession:
    """Open ``<cid>.kohakutr`` on a thread with Studio's metadata."""
    cid = creature.creature_id
    executor = getattr(creature.agent, "executor", None)
    return await _autosession.mint_off_loop(
        engine,
        creature.graph_id,
        Path(session_dir()) / f"{cid}.kohakutr",
        config_type=config_type,
        config_path=config_path,
        agents=[creature.agent.config.name],
        session_id=cid,
        pwd=str(getattr(executor, "_working_dir", "")),
    )


def _live_store(engine: Terrarium, session_stores: dict, sid: str):
    """The open store of the graph; a closed one is dropped from the registry.

    A merge or split replaces and closes stores without telling the registry.
    """
    engine_stores = getattr(engine, "_session_stores", {})
    existing = session_stores.get(sid) or engine_stores.get(sid)
    if existing is not None and getattr(existing, "_closed", False):
        logger.warning("stale closed session store; refreshing", sid=sid)
        session_stores.pop(sid, None)
        existing = engine_stores.get(sid)
        if existing is not None and getattr(existing, "_closed", False):
            existing = None
    return existing


def _retro_install_channel_persistence(engine: Terrarium, sid: str) -> None:
    """Install persistence callback on every channel already in env."""
    env = engine._environments.get(sid)
    if env is None:
        return
    for channel in env.shared_channels._channels.values():
        channel_module._ensure_channel_persistence(channel, engine, sid)


__all__ = ["attach_session_store_for_creature", "session_dir"]
