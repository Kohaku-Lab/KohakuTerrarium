"""The ``sessions.events`` stream: what is appended to the file of a live session."""

import asyncio
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from kohakuterrarium.errors import SessionNotFoundError
from kohakuterrarium.session.files import normalize_session_stem
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.events.discovery import is_beside
from kohakuterrarium.studio.sessions.registry import stores_for
from kohakuterrarium.terrarium.service.node.registry import node_stream
from kohakuterrarium.terrarium.service.node.stream import NodePort
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# A viewer that lags misses new events, so that waiting ones take little memory.
WAITING_EVENTS = 1000


def find_store(
    session_name: str, stores: dict[str, SessionStore]
) -> SessionStore | None:
    """The open file of a session, by graph id or by the name of the saved session."""
    if (direct := stores.get(session_name)) is not None:
        return direct
    return _with_stem(session_name, stores.values())


def _with_stem(name: str, stores: Iterable[SessionStore | None]) -> SessionStore | None:
    for store in stores:
        if store is None:
            continue
        if normalize_session_stem(Path(store.path)) == name:
            return store
    return None


def is_of_agent(key: str, agent: str) -> bool:
    """Whether an event key (``<agent>:e<seq>``) is of ``agent`` or attached to it, but
    not beside it."""
    owner = key.rpartition(":e")[0]
    is_attached = owner.startswith(f"{agent}:attached:") and not is_beside(owner)
    return owner == agent or is_attached


@node_stream("sessions.events")
async def watch_events(
    service: LocalTerrariumService,
    port: NodePort,
    *,
    session_name: str,
    agent: str | None,
) -> None:
    """Send every new event of a session, or those of one creature in it."""
    stores = {**service.engine._session_stores, **stores_for(service)}
    store = find_store(session_name, stores)
    if store is None:
        raise SessionNotFoundError(f"session {session_name!r} is not live")
    loop = asyncio.get_running_loop()
    events: asyncio.Queue[dict[str, Any]] = asyncio.Queue(WAITING_EVENTS)

    def add(event: dict[str, Any]) -> None:
        try:
            events.put_nowait(event)
        except asyncio.QueueFull:
            logger.debug("a viewer of session events lags; one is left out")

    def heard(key: str, data: dict[str, Any]) -> None:
        if agent is not None and not is_of_agent(key, agent):
            return
        try:
            loop.call_soon_threadsafe(add, {"type": "event", "key": key, "event": data})
        except RuntimeError:
            # A thread can still write while the loop closes.
            return

    store.subscribe(heard)
    try:
        port.ready({}, takes_input=False)
        while True:
            # Waits while the viewer is behind, so that ``events`` can fill.
            await port.send(await events.get())
    finally:
        store.unsubscribe(heard)


__all__ = ["find_store", "is_of_agent", "watch_events"]
