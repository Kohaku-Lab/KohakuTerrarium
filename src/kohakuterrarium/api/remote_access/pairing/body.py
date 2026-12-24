"""The short bodies of the steps that anybody may send."""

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
        data = json.loads(await read_at_most(request, _MAX_BYTES) or b"")
    except (ClientDisconnect, ValueError, RecursionError):
        return {}
    return data if isinstance(data, dict) else {}


async def read_at_most(request: Request, limit: int) -> bytes | None:
    """The body; None when it is longer than ``limit`` or takes too long to come."""
    try:
        return await asyncio.wait_for(_read(request, limit), _SECONDS)
    except asyncio.TimeoutError:
        return None


async def _read(request: Request, limit: int) -> bytes | None:
    body = b""
    async for chunk in request.stream():
        body += chunk
        if len(body) > limit:
            return None
    return body


__all__ = ["read_at_most", "read_small_json"]
