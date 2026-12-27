"""WebSocket endpoint — single IO attach.

Mounts at ``/ws/sessions/{session_id}/creatures/{creature_id}/chat``.
Provides the unified replacement for the legacy agent, terrarium, and
creature chat endpoint shapes.
"""

import asyncio

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect

from kohakuterrarium.api.auth.gates.subprotocol import accept_with_auth_echo
from kohakuterrarium.api.deps import get_command_authority, get_service
from kohakuterrarium.errors import error_text
from kohakuterrarium.studio.attach.io import attach_io
from kohakuterrarium.studio.node.sessions.here import directory_of
from kohakuterrarium.studio.persistence.session_index.late_talk import late_talk
from kohakuterrarium.studio.sessions.cluster.fold import cluster_groups
from kohakuterrarium.terrarium.creature.authority import CommandAuthority
from kohakuterrarium.terrarium.multi_node.own.directory import OwnDirectory
from kohakuterrarium.terrarium.service.service import TerrariumService
from kohakuterrarium.utils.async_utils import end_tasks
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

router = APIRouter()

# How long a client waits to be attached before its connection opens without that.
OPEN_SECONDS = 3.0
_LOOK_SECONDS = 0.1


class _Door:
    """Opens the connection once the client is attached, so that it misses nothing.

    A client reads the history when its connection opens. When attaching takes longer,
    as with a machine that does not answer, the connection opens before, and the frame
    ``attached`` tells the client to read the history again.
    """

    def __init__(self, websocket: WebSocket) -> None:
        self._websocket = websocket
        self._is_open = False
        self._opening = asyncio.Lock()

    async def open(self) -> bool:
        """Open the connection; False when it was open already."""
        async with self._opening:
            if self._is_open:
                return False
            try:
                await accept_with_auth_echo(self._websocket)
            except OSError as exc:
                # The client left before it was attached.
                raise WebSocketDisconnect(1006) from exc
            self._is_open = True
            return True

    async def open_late(self, directory: OwnDirectory | None) -> None:
        """Open it after :data:`OPEN_SECONDS`, or once the process of the creatures is
        known to be held up."""
        late = asyncio.get_running_loop().time() + OPEN_SECONDS
        while asyncio.get_running_loop().time() < late:
            if directory is not None and directory.is_held_up:
                break
            await asyncio.sleep(_LOOK_SECONDS)
        try:
            await self.open()
        except Exception as exc:
            logger.debug("the client left before it was attached", error=str(exc))

    async def attached(self) -> None:
        if not await self.open():
            await self._websocket.send_json({"type": "attached"})


@router.websocket("/ws/sessions/{session_id}/creatures/{creature_id}/chat")
async def session_creature_chat(
    websocket: WebSocket,
    session_id: str,
    creature_id: str,
    groups: bool = False,
    service: TerrariumService = Depends(get_service),
    authority: CommandAuthority = Depends(get_command_authority),
):
    """Bidirectional engine-backed chat for one creature.

    ``groups``: the client takes the frames that are ready together in one message.
    """
    if (mirror := getattr(service, "mirror", None)) is not None:
        for part in cluster_groups(service).get(session_id, {session_id}):
            late_talk.soon(mirror.path_of(part))
    door = _Door(websocket)
    late = asyncio.create_task(door.open_late(directory_of(service)))
    try:
        await attach_io(
            websocket,
            service,
            session_id,
            creature_id,
            authority=authority,
            attached=door.attached,
            groups=groups,
        )
    except KeyError:
        try:
            await door.open()
            await websocket.send_json(
                {"type": "error", "content": f"creature {creature_id!r} not found"}
            )
        except Exception:
            pass
        await websocket.close()
    except WebSocketDisconnect:
        pass
    except Exception as e:
        logger.warning("IO WS error", error=str(e), exc_info=True)
        try:
            await door.open()
            await websocket.send_json({"type": "error", "content": error_text(e)})
        except Exception:
            pass
        await websocket.close()
    finally:
        await end_tasks(late)
