"""Persistence viewer — tree / summary / turns / events / diff / export.

Read-only Session Viewer endpoints. Paths use
``/{session_name}/<noun>`` so mounting the router under ``/api/sessions``
preserves the public URLs.

A running session is asked of the node that writes it; a saved one is read from
its file in a worker thread, without changing ``last_active``.

In multi-node mode, each cluster member writes to a per-worker store mirrored
at ``<session_dir>/mirror/<member_sid>.kohakutr``. Viewer routes resolve every
member store and merge payloads according to each endpoint's response shape;
reading only the primary mirror would omit peer activity.
"""

import asyncio
from collections.abc import Callable
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response

import kohakuterrarium.studio.persistence.viewer.diff as _diff
from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routes.persistence._executor import (
    run_in_persistence_executor,
)
from kohakuterrarium.api.routes.persistence.cluster_merge import (
    merge_events,
    merge_summary,
    merge_tree,
    merge_turns,
)
from kohakuterrarium.api.session_folders import SessionFolders, get_session_folders
from kohakuterrarium.studio.persistence.live import SessionNotLiveError, ask_live
from kohakuterrarium.studio.persistence.session_index import (
    get_session_index_default,
)
from kohakuterrarium.studio.persistence.viewer.paths import normalize_session_stem
from kohakuterrarium.studio.persistence.viewer.timeline import merge_timeline_payloads
from kohakuterrarium.studio.sessions.cluster import fold as cluster_fold
from kohakuterrarium.terrarium.service.service import TerrariumService
from kohakuterrarium.utils.deferred import deferred

read_view = deferred("kohakuterrarium.studio.persistence.viewer.views:read_view")

router = APIRouter()


Member = tuple[str, Path]


def member_files(
    session_name: str, service: TerrariumService, folders: SessionFolders
) -> list[Member]:
    """The session files of a session: one, or one per member of a cluster.

    Members without a mirror yet are left out so the others remain viewable.
    """
    primary = cluster_fold.sid_to_primary(service).get(session_name, session_name)
    members = cluster_fold.cluster_groups(service).get(primary, {session_name})
    found = ((member, folders.find(member)) for member in sorted(members))
    return [(member, path) for member, path in found if path is not None]


async def member_files_or_404(
    session_name: str, service: TerrariumService, folders: SessionFolders
) -> list[Member]:
    members = await asyncio.to_thread(member_files, session_name, service, folders)
    if not members:
        raise HTTPException(404, f"Session not found: {session_name}")
    return members


def views_of_members(
    members: list[Member], view: str, args: dict[str, Any]
) -> list[tuple[str, Any]]:
    """The view of each member file, in order.

    A member that cannot be read, or has no such agent, is left out: an agent
    may exist in only a part of the cluster.
    """
    found: list[tuple[str, Any]] = []
    for member, path in members:
        try:
            found.append((member, read_view(path, view, args)))
        except Exception:  # noqa: BLE001 - member isolation is required
            continue
    return found


async def session_view(
    service: TerrariumService,
    folders: SessionFolders,
    session_name: str,
    view: str,
    args: dict[str, Any],
    *,
    merge: Callable[[list[tuple[str, Any]]], Any] | None = None,
    member_args: dict[str, Any] | None = None,
) -> Any:
    """A view of a running or saved session.

    ``merge`` joins the views of a cluster, built with ``member_args`` where they
    differ; without it the first member, which holds the primary agent, answers.
    """
    try:
        return await ask_live(
            service, "sessions.view", session_name, view=view, args=args
        )
    except SessionNotLiveError:
        members = await member_files_or_404(session_name, service, folders)
    if merge is None or len(members) == 1:
        return await asyncio.to_thread(read_view, members[0][1], view, args)
    return merge(
        await asyncio.to_thread(views_of_members, members, view, member_args or args)
    )


@router.get("/{session_name}/tree")
async def get_session_tree(
    session_name: str,
    service: TerrariumService = Depends(get_service),
    folders: SessionFolders = Depends(get_session_folders),
) -> dict[str, Any]:
    """The session with its forks, attached agents and what was merged into it."""
    tree = await session_view(
        service,
        folders,
        session_name,
        "tree",
        {},
        merge=lambda parts: merge_tree(parts, session_name),
    )
    merged = await run_in_persistence_executor(_merged_nodes, session_name, folders)
    edges = [
        {"from": node["id"], "to": tree["session_id"], "type": "merge"}
        for node in merged
    ]
    return {
        **tree,
        "nodes": [*tree["nodes"], *merged],
        "edges": [*tree["edges"], *edges],
    }


def _merged_nodes(session_name: str, folders: SessionFolders) -> list[dict[str, Any]]:
    """The sessions the list shows under this one, each with its ``row`` of the list."""
    path, folder = folders.locate(session_name)
    if path is None:
        return []
    index = get_session_index_default(folder)
    return [
        {
            "id": row["name"],
            "type": "session",
            "label": row["title"] or row["name"],
            "is_merged_stub": True,
            "row": {key: value for key, value in row.items() if key != "owners"},
        }
        for row in index.merged_under(normalize_session_stem(path))
    ]


