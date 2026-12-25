"""Move native session workspaces to a project root, on the machine that runs them."""

import asyncio
from dataclasses import dataclass, field, replace
from pathlib import Path

from kohakuterrarium.core.config.foreign.parts import folder_part
from kohakuterrarium.errors import WorkspaceMoveError
from kohakuterrarium.session.conversation.continuation import compact_in_flight
from kohakuterrarium.modules.output.event import OutputEvent
from kohakuterrarium.session.own.parts import vouch
from kohakuterrarium.session.store.workspace_move import (
    FAILURE_KEY,
    PENDING_KEY,
    commit_workspace_move,
    record_failure,
)
from kohakuterrarium.terrarium.resume.workspace_move import (
    move_saved as apply_saved_move,
    require_changed,
    require_movable,
    validate_target,
    workspace_notice,
)
from kohakuterrarium.studio.persistence.session_index import open_session_index
from kohakuterrarium.studio.persistence.session_index.hooks import _snapshot_entry
from kohakuterrarium.terrarium.creature.naming import record_key
from kohakuterrarium.terrarium.graph.manifest import (
    MANIFEST_KEY,
    capture_manifest,
    load_manifest,
    manifest_to_dict,
)
from kohakuterrarium.utils.limits import limits_of
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


@dataclass
class MoveState:
    pwd: str
    pending: bool = True
    error: dict | None = None
    task: asyncio.Task | None = None
    completed: asyncio.Event = field(default_factory=asyncio.Event)
    ready: dict = field(default_factory=dict)
    history: list = field(default_factory=list)


def live_creatures(engine, graph_id: str) -> tuple:
    topology = getattr(engine, "_topology", None)
    if topology is None or graph_id not in topology.graphs:
        return ()
    return tuple(
        engine.get_creature(cid) for cid in engine.get_graph(graph_id).resident_ids
    )


def live_reason(creatures, *, persisted=True) -> str | None:
    if any(getattr(c.agent, "is_external_creature", False) for c in creatures):
        return "external_creature_unsupported"
    if any(
        getattr(c.agent, "plugins", None) is not None
        and c.agent.plugins.working_dir_pinned_by()
        for c in creatures
    ):
        return "sandbox_pinned"
    if (
        not persisted
        or not creatures
        or any(not hasattr(c.agent, "workspace") or not c.build_pwd for c in creatures)
    ):
        return "workspace_unavailable"
    if len({c.build_pwd for c in creatures}) > 1:
        return "mixed_workspace_unsupported"
    return None


def _refresh_index(store, index) -> None:
    try:
        known = index.stored_row(Path(store.path).name)
        index.upsert(_snapshot_entry(store, known))
    except Exception:
        logger.warning(
            "Could not index committed workspace move", path=store.path, exc_info=True
        )


def move_saved(store, index, pwd: str, *, here: bool = True) -> None:
    """Move a stopped session; not ``here`` is a folder of the worker it belongs to."""
    if here:
        validate_target(pwd)
    apply_saved_move(store, pwd)
    _refresh_index(store, index)


def is_idle(agent) -> bool:
    return not (
        agent._get_message_mutation_lock().locked()
        or agent._processing_lock.locked()
        or getattr(agent, "_active_event_run", None)
        or getattr(agent, "_processing_task", None) is not None
        or compact_in_flight(agent)
    )


def _commit_live(engine, graph_id, store, index, creatures, move):
    pwd = move.pwd
    require_movable(live_reason(creatures))
    pwd = validate_target(pwd)
    current = live_creatures(engine, graph_id)
    if {id(c) for c in current} != {id(c) for c in creatures}:
        raise WorkspaceMoveError(
            "workspace_unavailable", "Session topology changed during the move"
        )
    prior_manifest = load_manifest(store)
    manifest = capture_manifest(
        engine,
        graph_id,
        revision=(prior_manifest.revision if prior_manifest else 0) + 1,
    )
    manifest = replace(
        manifest, creatures=tuple(replace(c, pwd=pwd) for c in manifest.creatures)
    )
    notes = {}
    notices = {}
    for creature in creatures:
        _, runtime, _ = move.ready[creature.creature_id]
        note = notes[record_key(creature)] = workspace_notice(
            str(runtime[0] or ""), pwd
        )
        conversation = creature.agent.controller.conversation
        move.history.append((conversation, conversation.copy()))
        notice = conversation.append(
            "user", note, metadata={"kind": "workspace_moved", "origin_known": False}
        )
        notices[record_key(creature)] = conversation, notice
        creature.build_pwd = pwd
    events = commit_workspace_move(
        store, pwd, {MANIFEST_KEY: manifest_to_dict(manifest)}, notes
    )
    for name, event in events.items():
        conversation, notice = notices[name]
        noted = notice.with_metadata(event_id=event["event_id"])
        conversation.change(notice, metadata=noted.metadata)
    _refresh_index(store, index)
    return events


