"""WebSocket of the terminal in which a program on the phone asks for its login.

The frames are those of ``pty.py``, and one more when the program ended:

    Server → Client: { "type": "ended", "code": 0 }, 0 after a sign-in that went well
"""

from fastapi import APIRouter, Depends, WebSocket

from kohakuterrarium.api.auth import verify_admin_token
from kohakuterrarium.api.auth.gates.subprotocol import accept_with_auth_echo
from kohakuterrarium.errors import NotFoundError
from kohakuterrarium.studio.attach.bridge import refuse_client
from kohakuterrarium.utils.deferred import deferred_module

kept = deferred_module("kohakuterrarium.studio.setup.kept")

router = APIRouter()


@router.websocket(
    "/ws/programs/{program}/sign-in", dependencies=[Depends(verify_admin_token)]
)
async def program_sign_in_ws(websocket: WebSocket, program: str) -> None:
    """The login of a program that KT keeps on this phone, in its own terminal.

    The program goes on when the client leaves; the next client sees it as it is.
    """
    await accept_with_auth_echo(websocket)
    try:
        await kept.show_sign_in(program, websocket)
    except NotFoundError as error:
        await refuse_client(websocket, data=str(error))
        return
    try:
        await websocket.close()
    except RuntimeError:
        # The client left first.
        return


__all__ = ["router"]
