"""Pearls of all saved sessions: what the creatures made, whether they run or not.

Mounted at ``/api/pearls``. The list covers the sessions the caller's session list
shows and opens a session file only to read it, once per change of that file.
"""

import asyncio
from collections.abc import Sequence
from pathlib import Path
from typing import TYPE_CHECKING, Any

from fastapi import APIRouter, Depends, HTTPException

from kohakuterrarium.api.auth import User, get_optional_user
from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routes.persistence._executor import (
    run_in_persistence_executor,
)
from kohakuterrarium.api.session_folders import SessionFolders, get_session_folders
from kohakuterrarium.studio.persistence.projects import annotate_rows, session_scope
from kohakuterrarium.studio.persistence.session_index import (
    get_session_index_default,
)
from kohakuterrarium.studio.persistence.session_index.joined import JoinedIndex
from kohakuterrarium.studio.persistence.session_index.refresh import reconcile_guarded
from kohakuterrarium.terrarium.service.service import TerrariumService
from kohakuterrarium.utils.deferred import deferred

if TYPE_CHECKING:
    from kohakuterrarium.studio.persistence.session_index.pearls import Shelf

delete_pearl_of = deferred(
    "kohakuterrarium.studio.sessions.pearl_deletion:delete_pearl_of"
)
pearl_of_file = deferred("kohakuterrarium.session.pearls.shelf:pearl_of_file")
collect_pearls = deferred(
    "kohakuterrarium.studio.persistence.session_index.pearls:collect_pearls"
)

router = APIRouter()

_PEARL = "/{session_name}/{creature}/{pearl_id}"

MAX_LIST_LIMIT = 1000
# How long one request reads session files before it answers with what it has.
READ_SECONDS = 1.5
_SESSION_FIELDS = (
    "name",
    "title",
    "summary",
    "preview",
    "agents",
    "config_path",
    "terrarium_name",
    "node_id",
    "pwd",
    "project",
    "status",
    "last_active",
)


def _list_pearls(
    listed: Sequence[tuple[Path, str | None]],
    *,
    search: str,
    kind: str | None,
    limit: int,
    offset: int,
    refresh: bool,
    user_id: int | None,
) -> dict[str, Any]:
    parts = []
    for session_dir, owner in listed:
        index = get_session_index_default(session_dir)
        if refresh:
            reconcile_guarded(session_dir, index, full_rescan=False)
        parts.append((index, owner))
    joined = JoinedIndex(*parts)
    shelf = collect_pearls(joined, seconds=READ_SECONDS)
    view, _ = session_scope(joined, None, user_id=user_id)
    annotate_rows(view, shelf.sessions.values())
    found = _matching(shelf, search, kind)
    limit, offset = max(1, min(limit, MAX_LIST_LIMIT)), max(0, offset)
    page = found[offset : offset + limit]
    shown = {pearl["session"] for pearl in page}
    return {
        "pearls": page,
        "sessions": {
            name: {field: row.get(field) for field in _SESSION_FIELDS}
            for name, row in shelf.sessions.items()
            if name in shown
        },
        "total": len(found),
        "unread": shelf.unread,
    }


def _matching(shelf: "Shelf", search: str, kind: str | None) -> list[dict[str, Any]]:
    """The pearls of ``kind`` whose own or session's words hold every word searched."""
    words = search.casefold().split()

    def holds(pearl: dict[str, Any]) -> bool:
        row = shelf.sessions[pearl["session"]]
        project = row.get("project") or {}
        text = "\n".join(
            str(part or "")
            for part in (
                pearl["title"],
                pearl["creature"],
                pearl["session"],
                row.get("title"),
                row.get("summary"),
                row.get("preview"),
                row.get("terrarium_name"),
                project.get("name"),
            )
        ).casefold()
        return all(word in text for word in words)

    return [
        pearl
        for pearl in shelf.pearls
        if kind in (None, pearl["kind"]) and holds(pearl)
    ]


@router.get("")
async def list_all_pearls(
    search: str = "",
    kind: str | None = None,
    limit: int = 60,
    offset: int = 0,
    refresh: bool = False,
    folders: SessionFolders = Depends(get_session_folders),
    user: User | None = Depends(get_optional_user),
):
    """The newest version of each pearl, those changed last first.

    ``search`` covers the title, the creature, the session and its project; ``kind``
    is ``page``, ``doc``, ``code`` or ``image``. ``unread`` counts the sessions not
    read yet: asking again goes on with them. ``refresh`` looks for new files first.
    """
    return await run_in_persistence_executor(
        _list_pearls,
        folders.listed(),
        search=search,
        kind=kind,
        limit=limit,
        offset=offset,
        refresh=refresh,
        user_id=user.id if user is not None else None,
    )


@router.get(_PEARL)
async def read_pearl(
    session_name: str,
    creature: str,
    pearl_id: str,
    folders: SessionFolders = Depends(get_session_folders),
) -> dict[str, Any]:
    """The newest version as this computer has it saved, by the names of its row."""
    path = await asyncio.to_thread(folders.find, session_name)
    if path is None:
        raise HTTPException(404, f"Session not found: {session_name}")
    return await run_in_persistence_executor(pearl_of_file, path, creature, pearl_id)


@router.delete(_PEARL)
async def delete_pearl(
    session_name: str,
    creature: str,
    pearl_id: str,
    service: TerrariumService = Depends(get_service),
    folders: SessionFolders = Depends(get_session_folders),
) -> dict[str, Any]:
    """Delete a pearl with every version, by the names its row in the list has.

    With ``node_waits``, the machines in ``node`` delete it from their copies of the
    session once they are back.
    """
    path, folder = await asyncio.to_thread(folders.locate, session_name)
    if path is None:
        raise HTTPException(404, f"Session not found: {session_name}")
    try:
        waiting = await delete_pearl_of(service, path, folder, creature, pearl_id)
    except KeyError as exc:
        # A pearl missing on another machine is reported this way.
        raise HTTPException(404, "This pearl is not in the session.") from exc
    return {"node": ", ".join(waiting), "node_waits": bool(waiting)}
