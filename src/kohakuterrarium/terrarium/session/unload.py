"""Unload a whole session graph without deleting its persisted membership."""

import asyncio
from typing import TYPE_CHECKING

import kohakuterrarium.session.run_state as run_state
import kohakuterrarium.terrarium.graph.checkpoint as checkpoint
import kohakuterrarium.terrarium.wiring.wiring as wiring
from kohakuterrarium.terrarium.channels.channels import remove_channel_trigger
from kohakuterrarium.terrarium.creature.naming import record_key
from kohakuterrarium.terrarium.events import EngineEvent, EventKind
from kohakuterrarium.terrarium.graph.manifest import MANIFEST_KEY
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.engine.engine import Terrarium

logger = get_logger(__name__)


async def unload_session_graph(engine: "Terrarium", graph_id: str) -> tuple[str, ...]:
    """Unload runtime membership, leaving the saved session open for its owner.

    What its creatures were doing stays on record: this does not count as the user
    stopping them.
    """
    graph = engine._topology.graphs.get(graph_id)
    if graph is None:
        raise KeyError(f"graph {graph_id!r} not in engine")
    creature_ids = tuple(sorted(graph.creature_ids))
    creatures = tuple(engine._creatures[cid] for cid in creature_ids)
    running = tuple(c for c in creatures if c.is_running)
    runtime = engine._drive_runtime
    manager = runtime.peek_manager(graph_id) if runtime is not None else None
    ready = runtime is not None and graph_id in runtime._registry._ready_graphs
    store = engine._session_stores.get(graph_id)
    if store is not None:
        run_state.freeze(store)
    try:
        stops = []
        if engine._drive_runtime is not None:
            stops.append(engine._drive_runtime.detach_graph(graph_id))
        stops.extend(creature.stop(requested=False) for creature in creatures)
        results = await asyncio.gather(*stops, return_exceptions=True)
        for result in results:
            if isinstance(result, BaseException):
                raise result
        try:
            if engine._workspace_move_stop_hook is not None:
                await engine._workspace_move_stop_hook(engine, graph_id)
        except Exception:
            logger.warning(
                "workspace move settlement failed", graph_id=graph_id, exc_info=True
            )
        if (
            engine._topology.graphs.get(graph_id) is not graph
            or set(creature_ids) != graph.creature_ids
        ):
            raise RuntimeError(
                "Session topology changed during unload; retry stopping it"
            )

        store = engine._session_stores.get(graph_id)
        previous_manifest = store.meta.get(MANIFEST_KEY) if store is not None else None
        persisted = await checkpoint.checkpoint(engine, graph_id)
        if store is not None and creature_ids and not persisted:
            if previous_manifest is not None:
                store.meta[MANIFEST_KEY] = previous_manifest
                store.checkpoint()
            raise RuntimeError(
                "Cannot unload a session without a persisted graph manifest"
            )
        if (
            engine._topology.graphs.get(graph_id) is not graph
            or set(creature_ids) != graph.creature_ids
        ):
            raise RuntimeError(
                "Session topology changed during checkpoint; retry stopping it"
            )
        if store is not None:
            store.checkpoint(hold=True)

    except (Exception, asyncio.CancelledError) as failure:
        if store is not None:
            run_state.thaw(store)
        if (
            engine._topology.graphs.get(graph_id) is not graph
            or set(creature_ids) != graph.creature_ids
            or any(engine._creatures.get(c.creature_id) is not c for c in creatures)
        ):
            raise RuntimeError(
                "Session unload failed after topology changed; retry stopping the session"
            ) from failure
        try:
            if manager is not None:
                runtime._registry.rebind_repository(graph_id, manager.repository, store)
            for creature in running:
                await engine.start(creature)
            if ready:
                await runtime._registry.ensure_started(graph_id)
        except (Exception, asyncio.CancelledError) as recovery_error:
            raise RuntimeError(
                "Session unload failed and runtime recovery failed; "
                f"explicitly restart or retry stopping the session: {recovery_error}"
            ) from failure
        raise

    for creature_id in creature_ids:
        creature = engine._creatures[creature_id]
        for channel_name in list(creature.listen_channels):
            remove_channel_trigger(
                creature.agent,
                subscriber_id=record_key(creature),
                channel_name=channel_name,
            )
        engine._creatures.pop(creature_id, None)
        engine._topology.creature_to_graph.pop(creature_id, None)
    engine._topology.graphs.pop(graph_id, None)
    engine._environments.pop(graph_id, None)
    engine._session_stores.pop(graph_id, None)
    engine._owned_sessions.discard(graph_id)
    engine._recipe_graph_locks.pop(graph_id, None)
    getattr(engine, "_topology_replay_leftovers", {}).pop(graph_id, None)
    checkpoint.discard(engine, graph_id)
    wiring.install_output_wiring_resolver(engine)
    for creature_id in creature_ids:
        engine._emit(
            EngineEvent(
                kind=EventKind.CREATURE_STOPPED,
                creature_id=creature_id,
                graph_id=graph_id,
            )
        )
    if store is not None:
        await store.end_work()
    return creature_ids
