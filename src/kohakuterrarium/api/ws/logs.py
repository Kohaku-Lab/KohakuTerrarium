"""WebSocket of the log lines of the server and of the process of its creatures.

Thin shell over :mod:`kohakuterrarium.studio.attach.log`; who runs says which files.
"""

from pathlib import Path

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect

from kohakuterrarium.api.auth import User, get_optional_user
from kohakuterrarium.api.auth.gates.subprotocol import accept_with_auth_echo
from kohakuterrarium.api.auth.host_paths import (
    HostPaths,
    get_host_paths,
    require_unlimited,
)
from kohakuterrarium.api.deps import present_node
from kohakuterrarium.errors import error_text
from kohakuterrarium.studio.attach.log import follow_logs
from kohakuterrarium.utils.logging import current_log_path, get_logger

logger = get_logger(__name__)

router = APIRouter()

SERVER = "server"
CREATURES = "creatures"


@router.websocket("/ws/logs", dependencies=[Depends(require_unlimited)])
async def tail_logs(
    websocket: WebSocket,
    user: User | None = Depends(get_optional_user),
    paths: HostPaths = Depends(get_host_paths),
):
    """The last lines of the server and of the caller's node process, then new ones.

    Those of the server tell what every account does and go to operators only.
    """
    await accept_with_auth_echo(websocket)
    path = current_log_path()
    if path is None:
        await websocket.send_json(
            {"type": "error", "text": "no log file found for current process"}
        )
        await websocket.close()
        return

    def files() -> list[tuple[str, Path]]:
        node = present_node(websocket.app.state, user)
        creatures = [] if node is None else node.log_paths()
        server = [(SERVER, path)] if paths.everything else []
        return [*server, *((CREATURES, one) for one in creatures)]

    try:
        await follow_logs(files, websocket.send_json)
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
