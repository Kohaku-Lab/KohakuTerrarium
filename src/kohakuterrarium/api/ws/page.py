"""WebSocket of an open page: its managers see where the user is and point at things.

It carries no settings and no text of the user. Wire format:
:mod:`kohakuterrarium.studio.manage.point.pages`.
"""

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect

from kohakuterrarium.api.auth.gates.subprotocol import accept_with_auth_echo
from kohakuterrarium.api.deps import get_service
from kohakuterrarium.errors import error_text
from kohakuterrarium.studio.attach.bridge import bridge_stream, refuse_client
from kohakuterrarium.studio.node.sessions.here import stream_here
from kohakuterrarium.terrarium.service.service import TerrariumService
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

router = APIRouter()


@router.websocket("/ws/page")
async def page_ws(
    websocket: WebSocket, service: TerrariumService = Depends(get_service)
):
    """Let the managers of the account know this page while it is open."""
    await accept_with_auth_echo(websocket)
    try:
        await bridge_stream(websocket, await stream_here(service, "manage.page"))
    except WebSocketDisconnect:
        pass
    except Exception as e:
        logger.error("page WS error", error=str(e), exc_info=True)
        await refuse_client(websocket, data=error_text(e))


__all__ = ["router"]
