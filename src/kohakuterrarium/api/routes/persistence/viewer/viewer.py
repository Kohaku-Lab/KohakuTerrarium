"""Persistence viewer — tree / summary / turns / events / diff / export.

Read-only Session Viewer endpoints. Paths use
``/{session_name}/<noun>`` so mounting the router under ``/api/sessions``
preserves the public URLs.

A running session is asked of the node that writes it; a saved one is read from
its file in a worker thread, without changing ``last_active``.

A team on several machines has one session file for each of them, here a copy at
``<session_dir>/mirror/``. Every route reads all of them and joins the answers.
"""

import asyncio
import sys
from collections.abc import Callable
from functools import partial
from pathlib import Path
from typing import Any, Literal

from fastapi import Depends, HTTPException
from fastapi.responses import Response

import kohakuterrarium.studio.persistence.viewer.diff as _diff
from kohakuterrarium.api.answers.file_answer import attachment, raw_file_answer
from kohakuterrarium.api.caller.asked_call import asked_call
from kohakuterrarium.api.caller.session_folders import (
    SessionFolders,
    get_session_folders,
)
from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routes.persistence._executor import (
    run_in_persistence_executor,
)
from kohakuterrarium.api.routes.persistence.saved_parts import (
    first_that_has,
    member_files_or_404,
    parts_or_404,
    read_part,
    read_whole,
    whole_or_404,
)
from kohakuterrarium.api.routes.persistence.viewer.cluster_merge import (
    as_removed,
    merge_exchanges,
    merge_exports,
    merge_summary,
    merge_tree,
    merge_turns,
)
from kohakuterrarium.api.routing import Router
from kohakuterrarium.errors import NotFoundError
from kohakuterrarium.session.machines.holder import MIRROR_FOLDER
from kohakuterrarium.studio.persistence.session_index import (
    get_session_index_default,
)
from kohakuterrarium.studio.persistence.teams.teams import Part, in_removed
from kohakuterrarium.studio.persistence.viewer.paths import normalize_session_stem
from kohakuterrarium.terrarium.service.service import TerrariumService
from kohakuterrarium.utils.deferred import deferred

known_as = deferred("kohakuterrarium.studio.persistence.files.known_as:known_as")
raw_file = deferred("kohakuterrarium.studio.persistence.files.raw:raw_file")
whole_file = deferred("kohakuterrarium.studio.persistence.files.raw:whole_file")
read_view = deferred("kohakuterrarium.studio.persistence.viewer.views:read_view")
views_of = deferred("kohakuterrarium.studio.persistence.teams.left:views_of")

router = Router()


async def session_view(
    service: TerrariumService,
    folders: SessionFolders,
    session_name: str,
    view: str,
    args: dict[str, Any],
    *,
    merge: Callable[[list[tuple[str, Any]]], Any] | None = None,
    member_args: dict[str, Any] | None = None,
    removed_args: dict[str, Any] | None = None,
    with_removed: bool = True,
) -> Any:
    """A view of a running or saved session, of all machines of its team, and of who was
    removed from it there.

    ``merge`` joins the views of a team, built with ``member_args`` where they
    differ, and ``removed_args`` more for who was removed. A part that cannot be read, or
    has no such agent, is left out. Without ``merge`` it is the view of one agent, and the
    first part that has it answers, one that was removed when no other has.
    """
    look = whole_or_404 if with_removed else parts_or_404
    every = await look(session_name, service, folders)
    members = [part for part in every if part.path is not None and not part.removed]
    removed = [part for part in every if part.removed]
    key = "parent" if args.get("parent") else "agent"
    chosen = args.get(key) or ""
    if (one := in_removed(chosen, removed)) is not None:
        return await _of_removed(one[0], view, {**args, key: one[1]})
    if chosen:
        own = chosen.partition(":")[0]
        named, removed = [part for part in removed if own in part.creatures], []
    else:
        named = []
    alone, single = len(members) + len(removed) == 1, len(members) == 1
    asked = args if alone or member_args is None else member_args

    def ask(part: Part) -> Any:
        name = session_name if single else part.name
        read = partial(read_view, part.path, view, asked)
        told = {"view": view, "args": asked}
        return read_part(service, name, "sessions.view", told, part.path, read)

    if merge is None or alone:
        return await first_that_has(
            [partial(ask, part) for part in members]
            + [partial(_of_removed, part, view, args) for part in reversed(named)]
        )
    answers = await asyncio.gather(*map(ask, members), return_exceptions=True)
    found = [
        (part.name, answer)
        for part, answer in zip(members, answers, strict=True)
        if not isinstance(answer, BaseException)
    ]
    if not found:
        raise answers[0]
    gone = {**asked, **(removed_args or {})}
    left = await asyncio.to_thread(views_of, removed, view, gone)
    return merge(found + [(part.name, as_removed(one, part)) for part, one in left])


async def _of_removed(part: Part, view: str, args: dict[str, Any]) -> Any:
    """A view of who was removed on another machine, with the names it has in the team."""
    read = partial(read_view, part.path, view, args)
    return as_removed(await asyncio.to_thread(read_whole, [part.path], read), part)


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
    members = await member_files_or_404(session_name, service, folders)
    merged = await run_in_persistence_executor(_merged_nodes, members[0][1])
    await run_in_persistence_executor(_say_titles, folders, tree["nodes"])
    edges = [
        {"from": node["id"], "to": tree["session_id"], "type": "merge"}
        for node in merged
    ]
    return {
        **tree,
        "nodes": [*tree["nodes"], *merged],
        "edges": [*tree["edges"], *edges],
    }


