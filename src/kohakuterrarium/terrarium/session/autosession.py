"""Manage engine-owned session stores and their metadata.

The engine owns session-store creation and metadata initialization:

- ``Terrarium(session_dir=...)`` → autosession: every new graph gets
  ``<session_dir>/<graph_id>.kohakutr`` automatically.
- ``add_creature(..., session=path | True | SessionStore)`` →
  per-creature control (exact file / force-default-dir / custom store).
- ``attach_session(graph, path_or_store)`` → mint-mode: a path mints a
  store with validated meta.
- ``engine.shutdown()`` closes every store the engine minted.

Meta is always written BEFORE the store lands in
``engine._session_stores`` — the Lab worker installs an observing dict
there that snapshots ``load_meta()`` synchronously on assignment.
"""

import asyncio
import os
import time
from collections.abc import Callable, Collection
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING, Any

import kohakuterrarium.session.run_state as run_state
from kohakuterrarium.core.config.load import AgentConfig
from kohakuterrarium.core.config.serde import pack_agent_config
from kohakuterrarium.session.machines.holder import REMOVED_KEY
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.lifecycle.open import (
    finish_owned,
)
from kohakuterrarium.terrarium.creature.naming import record_key
from kohakuterrarium.terrarium.drive.store.store import open_with_new_session
from kohakuterrarium.terrarium.session.files import sweep_partials
from kohakuterrarium.terrarium.session.joined_name import write_name
from kohakuterrarium.terrarium.session.observers import ObservingSessionStores
from kohakuterrarium.terrarium.session.precopy import close_retired, drain_retired
from kohakuterrarium.utils.config_dir import config_dir
from kohakuterrarium.utils.file.path import coerce_fs_path
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.creature.host import Creature
    from kohakuterrarium.terrarium.engine.engine import Terrarium

logger = get_logger(__name__)

SessionArg = Any  # None | bool | str | Path | SessionStore


def default_session_dir(engine: "Terrarium") -> Path:
    """The directory autosession files land in.

    ``Terrarium(session_dir=...)`` wins; otherwise ``KT_SESSION_DIR``;
    otherwise ``<config_dir>/sessions`` (the same default the Studio /
    CLI listing reads).
    """
    base = getattr(engine, "_session_dir", None)
    if base:
        return coerce_fs_path(base)
    env = os.environ.get("KT_SESSION_DIR")
    if env:
        return coerce_fs_path(env)
    return config_dir() / "sessions"


def mint_store(
    engine: "Terrarium",
    graph_id: str,
    *,
    path: "str | Path | None" = None,
    config_type: str = "agent",
    config_path: str = "",
    config_snapshot: dict | None = None,
    agents: list[str] | None = None,
    session_id: str | None = None,
    pwd: str | None = None,
    name: str = "",
) -> SessionStore:
    """Create a :class:`SessionStore` with validated meta for ``graph_id``.

    A fresh file gets full ``init_meta``; an existing session file is
    reopened as-is (resume-style reattach) with the agent list merged.
    The caller attaches the returned store via ``engine.attach_session``
    — meta is fully written here, before that assignment.

    ``session_id`` / ``pwd`` default to the graph id and the engine's
    working dir; Studio overrides them to keep its historical meta
    shape. ``name`` is what a fresh session is called.
    """
    if path is None:
        directory = default_session_dir(engine)
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / f"{graph_id}.kohakutr"
    else:
        path = coerce_fs_path(path)
        path.parent.mkdir(parents=True, exist_ok=True)

    sweep_session_dir(engine)
    store = SessionStore(path, writer_lock=True)
    try:
        existing = store.load_meta()
        if not existing.get("session_id"):
            store.init_meta(
                session_id=session_id or graph_id,
                config_type=config_type,
                config_path=config_path,
                pwd=pwd or str(getattr(engine, "_pwd", None) or Path.cwd()),
                agents=list(agents or []),
                config_snapshot=config_snapshot,
            )
            if name:
                write_name(store.meta, name, chosen=False)
        elif agents:
            register_agents_in_meta(store, agents)
        if store.made_file:
            open_drives(engine, store)
    except BaseException:
        store.close(update_status=False)
        raise
    logger.info(
        "Session store minted",
        graph_id=graph_id,
        path=str(path),
        fresh=not existing.get("session_id"),
    )
    return store


def open_drives(engine: "Terrarium", store: SessionStore) -> None:
    """Open the Drives of a new session before ``engine`` attaches it (blocking)."""
    runtime = getattr(engine, "_drive_runtime", None)
    if runtime is not None and runtime.registry.is_in_sessions:
        open_with_new_session(store)


