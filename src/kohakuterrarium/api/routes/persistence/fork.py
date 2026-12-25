"""Persistence fork — fork a saved session at an event id.

The ``/{session_name}/fork`` path preserves the public URL when this router is
mounted under ``/api/sessions``.
"""

import asyncio
from pathlib import Path

from fastapi import Depends, HTTPException

from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routing import Router
from kohakuterrarium.api.schemas import ForkRequest, ForkResponse
from kohakuterrarium.api.session_folders import SessionFolders, get_session_folders
from kohakuterrarium.session.machines.holder import NODE_KEY, is_of_worker
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.studio.persistence.copies import copied_turn_end
from kohakuterrarium.studio.persistence.fork import fork_session_handler
from kohakuterrarium.studio.persistence.live import (
    SessionNotLiveError,
    ask_live,
    written_elsewhere,
)
from kohakuterrarium.studio.persistence.viewer.paths import normalize_session_stem
from kohakuterrarium.terrarium.service.service import TerrariumService

router = Router()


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
    holds everything written so far; that of one on another machine goes on there.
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
    try:
        result = await ask_live(
            service, "sessions.fork", session_name, fork_name=payload.name, **at
        )
    except SessionNotLiveError:
        path = await asyncio.to_thread(folders.find, session_name)
        if path is None:
            raise HTTPException(404, f"Session not found: {session_name}") from None
        there = await asyncio.to_thread(written_elsewhere, service, path)
        if there and payload.at_event_id is None and payload.at_turn is not None:
            at["at_event_id"] = await copied_turn_end(
                service,
                there,
                path,
                turn=payload.at_turn,
                agent=payload.agent,
                branch=payload.branch,
            )
        result = await fork_session_handler(path, name=payload.name, **at)
    child = Path(result["path"])
    meta = await asyncio.to_thread(read_session_meta, child, keys=(NODE_KEY,))
    return ForkResponse(
        session_id=result["session_id"],
        fork_point=result["fork_point"],
        path=result["path"],
        name=normalize_session_stem(child),
        on_node=meta[NODE_KEY] if is_of_worker(meta) else "",
    )
