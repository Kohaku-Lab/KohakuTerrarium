"""Join a client's websocket with a stream that runs on a node.

A client that takes groups gets the frames that are ready together in one message,
``{"type": "frames", "frames": [...]}``, in their order; a single one comes as itself.
"""

import asyncio
from collections.abc import Awaitable, Callable
from typing import Any

from fastapi import WebSocket

from kohakuterrarium.studio.node import operations
from kohakuterrarium.terrarium.service.node.link import NodeLostError
from kohakuterrarium.terrarium.service.node.stream import NodeStream
from kohakuterrarium.utils.network.json_text import json_text
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

operations.load()

# Close code of a connection whose node went away; clients connect again.
NODE_LOST_CLOSE_CODE = 1012
# Why a connection ends whose session lost the machine of a part.
NODE_LOST = "node lost"


# So many frames at most are one message.
FRAMES_PER_GROUP = 256


# Turns a frame of the node into the one the client gets, as JSON or bytes, or drops it.
ShowFrame = Callable[[dict[str, Any]], Awaitable[dict[str, Any] | bytes | None]]


async def refuse_client(websocket: WebSocket, **reason: Any) -> None:
    """Send an ``error`` frame with ``reason`` and close; the client may have left."""
    try:
        await websocket.send_json({"type": "error", **reason})
        await websocket.close()
    except Exception as exc:
        logger.debug("the client left before the refusal", error=str(exc))


# Passes a frame of the client on to the node.
TakeFrame = Callable[[dict[str, Any]], Awaitable[None]]


async def bridge_stream(
    websocket: WebSocket,
    stream: NodeStream,
    *,
    show: ShowFrame | None = None,
    take: TakeFrame | None = None,
    groups: bool = False,
) -> None:
    """Pass frames both ways until the client leaves or the stream ends.

    A stream that ends closes the websocket; with the node lost, the close code
    says so. ``groups``: the client takes several frames in one message.
    """
    outgoing = asyncio.create_task(_send_frames(websocket, stream, show, groups))
    incoming = asyncio.create_task(_receive_frames(websocket, take or stream.send))
    try:
        await asyncio.wait({outgoing, incoming}, return_when=asyncio.FIRST_COMPLETED)
    finally:
        outgoing.cancel()
        incoming.cancel()
        try:
            await asyncio.wait({outgoing, incoming})
        finally:
            await stream.aclose()
    if not incoming.cancelled() and (left := incoming.exception()) is not None:
        if isinstance(left, NodeLostError):
            await websocket.close(NODE_LOST_CLOSE_CODE, NODE_LOST)
            return
        raise left
    failure = None if outgoing.cancelled() else outgoing.exception()
    if isinstance(failure, NodeLostError):
        await websocket.close(NODE_LOST_CLOSE_CODE, NODE_LOST)
    elif failure is not None:
        raise failure
    else:
        await websocket.close()


async def next_frame(websocket: WebSocket) -> dict[str, Any]:
    """The next frame of the client; a ``ping`` is answered with a ``pong`` here.

    A client whose network was gone asks this way whether its connection still works.
    """
    while True:
        frame = await websocket.receive_json()
        if not isinstance(frame, dict) or frame.get("type") != "ping":
            return frame
        await websocket.send_json({"type": "pong"})


async def _receive_frames(websocket: WebSocket, take: TakeFrame) -> None:
    while True:
        await take(await next_frame(websocket))


async def _send_frames(
    websocket: WebSocket, stream: NodeStream, show: ShowFrame | None, groups: bool
) -> None:
    async for frame in stream:
        frames = [frame, *(stream.waiting(FRAMES_PER_GROUP - 1) if groups else ())]
        if show is not None:
            shown = [await show(one) for one in frames]
            frames = [one for one in shown if one is not None]
        await send_together(websocket, frames)


async def send_together(
    websocket: WebSocket, frames: list[dict[str, Any] | bytes]
) -> None:
    """Send ``frames`` as one message. One that is not JSON must not end the connection."""
    if len(frames) > 1:
        try:
            await websocket.send_text(json_text({"type": "frames", "frames": frames}))
            return
        except (TypeError, ValueError):
            pass
    for frame in frames:
        try:
            if isinstance(frame, bytes):
                await websocket.send_bytes(frame)
            else:
                await websocket.send_text(json_text(frame))
        except (TypeError, ValueError) as exc:
            logger.warning(
                "frame not sent to the client",
                frame_type=frame.get("type"),
                error=str(exc),
                exc_info=True,
            )


__all__ = [
    "FRAMES_PER_GROUP",
    "NODE_LOST",
    "NODE_LOST_CLOSE_CODE",
    "bridge_stream",
    "next_frame",
    "refuse_client",
    "send_together",
]
