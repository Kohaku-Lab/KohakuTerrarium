"""WebSocket PTY terminal endpoint.

The shell runs on the node that hosts the creature, in the creature's working folder.

Wire format (server ↔ client):

    Client → Server: { "type": "input",  "data": "ls\\n" }
    Client → Server: { "type": "resize", "rows": 24, "cols": 80 }
    Server → Client: { "type": "output", "data": "..." }
    Server → Client: { "type": "error",  "data": "..." }
"""

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect

from kohakuterrarium.api.auth.gates.subprotocol import accept_with_auth_echo
from kohakuterrarium.api.auth.host_paths import require_unlimited
from kohakuterrarium.api.deps import get_service
from kohakuterrarium.errors import error_text
from kohakuterrarium.studio.attach.bridge import bridge_stream, refuse_client
from kohakuterrarium.studio.attach.session_creature import find_session_creature
from kohakuterrarium.terrarium.service.service import TerrariumService
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

router = APIRouter()


@router.websocket(
    "/ws/sessions/{sid}/creatures/{cid}/pty", dependencies=[Depends(require_unlimited)]
)
async def session_pty_ws(
    websocket: WebSocket,
    sid: str,
    cid: str,
    service: TerrariumService = Depends(get_service),
):
    """Interactive terminal in the working directory of a creature."""
    await accept_with_auth_echo(websocket)
    try:
        info = await find_session_creature(service, sid, cid)
        if info is None:
            await refuse_client(websocket, data=f"creature {cid!r} not found")
            return
        stream = await service.node_stream(
            "attach.terminal",
            {"creature_id": info.creature_id},
            creature=info.creature_id,
        )
        logger.info("Pty session", sid=sid, cid=cid, cwd=stream.setup.get("cwd"))
        await bridge_stream(websocket, stream)
    except WebSocketDisconnect:
        pass
    except Exception as e:
        logger.error("pty WS error", error=str(e), exc_info=True)
        await refuse_client(websocket, data=error_text(e))
