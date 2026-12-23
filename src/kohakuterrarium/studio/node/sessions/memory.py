"""Search the history of running sessions."""

from pathlib import Path
from typing import Any

from kohakuterrarium.studio.node.sessions.open_store import require_open_store
from kohakuterrarium.studio.sessions.memory.build import index_status_of
from kohakuterrarium.studio.sessions.memory.search import search_session_memory
from kohakuterrarium.terrarium.service.node.registry import node_op


@node_op("sessions.search_memory")
async def search_memory(
    service: Any, *, name: str, q: str, mode: str, k: int, agent: str | None
) -> dict[str, Any]:
    _, store = require_open_store(service.engine, name)
    return await search_session_memory(
        Path(store.path), q=q, mode=mode, k=k, agent=agent, engine=service.engine
    )


@node_op("sessions.memory_status")
async def memory_status(service: Any, *, name: str) -> dict[str, Any]:
    """What the search index of a running session holds."""
    _, store = require_open_store(service.engine, name)
    return await store.run(index_status_of, store)
