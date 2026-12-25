"""WebSocket endpoint for watching file changes in a creature's working directory.

Wire format (server → client):

    { "type": "ready",  "root": "/path/to/cwd" }
    { "type": "change", "changes": [{"path": "...", "action": "..."}] }
    { "type": "error",  "text": "..." }
"""

import asyncio
from typing import Any

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect

from kohakuterrarium.api.auth.gates.subprotocol import accept_with_auth_echo
from kohakuterrarium.api.auth.host_paths import HostPaths, get_host_paths
from kohakuterrarium.api.deps import get_service
from kohakuterrarium.errors import error_text
from kohakuterrarium.studio.attach.bridge import bridge_stream, refuse_client
from kohakuterrarium.studio.attach.session_creature import (
    ANY_SESSION,
    find_session_creature,
)
from kohakuterrarium.terrarium.service.service import TerrariumService
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

router = APIRouter()


class _AllowedChanges:
    """Leaves out the changes that the caller may not see.

    For a limited account the machine with the files has done it.
    """

    def __init__(self, paths: HostPaths) -> None:
        self._paths = paths

    async def __call__(self, frame: dict[str, Any]) -> dict[str, Any] | None:
        if (
            self._paths.everything
            or self._paths.limited
            or frame.get("type") != "change"
        ):
            return frame
        changes = await asyncio.to_thread(self._allowed, frame["changes"])
        return {**frame, "changes": changes} if changes else None

    def _allowed(self, changes: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return [c for c in changes if not self._paths.refuses(c["abs_path"])]


@router.websocket("/ws/files/{agent_id}")
async def watch_files(
    websocket: WebSocket,
    agent_id: str,
    service: TerrariumService = Depends(get_service),
    paths: HostPaths = Depends(get_host_paths),
):
    """Watch file changes in a creature's working directory."""
    await accept_with_auth_echo(websocket)
    try:
        info = await find_session_creature(service, ANY_SESSION, agent_id)
        if info is None:
            await refuse_client(websocket, text=f"Agent not found: {agent_id}")
            return
        stream = await service.node_stream(
            "files.watch",
            {"creature_id": info.creature_id},
            creature=info.creature_id,
        )
        # The rule of reading a file, for a folder on any machine.
        root = stream.setup["root"]
        if not paths.limited and await asyncio.to_thread(paths.refuses, root):
            await stream.aclose()
            await refuse_client(
                websocket, text="The working directory is not available"
            )
            return
        await bridge_stream(websocket, stream, show=_AllowedChanges(paths))
    except WebSocketDisconnect:
        pass
    except Exception as e:
        logger.warning("file watch ended", agent_id=agent_id, error=str(e))
        await refuse_client(websocket, text=error_text(e))
