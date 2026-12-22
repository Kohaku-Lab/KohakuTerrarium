"""Persist worker sessions locally and mirror their events to the controller.

A standalone worker has no Studio lifecycle layer, so this module attaches a
shared store and event tee per graph. Creature references keep the tee alive
until the graph's last creature detaches; stores remain available for resume.
"""

from collections.abc import Collection
from pathlib import Path

from kohakuterrarium.core.config.serde import pack_agent_config
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.laboratory.protocols import LabNotifier
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.lifecycle.open import open_owned_store
from kohakuterrarium.session.sync import SessionEventTee, withdraw_session
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.session.autosession import (
    MintedSession,
    sweep_session_dir,
)
from kohakuterrarium.terrarium.session.observers import observe_session_stores
from kohakuterrarium.utils.config_dir import config_dir
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


def _default_worker_session_dir() -> Path:
    """Resolve the worker session directory using the current configuration."""
    return config_dir() / "sessions"


# Retained for display compatibility; live paths honor current configuration.
DEFAULT_WORKER_SESSION_DIR = Path.home() / ".kohakuterrarium" / "sessions"


class WorkerSessionAttacher:
    """Tracks SessionStore + Tee pairs for one worker engine."""

    def __init__(
        self,
        engine: Terrarium,
        lab_node: LabNotifier,
        *,
        session_dir: str | Path | None = None,
    ) -> None:
        self._engine = engine
        self._node = lab_node
        self._session_dir = Path(session_dir or _default_worker_session_dir())
        self._session_dir.mkdir(parents=True, exist_ok=True)
        # Stores and tees are graph-scoped. Per-creature references prevent
        # duplicate subscriptions and identify when the shared tee can close.
        self._graph_tees: dict[str, SessionEventTee] = {}
        self._graph_refs: dict[str, set[str]] = {}
        # Where a split puts new files when the engine has no session dir.
        engine._split_dir = self._session_dir
        # adopt_session bypasses the per-creature attach hook, so observe direct
        # store registration to install a tee for resumed graphs.
        self._wrap_engine_session_stores()

    def _wrap_engine_session_stores(self) -> None:
        """Observe store registration without wrapping an existing observer twice."""
        observe_session_stores(
            self._engine, self._on_store_registered, saved=self._on_graph_saved
        )

    def _on_graph_saved(self, graph_id: str, store: SessionStore) -> None:
        """Pass on what a checkpoint changed in the session's metadata."""
        tee = self._graph_tees.get(graph_id)
        if tee is not None and tee._store is store:
            tee.send_meta()

    def _held_by_mirror(
        self, graph_id: str, store: SessionStore
    ) -> dict[str, int] | None:
        """What the graph's mirror has of ``store``; None when that is all of it.

        A store that a merge or split copied from sessions mirrored here is new
        to the mirror, but for what the graph recorded before.
        """
        parents = {str(sid) for sid in store.meta.get("parent_session_ids") or ()}
        if not any(tee.source_id in parents for tee in self._graph_tees.values()):
            return None
        previous = self._graph_tees.get(graph_id)
        return {} if previous is None else previous.held

    def _on_store_registered(self, graph_id: str, store: SessionStore) -> None:
        """Install a tee for a newly registered graph if one is not active."""
        existing = self._graph_tees.get(graph_id)
        if existing is not None and existing._store is store:
            return
        try:
            held = self._held_by_mirror(graph_id, store)
            self.discard_graph(graph_id)
            tee = SessionEventTee(graph_id, store, self._node, held=held)
            tee.attach()
        except RuntimeError:
            # Registration may precede the event loop; a later creature attach
            # retries installation without failing session adoption.
            return
        except Exception:  # pragma: no cover - defensive
            logger.exception(
                "auto-session-attach: failed to install Tee for resumed graph %r",
                graph_id,
            )
            return
        self._graph_tees[graph_id] = tee
        self._graph_refs.setdefault(graph_id, set())

    async def attach(self, creature_id: str) -> None:
        """Attach a creature to its graph's shared store and event tee.

        A new store opens on a thread. Raises ``KeyError`` when the creature
        is removed meanwhile.
        """
        try:
            creature = self._engine.get_creature(creature_id)
        except KeyError:
            logger.debug(
                "auto-session-attach: creature %r not found on engine; skip",
                creature_id,
            )
            return

        minted: MintedSession | None = None
        opened_for = ""
        try:
            # A merge while the file opens can bring a store or another graph id.
            while (
                graph_id := creature.graph_id
            ) not in self._engine._session_stores and opened_for != graph_id:
                if minted is not None:
                    stale, minted = minted, None
                    await stale.discard()
                opened_for = graph_id
                minted = await self._open_store(graph_id, creature)
            if self._engine._creatures.get(creature_id) is not creature:
                raise KeyError(f"creature {creature_id!r} was removed")
            store = self._engine._session_stores.get(graph_id)
            if store is None:
                if minted.created:
                    creature.created_session = str(minted.store.path)
                store, minted = minted.store, None
                # Publication installs the tee, which snapshots the metadata.
                self._engine._session_stores[graph_id] = store
            else:
                self._ensure_store_meta(store, graph_id, creature)
            self._bind(creature, graph_id, store)
        finally:
            if minted is not None:
                await minted.discard()

    async def _open_store(self, graph_id: str, creature) -> MintedSession:
        """Open the graph's store with its metadata written, on a thread."""
        path = self._session_dir / f"{graph_id}.kohakutr"
        created = not path.exists()

        def opener() -> SessionStore:
            sweep_session_dir(self._engine)
            store = SessionStore(str(path), writer_lock=True)
            try:
                self._ensure_store_meta(store, graph_id, creature)
            except BaseException:
                store.close(update_status=False)
                raise
            return store

        return MintedSession(await open_owned_store(opener), created, None)

    def _bind(self, creature, graph_id: str, store: SessionStore) -> None:
        """Point the creature at ``store`` and count it for the graph's tee."""
        creature_id = creature.creature_id
        try:
            creature.agent.attach_session_store(store)
        except Exception:  # pragma: no cover - defensive
            logger.exception(
                "auto-session-attach: agent.attach_session_store failed for %r",
                creature_id,
            )
            return

        if graph_id not in self._graph_tees:
            tee = SessionEventTee(graph_id, store, self._node)
            tee.attach()
            self._graph_tees[graph_id] = tee
        self._graph_refs.setdefault(graph_id, set()).add(creature_id)

    def _ensure_store_meta(self, store: SessionStore, graph_id: str, creature) -> None:
        """Initialize resumable metadata or add the creature to its agent list."""
        agent = getattr(creature, "agent", None)
        cfg = getattr(agent, "config", None)
        name = getattr(cfg, "name", None) or creature.creature_id
        try:
            meta = store.load_meta()
        except Exception:  # pragma: no cover - defensive
            meta = {}
        if meta.get("config_type"):
            agents = list(meta.get("agents") or [])
            if name not in agents:
                agents.append(name)
                store.meta["agents"] = agents
            return
        config_path = str(getattr(cfg, "agent_path", "") or "")
        pwd = str(getattr(getattr(agent, "executor", None), "_working_dir", "") or "")
        # A portable snapshot lets any worker resume inline configurations or
        # configurations whose original directory is unavailable there.
        snapshot: dict = {}
        if isinstance(cfg, AgentConfig):
            try:
                snapshot = pack_agent_config(cfg)
            except Exception:  # pragma: no cover - defensive
                logger.exception(
                    "auto-session-attach: pack_agent_config failed for graph %r",
                    graph_id,
                )
                snapshot = {}
        try:
            store.init_meta(
                session_id=graph_id,
                config_type="agent",
                config_path=config_path,
                pwd=pwd,
                agents=[name],
                config_snapshot=snapshot,
            )
        except Exception:  # pragma: no cover - defensive
            logger.exception(
                "auto-session-attach: init_meta failed for graph %r", graph_id
            )

    def detach(self, creature_id: str) -> None:
        """Release a creature reference and close the tee when its graph is unused."""
        for graph_id, refs in list(self._graph_refs.items()):
            if creature_id not in refs:
                continue
            refs.discard(creature_id)
            if not refs:
                tee = self._graph_tees.pop(graph_id, None)
                self._graph_refs.pop(graph_id, None)
                if tee is not None:
                    tee.detach()
            return

    def discard_graph(self, graph_id: str) -> None:
        """Detach all mirroring state before a recipe store is deleted."""
        tee = self._graph_tees.pop(graph_id, None)
        self._graph_refs.pop(graph_id, None)
        if tee is not None:
            tee.detach()

    async def withdraw(self, graph_id: str, names: Collection[str]) -> None:
        """Have the mirror of a deleted session deleted; only ``names`` recorded in it."""
        self.discard_graph(graph_id)
        await withdraw_session(self._node, graph_id, names)

    def close_all(self) -> None:
        """Detach every tracked event tee."""
        for tee in list(self._graph_tees.values()):
            tee.detach()
        self._graph_tees.clear()
        self._graph_refs.clear()


__all__ = ["DEFAULT_WORKER_SESSION_DIR", "WorkerSessionAttacher"]
