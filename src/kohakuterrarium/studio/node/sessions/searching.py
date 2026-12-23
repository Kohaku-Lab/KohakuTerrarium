"""Search the history of running sessions."""

from pathlib import Path
from typing import Any

from kohakuterrarium.studio.node.sessions.open_store import require_open_store
from kohakuterrarium.studio.sessions.search.build import index_status_of
from kohakuterrarium.studio.sessions.search.search import search_session_history
from kohakuterrarium.terrarium.service.node.registry import node_op


@node_op("sessions.search_history")
async def search_history(service: Any, *, name: str, **query: Any) -> dict[str, Any]:
    """``query`` holds the arguments of :func:`search_session_history`."""
    _, store = require_open_store(service.engine, name)
    return await search_session_history(
        Path(store.path), engine=service.engine, **query
    )


@node_op("sessions.search_status")
async def search_status(service: Any, *, name: str) -> dict[str, Any]:
    """What the search index of a running session holds."""
    _, store = require_open_store(service.engine, name)
    return await store.run(index_status_of, store)
