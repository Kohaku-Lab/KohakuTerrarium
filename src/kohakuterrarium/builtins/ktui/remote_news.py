"""The server's change feed (``/ws/changes``): it says at once that the attached session has
other creatures, channels, models or turns, and that the user was given something. Without
it ktui looks on every beat of its own.
"""

import asyncio
import json
from typing import TYPE_CHECKING, Any

from websockets.asyncio.client import connect as ws_connect
from websockets.exceptions import ConnectionClosed, InvalidHandshake

from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.builtins.ktui.remote import RemoteSession

logger = get_logger(__name__)

AGAIN_SECONDS = 5.0


async def _hear(session: "RemoteSession", ws: Any) -> None:
    watched = ""
    while True:
        if watched != session.session_id:
            watched = session.session_id
            await ws.send(json.dumps({"watch": [f"session:{watched}", "given"]}))
        told = json.loads(await ws.recv())
        kinds = told.get("kinds") or ()
        if f"session:{watched}" in kinds:
            session.hears = True
            await session.spawn(session.look())
        if "given" in kinds:
            session.spawn(session.on_given())


async def follow_news(session: "RemoteSession") -> None:
    """Looks at the session whenever the server says so, until it is cancelled.

    ``session.hears`` tells meanwhile whether the server would say so.
    """
    while True:
        try:
            async with ws_connect(
                session.socket_url("/ws/changes"), **session.socket_options()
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
        finally:
            session.hears = False
        await asyncio.sleep(AGAIN_SECONDS)
