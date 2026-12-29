"""Name, summarize and fork running sessions."""

from pathlib import Path
from typing import Any

import kohakuterrarium.studio.sessions.summary.edit as _edit
from kohakuterrarium.session.machines.holder import name_team
from kohakuterrarium.session.readonly.live import read_beside
from kohakuterrarium.session.store.owners import add_owners
from kohakuterrarium.studio.node.sessions.changing.members import rename_session
from kohakuterrarium.studio.node.sessions.listed import show_in_lists
from kohakuterrarium.studio.node.sessions.open_store import (
    require_open_store,
    restoring_store_entry,
)
from kohakuterrarium.studio.persistence.fork import end_of_turn, fork_session_handler
from kohakuterrarium.terrarium.service.node.registry import node_op
from kohakuterrarium.terrarium.session.observers import announce_change


@node_op("sessions.set_summary")
async def set_summary(service: Any, *, name: str, text: str) -> dict[str, Any]:
    """Store a hand-written summary; empty text returns it to automatic writing."""
    graph_id, store = require_open_store(service.engine, name)
    record = await _edit.set_user_summary(store, text)
    await show_in_lists(service.engine, graph_id)
    return record


@node_op("sessions.refresh_summary")
async def refresh_summary(service: Any, *, name: str) -> dict[str, Any]:
    """Write the summary of a running session anew."""
    graph_id, store = require_open_store(service.engine, name)
    record = await _edit.regenerate(store)
    await show_in_lists(service.engine, graph_id)
    return record


@node_op("sessions.set_title")
async def set_title(service: Any, *, name: str, title: str) -> dict[str, Any]:
    """Name a session that runs or is being resumed, and say its id; empty text clears
    the name."""
    coming = restoring_store_entry(service.engine, name)
    graph_id, store = coming or require_open_store(service.engine, name)
    if title:
        rename_session(service, graph_id, title)
    else:
        await _edit.set_title(store, title)
    if coming:
        await _edit.reindex(store)
    await show_in_lists(service.engine, graph_id)
    return {"title": title, "session_id": graph_id}


@node_op("sessions.add_owner")
async def add_owner(service: Any, *, name: str, owner: str) -> None:
    """Note ``owner`` (an opaque name) as one who started the session."""
    graph_id, store = require_open_store(service.engine, name)
    await store.run(add_owners, store, [owner])
    announce_change(service.engine, graph_id)


@node_op("sessions.note_team")
async def note_team(
    service: Any, *, name: str, members: list[Any], at: float | None = None
) -> None:
    """Save which sessions, on which machines, are a team with this one since ``at``;
    none if empty."""
    graph_id, store = require_open_store(service.engine, name)
    await store.run(name_team, store.meta, members, at)
    await show_in_lists(service.engine, graph_id)


@node_op("sessions.turn_end")
async def turn_end(
    service: Any, *, name: str, agent: str | None, turn: int, branch: int | None
) -> int:
    """The id of the last event of a turn of a running session."""
    _, store = require_open_store(service.engine, name)
    await store.run(store.flush)
    return await read_beside(store, end_of_turn, agent, turn, branch)


@node_op("sessions.last_event")
async def last_event(service: Any, *, name: str) -> int:
    """The id of the last event a running session has written until now."""
    _, store = require_open_store(service.engine, name)
    await store.run(store.flush)
    return store.global_max_event_id


@node_op("sessions.fork")
async def fork_session(
    service: Any,
    *,
    name: str,
    at_event_id: int | None = None,
    at_turn: int | None = None,
    agent: str | None = None,
    branch: int | None = None,
    mutate_kind: str | None = None,
    mutate_args: dict[str, Any] | None = None,
    fork_name: str | None = None,
    may_be_empty: bool = False,
    moment: float | None = None,
) -> dict[str, Any]:
    """Fork a running session with everything it has written so far."""
    _, store = require_open_store(service.engine, name)
    await store.run(store.flush)
    return await fork_session_handler(
        Path(store.path),
        at_event_id=at_event_id,
        at_turn=at_turn,
        agent=agent,
        branch=branch,
        mutate_kind=mutate_kind,
        mutate_args=mutate_args,
        name=fork_name,
        store=store,
        may_be_empty=may_be_empty,
        moment=moment,
    )
