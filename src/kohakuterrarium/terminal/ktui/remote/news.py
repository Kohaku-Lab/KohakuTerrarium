"""The server's change feed (``/ws/changes``): it says at once that the attached session has
other creatures, channels, models or turns, that something waits for the user anywhere,
that the user was given something, and what the process of the server's own creatures does.
Without it ktui looks on every beat of its own.
"""

import asyncio
import json
from typing import TYPE_CHECKING, Any

from websockets.asyncio.client import connect as ws_connect
from websockets.exceptions import ConnectionClosed, InvalidHandshake

from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.remote.session import RemoteSession

logger = get_logger(__name__)

AGAIN_SECONDS = 5.0
# The lists of what waits for the user (``asked/managers.py``).
ASKED = ("open_sessions", "symbionts", "gems")


async def _hear(session: "RemoteSession", ws: Any) -> None:
    watched = ""
    # only what changes from now on is told
    session.spawn(session.node.read())
    while True:
        if watched != session.session_id:
            watched = session.session_id
            wanted = [f"session:{watched}", *ASKED, "given", "node"]
            await ws.send(json.dumps({"watch": wanted}))
        kinds = json.loads(await ws.recv()).get("kinds") or ()
        if f"session:{watched}" in kinds:
            session.hears = True
            await session.spawn(session.look())
        session.tell_asked(kind for kind in ASKED if kind in kinds)
        if "given" in kinds:
            session.spawn(session.on_given())
        if "node" in kinds:
            session.spawn(session.node.read())


async def follow_news(session: "RemoteSession") -> None:
    """Looks at the session whenever the server says so, until it is cancelled.

    ``session.hears`` tells meanwhile whether the server would say so.
    """
    while True:
        try:
            async with ws_connect(
                session.socket_url("/ws/changes"), **await session.socket_options()
            ) as ws:
                try:
                    await _hear(session, ws)
                except asyncio.CancelledError:
                    # Nobody may be there to say goodbye to.
                    ws.transport.abort()
                    raise
        except (
            OSError,
            asyncio.TimeoutError,
            ConnectionClosed,
            InvalidHandshake,
            ValueError,
        ) as exc:
            logger.debug("no news from the server", error=str(exc))
            session.node.forget()
        finally:
            session.hears = False
            session.tell_asked(ASKED)
        await asyncio.sleep(AGAIN_SECONDS)
