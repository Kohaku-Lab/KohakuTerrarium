"""Move the workspace of a running session."""

import asyncio
from pathlib import Path
from typing import Any

from kohakuterrarium.errors import NotFoundError
from kohakuterrarium.studio.node.sessions.open_store import open_store_entry
from kohakuterrarium.studio.persistence import workspace_move as _move
from kohakuterrarium.studio.persistence.session_index import open_session_index
from kohakuterrarium.terrarium.service.node.registry import node_op
from kohakuterrarium.terrarium.session.observers import announce_change


@node_op("sessions.clear_move_error")
async def clear_move_error(service: Any, *, name: str) -> None:
    """Forget that the last move of a session failed."""
    _move.clear_live_error(service.engine, name)


@node_op("sessions.move_target")
async def move_target(service: Any, *, pwd: str) -> str:
    """The folder a session of this node is to move to, if it is there."""
    return await asyncio.to_thread(_move.validate_target, pwd)


@node_op("sessions.move")
async def move_session(
    service: Any, *, name: str, pwd: str, session_dir: str = ""
) -> dict[str, Any]:
    """Move a session to ``pwd``, at once when idle, else when its turns end.

    With ``session_dir`` only a session saved there is moved.
    """
    engine = service.engine
    entry = open_store_entry(engine, name)
    graph_id = entry[0] if entry else name
    creatures = _move.live_creatures(engine, graph_id)
    _move.require_movable(_move.live_reason(creatures, persisted=entry is not None))
    store = entry[1]
    folder = Path(store.path).resolve().parent
    if session_dir and folder != Path(session_dir).resolve():
        raise NotFoundError("Session not found")
    index = await asyncio.to_thread(open_session_index, folder)
    immediate = all(_move.is_idle(creature.agent) for creature in creatures)
    state = _move.start_live_move(engine, graph_id, store, index, creatures, pwd)
    if immediate:
        await asyncio.shield(state.task)
    else:
        state.task.add_done_callback(lambda _: announce_change(engine, graph_id))
    announce_change(engine, graph_id)
    return {"pending": state.pending, "error": state.error}