def sweep_session_dir(engine: "Terrarium") -> None:
    """Remove unfinished copies from the engine's session dir, once per engine.

    That is the split directory for an engine that has only one.
    """
    directory = getattr(engine, "_session_dir", None) or getattr(
        engine, "_split_dir", None
    )
    if directory is None or getattr(engine, "_session_dir_swept", False):
        return
    engine._session_dir_swept = True
    sweep_partials(coerce_fs_path(directory))


def register_agents_in_meta(store: SessionStore, names: list[str]) -> None:
    """Merge ``names`` into ``meta["agents"]``; promote to terrarium.

    Mirrors the Studio attach behavior: a second agent on one store
    flips ``config_type`` to ``"terrarium"`` so resume rebuilds the
    multi-creature path.
    """
    current = list(store.meta.get("agents") or [])
    changed = False
    for name in names:
        if name not in current:
            current.append(name)
            changed = True
    if not changed:
        return
    store.meta["agents"] = current
    if len(current) > 1 and store.meta.get("config_type") == "agent":
        store.meta["config_type"] = "terrarium"


def describe_build_input(config: Any) -> tuple[str, dict | None]:
    """Derive ``(config_path, config_snapshot)`` meta from a build input.

    - str / Path → the spec verbatim (``@pkg/...`` refs stay portable
      across machines — resume resolves them locally).
    - ``AgentConfig`` → no path; a packed snapshot so resume works for
      inline configs.
    - anything else → empty.
    """
    if isinstance(config, (str, Path)):
        return str(config), None
    if isinstance(config, AgentConfig):
        try:
            return "", pack_agent_config(config)
        except Exception as exc:  # pragma: no cover - defensive
            logger.warning("config_snapshot pack failed", error=str(exc))
            return "", None
    return "", None


@dataclass(eq=False)
class MintedSession:
    """A store opened off the loop for a graph, until it is attached."""

    store: SessionStore
    # The store the graph had when this one was opened.
    replaces: SessionStore | None = None

    @property
    def created(self) -> bool:
        """Whether this opening made the file; nobody else can say that of it."""
        return self.store.made_file

    async def discard(self) -> None:
        """Close the store and remove the file if this opening made it."""
        await finish_owned(asyncio.to_thread(self.store.discard))


async def open_minted(
    opener: Callable[..., SessionStore],
    /,
    *args: Any,
    replaces: SessionStore | None = None,
    **kwargs: Any,
) -> MintedSession:
    """Open a session with ``opener`` on a thread.

    A caller that is cancelled meanwhile leaves no new file.
    """
    opening = asyncio.create_task(asyncio.to_thread(opener, *args, **kwargs))
    try:
        return MintedSession(await asyncio.shield(opening), replaces)
    except asyncio.CancelledError:
        await finish_owned(_give_up(opening))
        raise


async def _give_up(opening: asyncio.Task[SessionStore]) -> None:
    """Discard the session that ``opening`` gives, for a caller that was cancelled."""
    try:
        await MintedSession(await opening).discard()
    except Exception:
        logger.warning("Session open failed after cancellation", exc_info=True)


def announce_opening(engine: "Terrarium", graph_id: str, path: Path) -> None:
    """Tell who follows the sessions of ``engine`` that a graph gets a new file."""
    if isinstance(engine._session_stores, ObservingSessionStores):
        engine._session_stores.announce_opening(graph_id, path)


async def mint_off_loop(
    engine: "Terrarium", graph_id: str, path: Path, **meta: Any
) -> MintedSession:
    """:func:`mint_store` on a thread; the caller attaches or discards the result."""
    replaces = engine._session_stores.get(graph_id)
    if not path.exists():
        announce_opening(engine, graph_id, path)
    return await open_minted(
        mint_store, engine, graph_id, path=path, replaces=replaces, **meta
    )


async def pause_emptied_session(
    engine: "Terrarium", graph_id: str, last: str | None
) -> None:
    """Write into the session of a graph without creatures that it does not run, and that
    its last creature was removed.

    ``last`` is the record key of a creature that ran until it was removed; it
    runs again when the session is opened again.
    """
    store = engine._session_stores.get(graph_id)
    if store is None or getattr(store, "_closed", False):
        return
    try:
        if last is not None:
            await store.run(run_state.clear_stopped, store, last)
        store.update_status("paused")
        store.meta[REMOVED_KEY] = time.time()
    except Exception:
        logger.warning(
            "An emptied session is not marked as paused",
            path=str(store.path),
            exc_info=True,
        )


async def close_emptied_session(engine: "Terrarium", graph_id: str) -> None:
    """Close the session of a graph whose last creature was removed.

    A store that the caller of the engine brought stays open for that caller, and
    one that a running merge or split may read stays open until that is over.
    """
    stores = engine._session_stores
    if graph_id in engine._topology.graphs or graph_id not in stores:
        return
    if isinstance(stores, ObservingSessionStores):
        stores.announce_emptied(graph_id)
    if graph_id not in engine._owned_sessions:
        return
    engine._owned_sessions.discard(graph_id)
    store = stores.pop(graph_id)
    try:
        await store.end_work()
    finally:
        engine._retired_stores.append(partial(_close_emptied, store))
    if not engine._topology_lock.locked():
        await close_retired(engine)


