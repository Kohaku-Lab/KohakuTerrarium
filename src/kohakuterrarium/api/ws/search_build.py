"""WebSocket — build a saved session's search index and stream the progress.

Mounted under the root prefix (no ``/api`` prefix) so the URL
matches the contract returned by ``POST /api/sessions/{name}/search/build``:
``/ws/sessions/{name}/search/build``.

The build is a job: it goes on when the socket closes, and ``/api/jobs/{job_id}``
reads or cancels it. Every frame carries the ``job_id``.

- ``{"phase": "scan"|"embed"|"write", "percent": int,
     "blocks_indexed": int, "blocks_total": int, "agent": str}``
- terminal: ``{"status": "ok"|"failed"|"cancelled",
              "error": str | None, "stats": dict | None}``
"""

from contextlib import suppress
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect

from kohakuterrarium.api.auth.gates.subprotocol import accept_with_auth_echo
from kohakuterrarium.api.caller.session_folders import (
    SessionFolders,
    get_session_folders,
)
from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routes.persistence.saved_parts import member_files_or_404
from kohakuterrarium.terrarium.service.node.calls import follow_job
from kohakuterrarium.terrarium.service.service import TerrariumService

router = APIRouter()

_VALID_EMBEDDERS = {"auto", "model2vec", "sentence-transformer", "api"}
_STATUS = {"done": "ok", "failed": "failed", "cancelled": "cancelled"}


def _parse_query(ws: WebSocket) -> dict[str, Any]:
    """The build options of the query string; what is not valid counts as absent."""
    q = ws.query_params
    embedder = q.get("embedder", "auto")
    dimensions = q.get("dimensions") or ""
    return {
        "provider": embedder if embedder in _VALID_EMBEDDERS else "auto",
        "model": q.get("model") or None,
        "dimensions": int(dimensions) if dimensions.isdecimal() else None,
        "force": q.get("force", "false").lower() in ("1", "true", "yes"),
    }


def _terminal(state: dict[str, Any]) -> dict[str, Any]:
    """The last frame of a build that has ended."""
    result = state.get("result")
    error = state["error"]
    frame = {
        "job_id": state["job_id"],
        "status": _STATUS[state["state"]],
        "error": error["message"] if error else None,
        "stats": (result.get("stats") or {}) if result else None,
    }
    if result:
        frame["indexed_per_agent"] = result.get("indexed_per_agent") or {}
    return frame


async def _stream_build(
    ws: WebSocket, service: TerrariumService, path: str, options: dict[str, Any]
) -> dict[str, Any]:
    """Start the build and send its progress; returns how it ended."""
    started = await service.start_job(
        "sessions.build_search_index", {"path": path, **options}, node=service.node_id
    )
    sent: dict[str, Any] = {}
    async for state in follow_job(service, started):
        if state["progress"] and state["progress"] != sent:
            sent = state["progress"]
            await ws.send_json({**sent, "job_id": state["job_id"]})
    return _terminal(state)


@router.websocket("/ws/sessions/{session_name}/search/build")
@router.websocket("/ws/sessions/{session_name}/memory/build")
async def ws_search_build(
    ws: WebSocket,
    session_name: str,
    service: TerrariumService = Depends(get_service),
    folders: SessionFolders = Depends(get_session_folders),
) -> None:
    """Build the index of a session; a session takes one build at a time.

    A team on several machines has a file for each: they are built one after the other.
    """
    await accept_with_auth_echo(ws)
    try:
        files = await member_files_or_404(session_name, service, folders)
    except HTTPException:
        files = []
    # A reader that left makes the next send fail.
    with suppress(WebSocketDisconnect, RuntimeError, OSError):
        if not files:
            await ws.send_json(
                {
                    "status": "failed",
                    "error": f"Session not found: {session_name}",
                    "stats": None,
                }
            )
        else:
            for _name, path in files:
                end = await _stream_build(ws, service, str(path), _parse_query(ws))
                if end["status"] != "ok":
                    break
            await ws.send_json(end)
        await ws.close()


__all__ = ["router"]
