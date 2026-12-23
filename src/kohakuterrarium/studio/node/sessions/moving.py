"""Move the workspace of a running session."""

import asyncio
from pathlib import Path
from typing import Any

from kohakuterrarium.errors import NotFoundError
from kohakuterrarium.studio.node.sessions.open_store import open_store_entry
from kohakuterrarium.studio.persistence import workspace_move as _move
from kohakuterrarium.studio.persistence.session_index import get_session_index_default
from kohakuterrarium.terrarium.service.node.registry import node_op


@node_op("sessions.clear_move_error")
async def clear_move_error(service: Any, *, name: str) -> None:
    """Forget that the last move of a session failed."""
    _move.clear_live_error(service.engine, name)


@node_op("sessions.move")
async def move_session(
    service: Any, *, name: str, pwd: str, session_dir: str
) -> dict[str, Any]:
    """Move a session to ``pwd``, at once when idle, else when its turns end.

    Only a session saved in ``session_dir`` is moved.
    """
    engine = service.engine
    entry = open_store_entry(engine, name)
    graph_id = entry[0] if entry else name
    creatures = _move.live_creatures(engine, graph_id)
    _move.require_movable(
        _move.live_reason(None, creatures, persisted=entry is not None)
    )
    store = entry[1]
    if Path(store.path).resolve().parent != Path(session_dir).resolve():
        raise NotFoundError("Session not found")
    index = await asyncio.to_thread(get_session_index_default, Path(session_dir))
    immediate = all(_move.is_idle(creature.agent) for creature in creatures)
    state = _move.start_live_move(engine, graph_id, store, index, creatures, pwd)
    if immediate:
        await asyncio.shield(state.task)
    return {"pending": state.pending, "error": state.error}
