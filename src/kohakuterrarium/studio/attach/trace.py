"""Stream newly appended events of a live session over a websocket."""

from typing import Any

from fastapi import WebSocket, WebSocketDisconnect

from kohakuterrarium.errors import SessionNotFoundError
from kohakuterrarium.studio.attach.bridge import bridge_stream, refuse_client
from kohakuterrarium.studio.node.sessions.here import stream_here
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

NOT_LIVE_CLOSE_CODE = 1011


async def run_trace_attach(
    websocket: WebSocket, service: Any, session_name: str, agent: str | None
) -> None:
    """Send the events of a session of this computer until the client leaves.

    The first frame is ``subscribed``. A session that does not run here gives an
    ``error`` frame with the reason ``not_live`` and close code 1011.
    """
    await websocket.accept()
    about = {"session_name": session_name, "agent": agent}
    try:
        stream = await stream_here(service, "sessions.events", **about)
    except (SessionNotFoundError, LookupError):
        await websocket.send_json(
            {
                "type": "error",
                "reason": "not_live",
                "session_name": session_name,
                "message": (
                    "Session is not currently live in-process. Resume it "
                    "before subscribing to live events."
                ),
            }
        )
        await websocket.close(code=NOT_LIVE_CLOSE_CODE)
        return
    try:
        # A quiet stream looks like a stalled connection without this.
        await websocket.send_json({"type": "subscribed", **about})
        await bridge_stream(websocket, stream)
    except WebSocketDisconnect:
        pass
    except Exception as exc:
        logger.warning("Session WS error", error=str(exc), exc_info=True)
        await refuse_client(websocket, message=str(exc))
    finally:
        await stream.aclose()


__all__ = ["run_trace_attach"]
