"""Prepare history changes beside the event loop."""

import asyncio
from collections.abc import Callable
from typing import Any, TypeVar

from kohakuterrarium.session.conversation.source import PreparedHistorySource
from kohakuterrarium.session.history.prefix_window import StandInNeededError
from kohakuterrarium.session.readonly.live import read_beside
from kohakuterrarium.session.store.records.conversation.snapshot import load_records

_T = TypeVar("_T")


class HistoryMovedError(Exception):
    """The agent's history changed while a change to it was being prepared."""


async def prepare_beside(
    agent: Any,
    captured: PreparedHistorySource,
    prepare: Callable[..., _T],
    /,
    *args: Any,
    window: Callable[[], list[dict] | None] | None = None,
    **kwargs: Any,
) -> _T:
    """Run ``prepare(agent, *args, events=, records=, **kwargs)`` on a worker.

    ``events`` and ``records`` are the agent's log and checkpoints. ``window``
    reads the part of the log that is tried before all of it. ``captured`` is
    the state the operation started from: :class:`HistoryMovedError` says that
    it, or the log, is no longer what ``prepare`` worked with.
    """
    store, name = agent.session_store, agent.config.name
    if store is None:
        return prepare(agent, *args, **kwargs)
    sequence = await store.run(store.event_sequence, name)
    records = await store.run(load_records, store, name)

    async def prepared_from(events: list[dict]) -> _T:
        return await asyncio.to_thread(
            prepare, agent, *args, events=events, records=records, **kwargs
        )

    part = None if window is None else await store.run(window)
    try:
        if part is None:
            raise StandInNeededError
        prepared = await prepared_from(part)
    except StandInNeededError:
        prepared = await prepared_from(await read_beside(store, _read_events, name))
    reached = await store.run(store.event_sequence, name)
    if reached != sequence or not captured.is_current(agent):
        raise HistoryMovedError(name)
    return prepared


async def look_up_beside(
    agent: Any, captured: PreparedHistorySource, look_up: Callable[[], _T]
) -> _T:
    """Run ``look_up``, which reads the agent's log index, on the store's thread.

    Raises :class:`HistoryMovedError` as :func:`prepare_beside` does.
    """
    store, name = agent.session_store, agent.config.name
    if store is None:
        return look_up()
    sequence = await store.run(store.event_sequence, name)
    found = await store.run(look_up)
    reached = await store.run(store.event_sequence, name)
    if reached != sequence or not captured.is_current(agent):
        raise HistoryMovedError(name)
    return found


def _read_events(reader: Any, name: str) -> list[dict]:
    return list(reader.get_events(name))
