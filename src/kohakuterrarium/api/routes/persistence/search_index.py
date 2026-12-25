"""Status and build of a saved session's search index.

The CLI equivalent is ``kt embedding <session>``.

The ``/memory/`` paths are the former names of the ``/search/`` paths.
"""

from contextlib import suppress
from pathlib import Path
from typing import Any, Literal
from urllib.parse import quote

from fastapi import Depends, HTTPException
from pydantic import BaseModel

from kohakuterrarium.api.caller.session_folders import (
    SessionFolders,
    get_session_folders,
)
from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routes.persistence._executor import (
    run_in_persistence_executor,
)
from kohakuterrarium.api.routes.persistence.saved_parts import member_files_or_404
from kohakuterrarium.api.routing import Router
from kohakuterrarium.studio.persistence.live import SessionNotLiveError, read_live
from kohakuterrarium.terrarium.service.service import TerrariumService
from kohakuterrarium.utils.deferred import deferred

_index_status = deferred("kohakuterrarium.studio.sessions.search.build:index_status")

router = Router()


class BuildIndexRequest(BaseModel):
    embedder: Literal["model2vec", "sentence-transformer", "api", "auto"] = "auto"
    model: str | None = None
    dimensions: int | None = None
    force: bool = False


class IndexStatus(BaseModel):
    indexed: bool
    embedder: str | None
    model: str | None
    dimensions: int | None
    fts_blocks: int
    vec_blocks: int
    agents: list[str]


@router.get("/{session_name}/search/status", response_model=IndexStatus)
@router.get(
    "/{session_name}/memory/status",
    response_model=IndexStatus,
    include_in_schema=False,
)
async def get_index_status(
    session_name: str,
    service: TerrariumService = Depends(get_service),
    folders: SessionFolders = Depends(get_session_folders),
) -> IndexStatus:
    """Return the current vector-index state of a session, of its whole team."""
    members = await member_files_or_404(session_name, service, folders)
    states = [
        await _status_of(
            service, name if len(members) > 1 else session_name, member_path
        )
        for name, member_path in members
    ]
    return IndexStatus(
        **{
            **states[0],
            "indexed": all(one["indexed"] for one in states),
            "fts_blocks": sum(one["fts_blocks"] for one in states),
            "vec_blocks": sum(one["vec_blocks"] for one in states),
            "agents": list(dict.fromkeys(a for one in states for a in one["agents"])),
        }
    )


async def _status_of(
    service: TerrariumService, name: str, path: Path
) -> dict[str, Any]:
    with suppress(SessionNotLiveError):
        return await read_live(service, "sessions.search_status", name)
    return await run_in_persistence_executor(_index_status, path)


@router.post("/{session_name}/search/build")
@router.post("/{session_name}/memory/build", include_in_schema=False)
async def post_index_build(
    session_name: str,
    body: BuildIndexRequest,
    folders: SessionFolders = Depends(get_session_folders),
) -> dict[str, Any]:
    """Validate a build request and return its progress WebSocket path.

    The WebSocket performs the build and receives request options through its
    query string, avoiding a separate ticket or claim handshake.
    """
    path = await run_in_persistence_executor(folders.find, session_name)
    if path is None:
        raise HTTPException(404, f"Session not found: {session_name}")
    return {
        "websocket": f"/ws/sessions/{quote(session_name, safe='')}/search/build",
        "request": body.model_dump(),
    }


__all__ = ["router"]
