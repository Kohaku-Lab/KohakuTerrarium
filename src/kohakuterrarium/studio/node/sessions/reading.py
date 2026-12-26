"""Read running sessions through the stores they write to.

A second connection to a file that is being written can fail on POSIX, so these
readings use the session's own store, on its thread.
"""

import asyncio
from pathlib import Path
from typing import Any

import kohakuterrarium.studio.persistence.viewer.diff as _diff
from kohakuterrarium.session.errors import SessionViewClosedError
from kohakuterrarium.session.history.records import history_detail
from kohakuterrarium.session.machines.holder import TEAM_KEY
from kohakuterrarium.session.readonly.live import read_beside
from kohakuterrarium.studio.node.sessions.open_store import require_open_store
from kohakuterrarium.studio.persistence.history import (
    history_index_from_store,
    history_page_from_store,
)
from kohakuterrarium.studio.persistence.teams.teams import named_by
from kohakuterrarium.studio.persistence.viewer.paths import normalize_session_stem
from kohakuterrarium.terrarium.creature.ops import agent_live_job_ids, works_now
from kohakuterrarium.terrarium.service.node.registry import node_op
from kohakuterrarium.utils.deferred import deferred

read_view = deferred("kohakuterrarium.studio.persistence.viewer.views:read_view")
view_named = deferred("kohakuterrarium.studio.persistence.viewer.views:view_named")

# A session that stops may have its last rows still to write.
CLOSES_WITHIN = 10.0


@node_op("sessions.path")
async def session_path(service: Any, *, name: str) -> str:
    """The file a running session writes to."""
    return str(require_open_store(service.engine, name)[1].path)


@node_op("sessions.team")
async def session_team(service: Any, *, name: str) -> dict[str, Any]:
    """``path``: the file a running session writes to; ``team``: whom it names as its team."""
    _, store = require_open_store(service.engine, name)
    return {
        "path": str(store.path),
        "team": named_by({TEAM_KEY: await store.run(store.meta.get, TEAM_KEY, None)}),
    }


@node_op("sessions.at_work")
async def sessions_at_work(service: Any) -> list[str]:
    """The names of the creatures that are in a turn or have a job that runs."""
    return [one.name for one in service.engine.list_creatures() if works_now(one)]


@node_op("sessions.conversation_id")
async def session_conversation_id(service: Any, *, name: str) -> str:
    """The id that a conversation keeps over restarts; empty when it has none."""
    _, store = require_open_store(service.engine, name)
    return str(store.meta.get("conversation_id") or "")


@node_op("sessions.view")
async def session_view(
    service: Any, *, name: str, view: str, args: dict[str, Any]
) -> dict[str, Any]:
    """A view of a running session; reading the whole log does not hold it up."""
    chosen = view_named(view)
    _, store = require_open_store(service.engine, name)
    path = Path(store.path)
    stem = normalize_session_stem(path)

    def build(opened: Any, session_name: str) -> dict[str, Any]:
        return chosen.build(opened, session_name, **args)

    if not chosen.whole_log:
        return await store.run(build, store, stem)
    try:
        return await read_beside(store, build, stem)
    except SessionViewClosedError:
        # The session stopped during the read; its file is complete once it is closed.
        await asyncio.to_thread(store.wait_closed, CLOSES_WITHIN)
        return await asyncio.to_thread(read_view, path, view, args)


@node_op("sessions.messages")
async def session_messages(service: Any, *, name: str, agent: str | None) -> tuple:
    """One side of a comparison: ``(messages, session name, agent)``."""
    _, store = require_open_store(service.engine, name)
    return await store.run(_diff._load_messages, Path(store.path), agent, store)


@node_op("sessions.history_index")
async def session_history_index(service: Any, *, name: str) -> dict[str, Any]:
    """Metadata and history targets of a running session."""
    _, store = require_open_store(service.engine, name)
    return await store.run(
        history_index_from_store, store, normalize_session_stem(Path(store.path))
    )


@node_op("sessions.history_page")
async def session_history_page(
    service: Any, *, name: str, target: str, **page: Any
) -> dict[str, Any]:
    """One bounded history page; work still under way is not shown as interrupted."""
    graph_id, store = require_open_store(service.engine, name)
    members = _members(service.engine, graph_id)
    live_job_ids: set[str] = set()
    for creature in members:
        if creature.agent is not None:
            live_job_ids |= agent_live_job_ids(creature.agent)
    return await store.run(
        history_page_from_store,
        store,
        session_id=graph_id,
        session_name=normalize_session_stem(Path(store.path)),
        target=target,
        live_job_ids=live_job_ids,
        is_processing=_is_processing(members, target),
        **page,
    )


@node_op("sessions.history_detail")
async def session_history_detail(
    service: Any, *, name: str, target: str, **record: Any
) -> dict[str, Any]:
    """The full value behind a history preview."""
    graph_id, store = require_open_store(service.engine, name)
    return await store.run(history_detail, store, target, session_id=graph_id, **record)


def _members(engine: Any, graph_id: str) -> list[Any]:
    try:
        graph = engine.get_graph(graph_id)
    except KeyError:
        return []
    return [
        engine.get_creature(creature_id)
        for creature_id in graph.creature_ids
        if creature_id in engine
    ]


def _is_processing(members: list[Any], target: str) -> bool:
    """Whether the target, or for a channel any member, is at work."""
    if not target.startswith("ch:"):
        named = [creature for creature in members if creature.name == target]
        members = named[:1] or members
    return any(getattr(creature.agent, "is_processing", False) for creature in members)