def _close_emptied(store: SessionStore) -> None:
    try:
        store.close(update_status=False)
    except Exception:
        logger.warning(
            "An emptied session was not closed", path=str(store.path), exc_info=True
        )


async def end_failed_session(
    engine: "Terrarium",
    graph_id: str,
    created: Collection[str],
    names: Collection[str],
) -> bool:
    """Close the session of a graph that a failed start left without members.

    The file is deleted when the start created it, so it is in ``created``, and
    it holds nothing but what ``names`` recorded. Any other file stays.
    Returns whether the file was deleted.
    """
    if graph_id in engine._topology.graphs:
        return False
    engine._owned_sessions.discard(graph_id)
    store = engine._session_stores.pop(graph_id, None)
    if store is None:
        return False
    store.note_leaving()
    try:
        return await finish_owned(
            asyncio.to_thread(_end_session, store, created, names)
        )
    except Exception:
        logger.warning(
            "Session of a failed start was not cleaned up",
            path=str(store.path),
            exc_info=True,
        )
        return False


def _end_session(
    store: SessionStore, created: Collection[str], names: Collection[str]
) -> bool:
    try:
        own = (
            str(store.path) in created
            and not store.meta.get("parent_session_ids")
            and set(store.discover_agents_from_events()) <= set(names)
        )
    except BaseException:
        store.close(update_status=False)
        raise
    if not own:
        store.close()
        return False
    store.discard()
    return not Path(store.path).exists()


async def _mint_requested(
    engine: "Terrarium", graph_id: str, stem: str, session: SessionArg, **meta: Any
) -> MintedSession | None:
    """Open the file ``session`` names, or the default one; None to not persist."""
    if session is not None and not isinstance(session, (bool, str, Path)):
        raise TypeError(
            f"session= accepts a path, True/False, or a SessionStore — "
            f"got {type(session).__name__}"
        )
    if isinstance(session, (str, Path)):
        path = coerce_fs_path(session)
    elif session is True or getattr(engine, "_session_dir", None) is not None:
        path = default_session_dir(engine) / f"{stem}.kohakutr"
    else:
        return None
    return await mint_off_loop(engine, graph_id, path, **meta)


async def mint_for_new_creature(
    engine: "Terrarium",
    creature: "Creature",
    *,
    config: Any,
    session: SessionArg,
) -> MintedSession | None:
    """Open the store ``add_creature(session=...)`` needs, before the start.

    Opening waits on a thread, and a started creature could run a turn
    meanwhile. None when the creature persists nowhere or uses a store that
    is already open.
    """
    if session is False or isinstance(session, SessionStore):
        return None
    existing = engine._session_stores.get(creature.graph_id)
    if existing is not None and not getattr(existing, "_closed", False):
        if session is None or (
            isinstance(session, (str, Path))
            and recipe_session_reuses_store(existing, session)
        ):
            return None
    config_path, snapshot = describe_build_input(config)
    # The default file name carries the creature id (``alice_3f2a...``): the
    # saved-session list shows the stem. Graph ids name merge/split children.
    return await _mint_requested(
        engine,
        creature.graph_id,
        creature.creature_id,
        session,
        config_type="agent",
        config_path=config_path,
        config_snapshot=snapshot,
        agents=[record_key(creature)],
        session_id=creature.creature_id,
        pwd=creature.build_pwd,
    )


async def attach_for_new_creature(
    engine: "Terrarium",
    creature: "Creature",
    *,
    session: SessionArg,
    minted: MintedSession | None,
) -> SessionStore | None:
    """Resolve ``add_creature(session=...)`` for a freshly added creature.

    ``minted`` is what :func:`mint_for_new_creature` opened. Returns the store
    that ended up attached (or None).  Semantics:

    - ``False`` → never persist (even with autosession configured).
    - ``SessionStore`` → attach the caller's store as-is (meta merged).
    - ``str`` / ``Path`` → mint at exactly that file.
    - ``True`` → mint in the default session dir.
    - ``None`` → autosession only when the engine has ``session_dir``;
      if the graph already carries a store, join it.
    """
    gid = creature.graph_id
    existing = engine._session_stores.get(gid)

    if session is False:
        return existing
    if isinstance(session, SessionStore):
        register_agents_in_meta(session, [record_key(creature)])
        await engine.attach_session(gid, session)
        return session
    if minted is not None and existing is minted.replaces:
        await _attach_minted_store(engine, gid, minted)
        if minted.created:
            creature.created_session = str(minted.store.path)
        return minted.store
    # The graph's own store is joined, also when a merge brought one meanwhile.
    if minted is not None:
        await minted.discard()
        existing = engine._session_stores.get(gid := creature.graph_id)
    if existing is None or getattr(existing, "_closed", False):
        return None
    register_agents_in_meta(existing, [record_key(creature)])
    if session is not None:
        await engine.attach_session(gid, existing)
    elif hasattr(creature.agent, "attach_session_store"):
        creature.agent.attach_session_store(existing)
    return existing


