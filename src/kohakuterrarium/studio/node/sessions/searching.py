"""Search the history of running sessions, and build the index a search uses."""

import asyncio
import threading
from collections.abc import Callable
from functools import partial
from pathlib import Path
from typing import Any

from kohakuterrarium.errors import ConflictError
from kohakuterrarium.studio.node.sessions.open_store import require_open_store
from kohakuterrarium.studio.sessions.search.build import build_index, index_status_of
from kohakuterrarium.studio.sessions.search.search import (
    prepare_search,
    search_session_history,
)
from kohakuterrarium.terrarium.creature.naming import (
    find_called,
    graph_members,
    record_key,
)
from kohakuterrarium.terrarium.service.node.registry import node_op
from kohakuterrarium.utils.limits import keeping_limits

# The session files whose index is being built. Two builds of one would each
# clear what the other wrote.
_BUILDING: set[Path] = set()


class BuildStoppedError(BaseException):
    """Ends the thread of a cancelled build."""


@node_op("sessions.search_history")
async def search_history(service: Any, *, name: str, **query: Any) -> dict[str, Any]:
    """``query`` holds the arguments of :func:`search_session_history`."""
    graph_id, store = require_open_store(service.engine, name)
    if address := query.get("agent"):
        members = graph_members(service.engine, graph_id)
        member = next(
            (c for c in members if c.creature_id == address), None
        ) or find_called(members, address)
        if member is not None:
            query["agent"] = record_key(member)
    return await search_session_history(
        Path(store.path), engine=service.engine, **query
    )


@node_op("sessions.prepare_search")
async def prepare_history_search(
    service: Any, *, name: str, wait: float = 0.0
) -> dict[str, int]:
    """Have the index of a running session completed; how far it is."""
    _, store = require_open_store(service.engine, name)
    return await prepare_search(Path(store.path), engine=service.engine, wait=wait)


@node_op("sessions.search_status")
async def search_status(service: Any, *, name: str) -> dict[str, Any]:
    """What the search index of a running session holds."""
    _, store = require_open_store(service.engine, name)
    return await store.run(index_status_of, store)


@node_op("sessions.build_search_index", job=True)
async def build_search_index(
    service: Any, *, progress: Callable[..., None], path: str, **options: Any
) -> dict[str, Any]:
    """Build the index of a session file; ``options`` go to :func:`build_index`.

    A cancelled build stops at its next report of progress. Until then its
    session takes no other build.
    """
    file = Path(path).resolve()
    if file in _BUILDING:
        raise ConflictError(
            "another build is already running for this session; "
            "wait for it to finish or cancel it first"
        )
    stopped = threading.Event()

    def report(frame: dict[str, Any]) -> None:
        if stopped.is_set():
            raise BuildStoppedError
        progress(**frame)

    _BUILDING.add(file)
    building = asyncio.get_running_loop().run_in_executor(
        None, keeping_limits(partial(build_index, file, progress=report, **options))
    )
    building.add_done_callback(partial(_built, file))
    try:
        return await asyncio.shield(building)
    finally:
        stopped.set()


def _built(file: Path, building: asyncio.Future) -> None:
    _BUILDING.discard(file)
    if not building.cancelled():
        building.exception()  # A build whose caller left reports to nobody.