async def _emit_move_notices(creatures, events) -> None:
    for creature in creatures:
        event = events[record_key(creature)]
        try:
            await creature.agent.output_router.emit(
                OutputEvent(type="workspace_moved", payload=event)
            )
        except Exception:
            logger.warning(
                "Could not deliver committed workspace move",
                creature=creature.name,
                exc_info=True,
            )


async def _finish_move(engine, graph_id, store, index, creatures, move):
    try:
        while len(move.ready) != len(creatures):
            if store._closed or {id(c) for c in live_creatures(engine, graph_id)} != {
                id(c) for c in creatures
            }:
                raise WorkspaceMoveError(
                    "workspace_unavailable", "Session closed or changed during the move"
                )
            for creature in creatures:
                if is_idle(creature.agent):
                    _switch_member(creature, move)
            if len(move.ready) != len(creatures):
                await asyncio.sleep(0.025)
        events = _commit_live(engine, graph_id, store, index, creatures, move)
    except (Exception, asyncio.CancelledError) as exc:
        retained = _rollback_members(move)
        if retained and not store._closed:
            _persist_retained_best_effort(store, retained)
        if isinstance(exc, asyncio.CancelledError):
            raise
        failure = (
            WorkspaceMoveError(
                "rollback_old_path_missing",
                f"The previous workspace no longer exists. {exc}",
            )
            if retained
            else exc
        )
        move.error = _record_failure(store, index, failure)
        logger.warning(
            "Session workspace move failed", graph_id=graph_id, exc_info=True
        )
        if failure is not exc:
            raise failure from exc
        raise
    finally:
        try:
            move.ready.clear()
            move.history.clear()
        finally:
            _release_boundaries(creatures, move)
    await _emit_move_notices(creatures, events)


def _release_boundaries(creatures, move) -> None:
    try:
        for creature in creatures:
            if (workspace := getattr(creature.agent, "workspace", None)) is not None:
                workspace.release_move()
    finally:
        move.pending = False
        move.completed.set()


def _working_dir(creature) -> str:
    return str(creature.agent.executor._working_dir or "")


def _switch_member(creature, move):
    key = creature.creature_id
    if key in move.ready:
        return
    require_movable(live_reason((creature,)))
    pwd = validate_target(move.pwd)
    workspace = creature.agent.workspace
    snapshot = workspace.snapshot_runtime()
    move.ready[key] = creature, snapshot, creature.build_pwd
    workspace.set(pwd, persist=False, preserve_path=True)


def _rollback_members(move) -> dict[str, str]:
    for conversation, original in reversed(move.history):
        try:
            conversation.adopt_contents(original)
        except Exception:
            logger.exception("Could not restore workspace move history")
    move.history.clear()
    retained = {}
    for creature, runtime, build_pwd in move.ready.values():
        workspace = creature.agent.workspace
        actual_pwd = _working_dir(creature)
        if (
            runtime[0]
            and not Path(runtime[0]).is_dir()
            and actual_pwd != str(runtime[0])
        ):
            creature.build_pwd = actual_pwd
            retained[creature.creature_id] = actual_pwd
        else:
            try:
                workspace.restore_runtime(runtime)
                creature.build_pwd = build_pwd
            except Exception:
                logger.exception(
                    "Could not restore previous workspace", creature=creature.name
                )
                creature.build_pwd = _working_dir(creature)
                retained[creature.creature_id] = creature.build_pwd
    return retained