@router.get("/{session_name}/summary")
async def get_session_summary(
    session_name: str,
    agent: str | None = None,
    service: TerrariumService = Depends(get_service),
    folders: SessionFolders = Depends(get_session_folders),
) -> dict[str, Any]:
    return await session_view(
        service,
        folders,
        session_name,
        "summary",
        {"agent": agent},
        merge=lambda parts: merge_summary(parts, session_name),
    )


@router.get("/{session_name}/exchanges")
async def get_session_exchanges(
    session_name: str,
    agent: str | None = None,
    limit: int = 3,
    service: TerrariumService = Depends(get_service),
    folders: SessionFolders = Depends(get_session_folders),
) -> dict[str, Any]:
    """The last ``limit`` quoted exchanges of the primary (or given) agent."""
    args = {"agent": agent, "limit": limit}
    return await session_view(service, folders, session_name, "exchanges", args)


@router.get("/{session_name}/turns")
async def get_session_turns(
    session_name: str,
    agent: str | None = None,
    from_turn: int | None = None,
    to_turn: int | None = None,
    limit: int = 200,
    offset: int = 0,
    aggregate: bool = False,
    service: TerrariumService = Depends(get_service),
    folders: SessionFolders = Depends(get_session_folders),
) -> dict[str, Any]:
    limit = max(1, min(limit, 1000))
    offset = max(0, offset)
    args = {
        "agent": agent,
        "from_turn": from_turn,
        "to_turn": to_turn,
        "limit": limit,
        "offset": offset,
        "aggregate": aggregate,
    }
    # The window is cut after the merge, so each member gives all rows up to its
    # end; a member without the asked agent must not be refused.
    whole_window = {**args, "limit": offset + limit, "offset": 0, "aggregate": True}
    return await session_view(
        service,
        folders,
        session_name,
        "turns",
        args,
        member_args=whole_window,
        merge=lambda parts: merge_turns(
            parts,
            session_name,
            limit=limit,
            offset=offset,
            from_turn=from_turn,
            to_turn=to_turn,
        ),
    )


@router.get("/{session_name}/export")
async def get_session_export(
    session_name: str,
    format: str = "md",
    agent: str | None = None,
    service: TerrariumService = Depends(get_service),
    folders: SessionFolders = Depends(get_session_folders),
) -> Response:
    """Stream a session transcript in ``md``, ``html``, or ``jsonl``.

    Cluster exports contain only the first resolved member. Combining members
    requires format-specific framing rather than raw concatenation.
    """
    kind = format.lower()
    export = await session_view(
        service, folders, session_name, "export", {"format": kind, "agent": agent}
    )
    return Response(
        content=export["body"],
        media_type=export["content_type"],
        headers={
            "Content-Disposition": f'attachment; filename="{export["name"]}.{kind}"'
        },
    )


async def _messages(
    service: TerrariumService,
    folders: SessionFolders,
    session_name: str,
    agent: str | None,
    missing: str,
) -> tuple:
    """One side of a comparison: ``(messages, session name, agent)``."""
    try:
        return await ask_live(service, "sessions.messages", session_name, agent=agent)
    except SessionNotLiveError:
        path = await asyncio.to_thread(folders.find, session_name)
    if path is None:
        raise HTTPException(404, f"{missing}: {session_name}")
    return await asyncio.to_thread(_diff._load_messages, path, agent)


@router.get("/{session_name}/diff")
async def get_session_diff(
    session_name: str,
    other: str,
    agent: str | None = None,
    service: TerrariumService = Depends(get_service),
    folders: SessionFolders = Depends(get_session_folders),
) -> dict[str, Any]:
    """Return a structured diff against another session.

    Cluster sessions compare only their first resolved member because a
    multi-member diff requires an explicit member-pair selection policy.
    """
    one, two = await asyncio.gather(
        _messages(service, folders, session_name, agent, "Session not found"),
        _messages(service, folders, other, agent, "Other session not found"),
    )
    return await asyncio.to_thread(_diff.merge_diff_payload, one, two)


@router.get("/{session_name}/timeline")
async def get_session_timeline(
    session_name: str,
    agent: str | None = None,
    limit: int = 20000,
    service: TerrariumService = Depends(get_service),
    folders: SessionFolders = Depends(get_session_folders),
) -> dict[str, Any]:
    """Compact per-event timing spans for the trace-tab lane overview."""
    limit = max(1, min(limit, 50000))
    return await session_view(
        service,
        folders,
        session_name,
        "timeline",
        {"agent": agent, "limit": limit},
        merge=lambda parts: merge_timeline_payloads(parts, session_name, limit=limit),
    )


@router.get("/{session_name}/events")
async def get_session_events(
    session_name: str,
    agent: str | None = None,
    turn_index: int | None = None,
    types: str | None = None,
    from_ts: float | None = None,
    to_ts: float | None = None,
    limit: int = 200,
    cursor: int | None = None,
    service: TerrariumService = Depends(get_service),
    folders: SessionFolders = Depends(get_session_folders),
) -> dict[str, Any]:
    limit = max(1, min(limit, 1000))
    args = {
        "agent": agent,
        "turn_index": turn_index,
        "types": types,
        "from_ts": from_ts,
        "to_ts": to_ts,
        "limit": limit,
        "cursor": cursor,
    }
    return await session_view(
        service,
        folders,
        session_name,
        "events",
        args,
        merge=lambda parts: merge_events(parts, session_name, limit=limit),
    )
