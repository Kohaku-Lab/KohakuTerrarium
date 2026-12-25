"""The server's change feed (``/ws/changes``): it says at once that the attached session has
other creatures, channels or models. Without it ktui sees that at its next look.
"""

import asyncio
import json
from typing import TYPE_CHECKING

from websockets.asyncio.client import connect as ws_connect
from websockets.exceptions import ConnectionClosed, InvalidHandshake

from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.builtins.ktui.remote import RemoteSession

logger = get_logger(__name__)

AGAIN_SECONDS = 5.0


async def follow_news(session: "RemoteSession") -> None:
    """Reads the members again whenever the server says so, until it is cancelled."""
    while True:
        try:
            async with ws_connect(
                session.socket_url("/ws/changes"), **await session.socket_options()
            ) as ws:
                watched = ""
                while True:
                    if watched != session.session_id:
                        watched = session.session_id
                        await ws.send(json.dumps({"watch": [f"session:{watched}"]}))
                    if json.loads(await ws.recv()).get("type") == "changed":
                        await session.spawn(session.follow_members())
        except (
            OSError,
            asyncio.TimeoutError,
            ConnectionClosed,
            InvalidHandshake,
            ValueError,
        ) as exc:
            logger.debug("no news from the server", error=str(exc))
        await asyncio.sleep(AGAIN_SECONDS)
