"""WebSocket endpoint for tailing the API server's log file.

Thin shell over :mod:`kohakuterrarium.studio.attach.log`. The URL
``/ws/logs`` is preserved to keep the existing frontend
``useLogStream`` composable working without changes.

The logger names the file; tailing lives in the Studio attach layer.
"""

import os

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect

from kohakuterrarium.api.auth.host_paths import require_unlimited
from kohakuterrarium.api.auth.ws_auth import accept_with_auth_echo
from kohakuterrarium.errors import error_text
from kohakuterrarium.studio.attach.log import _tail_file
from kohakuterrarium.utils.logging import current_log_path, get_logger

logger = get_logger(__name__)

router = APIRouter()


@router.websocket("/ws/logs", dependencies=[Depends(require_unlimited)])
async def tail_logs(websocket: WebSocket):
    """Live tail of the current API server process log file."""
    await accept_with_auth_echo(websocket)
    path = current_log_path()
    if path is None:
        await websocket.send_json(
            {"type": "error", "text": "no log file found for current process"}
        )
        await websocket.close()
        return

    await websocket.send_json({"type": "meta", "path": str(path), "pid": os.getpid()})

    try:
        await _tail_file(path, websocket)
    except WebSocketDisconnect:
        pass
    except Exception as e:
        logger.warning("log WS error", error=str(e), exc_info=True)
        try:
            await websocket.send_json({"type": "error", "text": error_text(e)})
        except Exception:
            pass
        try:
            await websocket.close()
        except Exception as e:
            logger.warning("Failed to close log WS", error=str(e), exc_info=True)
