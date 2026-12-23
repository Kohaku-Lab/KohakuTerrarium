"""Name, summarize and fork running sessions, and delete their pearls."""

import asyncio
from pathlib import Path
from typing import Any

import kohakuterrarium.studio.sessions.summary.edit as _edit
from kohakuterrarium.session.machines import TEAM_KEY
from kohakuterrarium.session.store.owners import add_owners
from kohakuterrarium.studio.node.sessions.members import rename_session
from kohakuterrarium.studio.node.sessions.open_store import require_open_store
from kohakuterrarium.studio.persistence.fork import fork_session_handler
from kohakuterrarium.studio.sessions import index_hooks
from kohakuterrarium.terrarium.creature.naming import graph_members, record_key
from kohakuterrarium.terrarium.service.node.registry import node_op
from kohakuterrarium.utils.deferred import deferred

delete_saved_pearl = deferred(
    "kohakuterrarium.session.pearls.deletion:delete_saved_pearl"
)


async def _show_in_lists(graph_id: str) -> None:
    hook = index_hooks.registry().get(graph_id)
    if hook is not None:
        await asyncio.to_thread(hook.flush)


@node_op("sessions.set_summary")
async def set_summary(service: Any, *, name: str, text: str) -> dict[str, Any]:
    """Store a hand-written summary; empty text returns it to automatic writing."""
    graph_id, store = require_open_store(service.engine, name)
    record = await _edit.set_user_summary(store, text)
    await _show_in_lists(graph_id)
    return record


@node_op("sessions.refresh_summary")
async def refresh_summary(service: Any, *, name: str) -> dict[str, Any]:
    """Write the summary of a running session anew."""
    graph_id, store = require_open_store(service.engine, name)
    record = await _edit.regenerate(store)
    await _show_in_lists(graph_id)
    return record


@node_op("sessions.set_title")
async def set_title(service: Any, *, name: str, title: str) -> dict[str, Any]:
    """Name a running session; empty text clears the stored name."""
    graph_id, store = require_open_store(service.engine, name)
    if title:
        rename_session(service, graph_id, title)
    else:
        await _edit.set_title(store, title)
    await _show_in_lists(graph_id)
    return {"title": title}


@node_op("sessions.delete_pearl")
async def delete_pearl(
    service: Any, *, name: str, creature: str, pearl_id: str
) -> None:
    """Delete a pearl of ``creature``, by the name the session records it under."""
    graph_id, store = require_open_store(service.engine, name)
    for member in graph_members(service.engine, graph_id):
        if record_key(member) == creature:
            await service.delete_pearl(member.creature_id, pearl_id=pearl_id)
            return
    await store.run(delete_saved_pearl, store, creature, pearl_id)


@node_op("sessions.add_owner")
async def add_owner(service: Any, *, name: str, owner: str) -> None:
    """Note ``owner`` (an opaque name) as one who started the session."""
    _, store = require_open_store(service.engine, name)
    await store.run(add_owners, store, [owner])


@node_op("sessions.note_team")
async def note_team(service: Any, *, name: str, members: list[Any]) -> None:
    """Save which sessions, on which machines, are a team with this one; none if empty."""
    _, store = require_open_store(service.engine, name)
    if members:
        await store.run(store.meta.update, {TEAM_KEY: members})
    else:
        await store.run(store.meta.pop, TEAM_KEY, None)


@node_op("sessions.fork")
async def fork_session(
    service: Any,
    *,
    name: str,
    at_event_id: int,
    mutate_kind: str | None = None,
    mutate_args: dict[str, Any] | None = None,
    fork_name: str | None = None,
) -> dict[str, Any]:
    """Fork a running session with everything it has written so far."""
    _, store = require_open_store(service.engine, name)
    await store.run(store.flush)
    return await fork_session_handler(
        Path(store.path),
        at_event_id=at_event_id,
        mutate_kind=mutate_kind,
        mutate_args=mutate_args,
        name=fork_name,
        store=store,
    )
