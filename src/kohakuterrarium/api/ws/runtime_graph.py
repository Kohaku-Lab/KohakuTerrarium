"""Runtime graph websocket for graph-editor data refresh.

Streams an initial graph snapshot, engine topology/lifecycle events, and
shared-channel messages across every live graph. Clients can refetch the
HTTP snapshot after broad topology events and patch small channel-message
updates directly.
"""

import asyncio
import json
import time
from contextlib import suppress
from typing import Any

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect

from kohakuterrarium.api.auth.ws_auth import accept_with_auth_echo
from kohakuterrarium.api.deps import get_service
from kohakuterrarium.errors import error_text
from kohakuterrarium.terrarium.service.service import TerrariumService
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)
router = APIRouter()


@router.websocket("/ws/runtime/graph")
async def runtime_graph_stream(
    websocket: WebSocket, service: TerrariumService = Depends(get_service)
):
    """Stream runtime graph events for graph-editor data wiring."""
    await accept_with_auth_echo(websocket)
    queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=1000)

    async def enqueue(payload: dict[str, Any]) -> None:
        """Queue an event without allowing slow clients to block producers."""
        try:
            queue.put_nowait(payload)
        except asyncio.QueueFull:
            logger.debug("Runtime graph WS queue full - dropping event")

    async def engine_events() -> None:
        """Normalize service events and feed the client queue."""
        async for event in service.subscribe():
            kind = event.kind.value if hasattr(event.kind, "value") else str(event.kind)
            if kind == "channel_message":
                await enqueue(_channel_message(event))
            else:
                await enqueue(
                    {
                        "type": kind,
                        "version": _version(),
                        "graph_id": event.graph_id,
                        "creature_id": event.creature_id,
                        "channel": event.channel,
                        "payload": event.payload or {},
                        "ts": event.ts,
                    }
                )

    async def send_events() -> None:
        """Pass on what is queued."""
        while True:
            await websocket.send_json(await queue.get())

    # The snapshot must precede event subscription because clients order patches
    # by version and would discard events timestamped before the snapshot.
    tasks: list[asyncio.Task] = []
    try:
        snapshot = await service.runtime_graph_snapshot()
        await websocket.send_json(
            {"type": "subscribed", "version": snapshot["version"]}
        )
        await websocket.send_json({"type": "snapshot", "snapshot": snapshot})
        tasks = [
            asyncio.create_task(part)
            for part in (engine_events(), send_events(), _until_gone(websocket))
        ]
        _news, *ends = tasks
        done, _ = await asyncio.wait(ends, return_when=asyncio.FIRST_COMPLETED)
        for task in done:
            task.result()
    except WebSocketDisconnect:
        pass
    except Exception as exc:
        logger.warning("Runtime graph WS error", error=str(exc), exc_info=True)
        with suppress(Exception):
            await websocket.send_json({"type": "error", "message": error_text(exc)})
        with suppress(Exception):
            await websocket.close()
    finally:
        for task in tasks:
            task.cancel()
        # ``gather`` would answer a cancellation from outside with one of its own.
        if tasks:
            await asyncio.wait(tasks)
        for task in tasks:
            if not task.cancelled() and (failure := task.exception()) is not None:
                logger.debug("Runtime graph WS ended", error=str(failure))


async def _until_gone(websocket: WebSocket) -> None:
    """Wait until the client leaves; nothing it sends means anything here."""
    while (await websocket.receive())["type"] != "websocket.disconnect":
        pass


def _channel_message(event: Any) -> dict[str, Any]:
    """The flat message shape of the graph editor."""
    payload = event.payload or {}
    content = payload.get("content", "")
    return {
        "type": "channel_message",
        "version": _version(),
        "graph_id": event.graph_id,
        "channel": event.channel,
        "sender": str(payload.get("sender", "")),
        "content": _jsonable(content),
        "content_preview": _preview(content),
        "message_id": str(payload.get("message_id", "")),
        "sender_id": payload.get("sender_id"),
        "reply_to": payload.get("reply_to"),
        "quote": payload.get("quote"),
        "timestamp": _timestamp_to_string(payload.get("timestamp")),
    }


def _version() -> int:
    """Return a millisecond wall-clock version for client patch ordering."""
    return int(time.time() * 1000)


def _jsonable(value: Any) -> Any:
    """Preserve JSON values and stringify unsupported objects."""
    try:
        json.dumps(value)
        return value
    except TypeError:
        return str(value)


def _preview(value: Any, limit: int = 160) -> str:
    """Render a compact single-line preview of channel content."""
    if isinstance(value, str):
        text = value
    else:
        try:
            text = json.dumps(value, ensure_ascii=False)
        except TypeError:
            text = str(value)
    text = text.replace("\n", " ").strip()
    if len(text) <= limit:
        return text
    return text[: limit - 1] + "…"


def _timestamp_to_string(value: Any) -> str:
    """Serialize optional timestamp-like values for WebSocket frames."""
    if value is None:
        return ""
    isoformat = getattr(value, "isoformat", None)
    if callable(isoformat):
        return isoformat()
    return str(value)
