"""The short JSON bodies of the pairing steps, which anybody may send."""

import asyncio
import json
from typing import Any

from starlette.requests import ClientDisconnect, Request

_MAX_BYTES = 2048
_SECONDS = 10


async def read_small_json(request: Request) -> dict[str, Any]:
    """The JSON object of a short body; empty for anything else."""
    if request.headers.get("content-type", "").split(";")[0] != "application/json":
        return {}
    try:
        body = await asyncio.wait_for(_read_at_most(request), _SECONDS)
        data = json.loads(body)
    except (asyncio.TimeoutError, ClientDisconnect, ValueError, RecursionError):
        return {}
    return data if isinstance(data, dict) else {}


async def _read_at_most(request: Request) -> bytes:
    """The body, or nothing when it is longer than a pairing request can be."""
    body = b""
    async for chunk in request.stream():
        body += chunk
        if len(body) > _MAX_BYTES:
            return b""
    return body


__all__ = ["read_small_json"]
