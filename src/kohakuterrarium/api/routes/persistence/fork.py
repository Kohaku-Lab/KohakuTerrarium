"""Persistence fork — fork a saved session at an event id.

The ``/{session_name}/fork`` path preserves the public URL when this router is
mounted under ``/api/sessions``.
"""

import asyncio
from pathlib import Path

from fastapi import Depends

from kohakuterrarium.api.caller.session_folders import (
    SessionFolders,
    get_session_folders,
)
from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routes.persistence.saved_parts import parts_or_404
from kohakuterrarium.api.routing import Router
from kohakuterrarium.api.schemas import ForkRequest, ForkResponse
from kohakuterrarium.session.machines.holder import NODE_KEY, is_of_worker
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.studio.persistence.teams.teams import Part, had_team
from kohakuterrarium.studio.persistence.viewer.paths import normalize_session_stem
from kohakuterrarium.terrarium.multi_node.record import teams_saved
from kohakuterrarium.terrarium.service.service import TerrariumService
from kohakuterrarium.utils.deferred import deferred_module

_fork = deferred_module("kohakuterrarium.studio.sessions.cluster.fork_team")

router = Router()


async def _part_asked(
    service: TerrariumService, name: str, parts: list[Part], folders: SessionFolders
) -> str:
    """The name of the part that ``name`` means, also by its id."""
    names = {part.name for part in parts}
    if name in names:
        return name
    path = await asyncio.to_thread(folders.find, name)
    own = normalize_session_stem(path) if path is not None else ""
    return own if own in names else parts[0].name


@router.post("/{session_name}/fork", status_code=201)
async def fork_session(
    session_name: str,
    payload: ForkRequest,
    service: TerrariumService = Depends(get_service),
    folders: SessionFolders = Depends(get_session_folders),
) -> ForkResponse:
    """Fork a session at ``at_event_id``, or after ``at_turn``, into a new store.

    Invalid fork points or mutations return 400, splitting an in-flight job
    returns 409, and an unknown source returns 404. The fork of a running session
    holds everything written so far; that of one on another machine goes on there, and
    that of a team on several machines is a team on the same ones. It has the team as
    it was at that place.
    """
    mutate = payload.mutate
    at = {
        "at_event_id": payload.at_event_id,
        "at_turn": payload.at_turn,
        "agent": payload.agent,
        "branch": payload.branch,
        "mutate_kind": mutate.kind if mutate is not None else None,
        "mutate_args": mutate.args if mutate is not None else None,
    }
    await teams_saved(service)
    parts = await parts_or_404(session_name, service, folders)
    there = [part for part in parts if part.path is not None]
    if len(parts) > 1 or await asyncio.to_thread(had_team, there[0].path):
        asked = await _part_asked(service, session_name, there, folders)
        result = await _fork.fork_team(
            service, there, asked, name=payload.name, find=folders.exact, **at
        )
    else:
        result = await _fork.fork_session(
            service, session_name, there[0].path, name=payload.name, **at
        )
    child = Path(result["path"])
    meta = await asyncio.to_thread(read_session_meta, child, keys=(NODE_KEY,))
    return ForkResponse(
        session_id=result["session_id"],
        fork_point=result["fork_point"],
        path=result["path"],
        name=normalize_session_stem(child),
        on_node=meta[NODE_KEY] if is_of_worker(meta) else "",
        missing=result.get("missing") or [],
        machines_missing=result.get("machines_missing") or [],
    )
