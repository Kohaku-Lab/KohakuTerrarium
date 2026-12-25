"""WebSockets of the screen a creature works at, and of the browser to sign in with.

The desktop or browser runs on the node that hosts the creature. Wire format:

    Server → Client: { "type": "state", "running": true, "size": [1280, 800],
                       "doing": false, "holder": "creature" | "user",
                       "in_passing": false, "waiting": false, "returns_in": 90,
                       "step": { "kind": "click", "target": "Send" }, "past": [...] }
                       and of a browser "tabs", "tab", "dialog" and "field"
    Server → Client: a picture, as the bytes of a JPEG
    Server → Client: once the client wants to hear a desk, "KTs\0" and 16 bit stereo at
                       48 kHz, as bytes; nothing while it is silent
    Server → Client: { "type": "muted", "error": "..." }, when it cannot be heard
    Server → Client: { "type": "error", "data": "..." }
    Client → Server: { "type": "start" | "take" | "give_back" | "keep" }
    Client → Server: { "type": "view", "fit": [560, 350] | null }
    Client → Server: { "type": "shown" }, after each picture
    Client → Server: { "type": "sound", "on": true }, and { "type": "heard" } after each
                       piece of it
    Client → Server: { "type": "input", "step": { "do": "click", ... } }
"""

from typing import Any

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect

from kohakuterrarium.api.auth import verify_admin_token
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

# Before each piece of sound; no JPEG begins with it.
SOUND = b"KTs\0"


async def _shown(frame: dict[str, Any]) -> dict[str, Any] | bytes:
    if "pcm" in frame:
        return SOUND + frame["pcm"]
    return bytes(frame["jpeg"]) if "jpeg" in frame else frame


@router.websocket(
    "/ws/sessions/{sid}/creatures/{cid}/screen",
    dependencies=[Depends(require_unlimited)],
)
async def session_screen_ws(
    websocket: WebSocket,
    sid: str,
    cid: str,
    place: str = "",
    service: TerrariumService = Depends(get_service),
):
    """The live screen of a creature, its desktop or its browser, with take-over."""
    await accept_with_auth_echo(websocket)
    try:
        info = await find_session_creature(service, sid, cid)
        if info is None:
            await refuse_client(websocket, data=f"creature {cid!r} not found")
            return
        stream = await service.node_stream(
            "attach.screen",
            {"creature_id": info.creature_id, "place": place},
            creature=info.creature_id,
        )
        await websocket.send_json({"type": "places", **stream.setup})
        await bridge_stream(websocket, stream, show=_shown)
    except WebSocketDisconnect:
        pass
    except Exception as e:
        logger.error("screen WS error", error=str(e), exc_info=True)
        await refuse_client(websocket, data=error_text(e))


@router.websocket(
    "/ws/settings/browser/sign-in", dependencies=[Depends(verify_admin_token)]
)
async def sign_in_ws(
    websocket: WebSocket,
    node: str = "",
    service: TerrariumService = Depends(get_service),
):
    """The browser that keeps the logins of the creatures, live, to sign in with."""
    await accept_with_auth_echo(websocket)
    try:
        stream = await service.node_stream(
            "attach.sign_in", {}, node=node or service.node_id
        )
        await websocket.send_json({"type": "places", **stream.setup})
        await bridge_stream(websocket, stream, show=_shown)
    except WebSocketDisconnect:
        pass
    except Exception as e:
        logger.error("sign-in WS error", error=str(e), exc_info=True)
        await refuse_client(websocket, data=error_text(e))