def _persist_retained_workspaces(store, retained) -> None:
    manifest = load_manifest(store)
    updates = [("pwd", next(iter(retained.values())))]
    if manifest is not None:
        manifest = replace(
            manifest,
            creatures=tuple(
                replace(c, pwd=retained.get(c.creature_id, c.pwd))
                for c in manifest.creatures
            ),
            revision=manifest.revision + 1,
        )
        updates.append((MANIFEST_KEY, manifest_to_dict(manifest)))
    store.meta.put_many(updates)


def _persist_retained_best_effort(store, retained) -> None:
    try:
        _persist_retained_workspaces(store, retained)
    except Exception:
        logger.exception("Could not persist retained workspace", path=store.path)


async def finish_after_stop(engine, graph_id) -> None:
    move = getattr(engine, "_workspace_moves", {}).pop(graph_id, None)
    store = engine._session_stores.get(graph_id)
    if store is None:
        return
    if move is None or not move.pending:
        clear_saved_error(store)
        return
    move.task.cancel()
    await asyncio.gather(move.task, return_exceptions=True)
    creatures = live_creatures(engine, graph_id)
    _release_boundaries(creatures, move)
    index = open_session_index(Path(store.path).parent)
    try:
        for creature in creatures:
            _switch_member(creature, move)
        events = _commit_live(engine, graph_id, store, index, creatures, move)
    except Exception as exc:
        retained = _rollback_members(move)
        if retained:
            _persist_retained_best_effort(store, retained)
            exc = WorkspaceMoveError(
                "rollback_old_path_missing",
                f"The previous workspace no longer exists. {exc}",
            )
        move.error = _record_failure(store, index, exc)
        logger.warning(
            "Stopped session workspace move failed", graph_id=graph_id, exc_info=True
        )
        return
    finally:
        move.ready.clear()
        move.history.clear()
    await _emit_move_notices(creatures, events)


def _record_failure(store, index, exc) -> dict:
    try:
        error = record_failure(store, exc)
    except Exception:
        logger.warning(
            "Failed to persist workspace move error", path=store.path, exc_info=True
        )
        return {"code": getattr(exc, "code", "pwd_change_failed"), "detail": str(exc)}
    if not store._closed:
        _refresh_index(store, index)
    return error


def _consume_result(task: asyncio.Task) -> None:
    if not task.cancelled():
        task.exception()


def start_live_move(engine, graph_id, store, index, creatures, pwd) -> MoveState:
    current = live_move_state(engine, graph_id)
    if current and current.pending:
        raise WorkspaceMoveError(
            "pwd_change_pending", "A workspace move is already pending"
        )
    require_changed([_working_dir(c) for c in creatures], pwd)
    limited = any(limits_of(one.agent) is not None for one in creatures)
    vouch(store, [folder_part(pwd)], limited=limited)
    store.meta.put_many([(PENDING_KEY, pwd), (FAILURE_KEY, None)])
    try:
        known = index.stored_row(Path(store.path).name)
        index.upsert(_snapshot_entry(store, known))
    except Exception as exc:
        _record_failure(store, index, exc)
        raise
    move = MoveState(pwd)
    engine._workspace_move_stop_hook = finish_after_stop
    engine._workspace_moves = getattr(engine, "_workspace_moves", {})
    engine._workspace_moves[graph_id] = move
    for creature in creatures:
        creature.agent.workspace.request_move(move.completed.wait)
    move.task = asyncio.create_task(
        _finish_move(engine, graph_id, store, index, creatures, move)
    )
    move.task.add_done_callback(_consume_result)
    return move


def clear_saved_error(store) -> None:
    try:
        if store.meta.get(FAILURE_KEY) is not None:
            store.meta[FAILURE_KEY] = None
            _refresh_index(store, open_session_index(Path(store.path).parent))
    except Exception:
        logger.warning(
            "Could not clear workspace move error", path=store.path, exc_info=True
        )


def clear_live_error(engine, graph_id) -> None:
    moves = getattr(engine, "_workspace_moves", {})
    current = moves.get(graph_id)
    if current is not None and not current.pending:
        moves.pop(graph_id, None)


def live_move_state(engine, graph_id):
    return getattr(engine, "_workspace_moves", {}).get(graph_id)