@router.get("/{session_name}/calls/{job_id}")
async def get_session_call(
    session_name: str,
    job_id: str,
    agent: str,
    which: dict[str, Any] = Depends(asked_call),
    service: TerrariumService = Depends(get_service),
    folders: SessionFolders = Depends(get_session_folders),
) -> dict[str, Any]:
    """One call with all of its arguments and its result, or a piece of its whole output."""
    asked = {"agent": agent, "job_id": job_id, **which}
    try:
        return await session_view(service, folders, session_name, "call", asked)
    except NotFoundError as exc:
        raise HTTPException(404, str(exc)) from exc


def _say_titles(folders: SessionFolders, nodes: list[dict[str, Any]]) -> None:
    """Give the forks and the original in ``nodes`` the ``title`` the list shows."""
    wanted = {node["name"]: node for node in nodes if node.get("name")}
    if not wanted:
        return
    for row in folders.index().matching(every_file=True):
        if node := wanted.get(row["name"]):
            said = row.get("title") or row.get("summary") or row["preview"]
            node["title"] = said or row.get("kt_name") or ""
    for name, node in wanted.items():
        # A fork made just now is in no index yet.
        if "title" not in node and (path := folders.find(name)) is not None:
            node["title"] = known_as(path)["title"]


def _merged_nodes(path: Path) -> list[dict[str, Any]]:
    """The sessions the list shows under this one, each with its ``row`` of the list."""
    mirrored = path.parent.name == MIRROR_FOLDER
    folder = path.parent.parent if mirrored else path.parent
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
    only: Literal["subagents"] | None = None,
    service: TerrariumService = Depends(get_service),
    folders: SessionFolders = Depends(get_session_folders),
) -> dict[str, Any]:
    """Totals and hot turns; ``only=subagents`` gives just what those used and, in ``left``, each creature that left."""
    view, args = ("subagent_usage", {}) if only else ("summary", {"agent": agent})
    return await session_view(
        service,
        folders,
        session_name,
        view,
        args,
        merge=lambda parts: merge_summary(parts, session_name),
        removed_args={"gone": True} if only else None,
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
    return await session_view(
        service,
        folders,
        session_name,
        "exchanges",
        args,
        merge=lambda parts: merge_exchanges(parts, session_name),
        with_removed=False,
    )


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
    if not aggregate:
        return await session_view(service, folders, session_name, "turns", args)
    return await session_view(
        service,
        folders,
        session_name,
        "turns",
        args,
        member_args={**args, "limit": sys.maxsize, "offset": 0},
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
    """Stream a session transcript in ``md``, ``html``, or ``jsonl``."""
    kind = format.lower()
    export = await session_view(
        service,
        folders,
        session_name,
        "export",
        {"format": kind, "agent": agent},
        merge=lambda parts: merge_exports(parts, kind),
    )
    return Response(
        content=export["body"],
        media_type=export["content_type"],
        headers={"Content-Disposition": attachment(f"{export['name']}.{kind}")},
    )


@router.get("/{session_name}/file")
async def get_session_file(
    session_name: str,
    whole: bool = False,
    folders: SessionFolders = Depends(get_session_folders),
) -> Response:
    """The session as one file, also while it runs; a damaged one as it is.

    A damaged file with a write-ahead log beside it is a zip archive of both. With
    ``whole`` the file is named after the title, and the pictures and files of a session
    that has any come along in a zip archive; ``POST /import`` takes either.
    """
    path = await run_in_persistence_executor(folders.find, session_name)
    if path is None:
        raise HTTPException(404, f"Session not found: {session_name}")
    take = whole_file if whole else raw_file
    return raw_file_answer(await run_in_persistence_executor(take, path))


async def _messages(
    service: TerrariumService,
    folders: SessionFolders,
    session_name: str,
    agent: str | None,
) -> tuple:
    """One side of a comparison: ``(messages, session name, agent)``."""
    parts = await whole_or_404(session_name, service, folders)
    if (one := in_removed(agent, parts)) is not None:
        part, own = one
        read = partial(_diff._load_messages, part.path, own)
        return await asyncio.to_thread(read_whole, [part.path], read)
    members = [part for part in parts if part.path is not None and not part.removed]
    return await first_that_has(
        [
            partial(
                read_part,
                service,
                part.name if len(members) > 1 else session_name,
                "sessions.messages",
                {"agent": agent},
                part.path,
                partial(_diff._load_messages, part.path, agent),
            )
            for part in members
        ]
    )


@router.get("/{session_name}/diff")
async def get_session_diff(
    session_name: str,
    other: str,
    agent: str | None = None,
    service: TerrariumService = Depends(get_service),
    folders: SessionFolders = Depends(get_session_folders),
) -> dict[str, Any]:
    """Return a structured diff of one conversation against another session.

    Without ``agent`` it is that of the first agent of each.
    """
    one, two = await asyncio.gather(
        _messages(service, folders, session_name, agent),
        _messages(service, folders, other, agent),
    )
    return await asyncio.to_thread(_diff.merge_diff_payload, one, two)


@router.get("/{session_name}/timeline")
async def get_session_timeline(
    session_name: str,
    agent: str | None = None,
    limit: int = 20000,
    after: int | None = None,
    service: TerrariumService = Depends(get_service),
    folders: SessionFolders = Depends(get_session_folders),
) -> dict[str, Any]:
    """Compact per-event timing spans for the trace-tab lane overview.

    ``after`` is the last event a page has: it gets what is new since then.
    """
    limit = max(1, min(limit, 50000))
    args = {"agent": agent, "limit": limit}
    if after is not None:
        # A machine with an older KT does not know it.
        args["after"] = after
    return await session_view(
        service,
        folders,
        session_name,
        "timeline",
        args,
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
    )