async def mint_for_recipe(
    engine: "Terrarium",
    graph_id: str,
    *,
    recipe: Any,
    session: SessionArg = None,
    name: str = "",
) -> MintedSession | None:
    """:func:`mint_for_new_creature` for the one store a recipe's graph gets."""
    if session is False or isinstance(session, SessionStore):
        return None
    existing = engine._session_stores.get(graph_id)
    if existing is not None and recipe_session_reuses_store(existing, session):
        return None
    return await _mint_requested(
        engine,
        graph_id,
        graph_id,
        session,
        config_type="terrarium",
        config_path=str(recipe) if isinstance(recipe, (str, Path)) else "",
        agents=_graph_names(engine, graph_id),
        pwd=_graph_folder(engine, graph_id),
        name=name,
    )


async def attach_for_recipe(
    engine: "Terrarium",
    graph_id: str,
    *,
    session: SessionArg = None,
    minted: MintedSession | None = None,
) -> SessionStore | None:
    """Attach the terrarium-typed store of ``apply_recipe``.

    ``minted`` is what :func:`mint_for_recipe` opened.
    """
    existing = engine._session_stores.get(graph_id)
    if session is False:
        return existing
    if isinstance(session, SessionStore):
        existing = session
    elif minted is not None:
        await _attach_minted_store(engine, graph_id, minted)
        return minted.store
    if existing is None:
        return None
    register_agents_in_meta(existing, _graph_names(engine, graph_id))
    # The recipe may have just added graph members. Reattaching the same
    # store wires persistence into every member without replacing the
    # existing writer.
    await engine.attach_session(graph_id, existing)
    return existing


def _graph_names(engine: "Terrarium", graph_id: str) -> list[str]:
    return [
        record_key(engine.get_creature(cid))
        for cid in engine.get_graph(graph_id).creature_ids
        if cid in engine._creatures
    ]


def _graph_folder(engine: "Terrarium", graph_id: str) -> str | None:
    """Where the first creature of a graph works; None when none says it."""
    members = engine.get_graph(graph_id).creature_ids
    folders = (
        one.build_pwd for cid, one in engine._creatures.items() if cid in members
    )
    return next(filter(None, folders), None)


async def _attach_minted_store(
    engine: "Terrarium", graph_id: str, minted: MintedSession
) -> None:
    """Transfer ownership only after attachment succeeds; otherwise discard."""
    try:
        await engine.attach_session(graph_id, minted.store)
    except BaseException:
        await minted.discard()
        raise
    engine._owned_sessions.add(graph_id)


def recipe_session_reuses_store(
    existing: SessionStore,
    session: SessionArg,
) -> bool:
    """Return whether recipe persistence should retain ``existing``.

    ``None`` and ``True`` mean "use persistence for this graph", so an
    already-attached store satisfies both. An explicit path naming that same
    file must also reuse the live writer rather than acquire a second writer
    lock for it.
    """
    if session is None or session is True or session is existing:
        return True
    if not isinstance(session, (str, Path)):
        return False
    try:
        return (
            coerce_fs_path(existing.path).resolve() == coerce_fs_path(session).resolve()
        )
    except (OSError, RuntimeError, ValueError):
        return False


async def close_attached_stores(engine: "Terrarium") -> None:
    """Close every store attached to a graph, minted by the engine or not.

    Called from ``shutdown``: a store that stays open keeps its writer lock and
    its ``running`` status after the engine is gone. Waits for a running merge
    or split to give up, and for the stores one replaced.
    """
    async with engine._topology_lock:
        await drain_retired(engine)
        stores = list(engine._session_stores.values())
        await asyncio.gather(*(store.end_work() for store in stores))
        closing = [
            asyncio.to_thread(
                _close_attached, gid, store, gid in engine._owned_sessions
            )
            for gid, store in engine._session_stores.items()
        ]
        await asyncio.gather(*closing)
        engine._owned_sessions.clear()
        engine._session_stores.clear()


def _close_attached(graph_id: str, store: SessionStore, owned: bool) -> None:
    try:
        store.close()
    except Exception as exc:  # pragma: no cover - defensive
        logger.warning(
            "session store close failed",
            graph_id=graph_id,
            owned=owned,
            error=str(exc),
        )
