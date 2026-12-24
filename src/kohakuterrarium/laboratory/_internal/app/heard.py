"""Requests that end early when the asked node is not heard from any more."""

import asyncio
from collections.abc import Awaitable
from typing import Any

from kohakuterrarium.laboratory._internal.client import RequestTimeoutError


class NodeSilentError(RequestTimeoutError):
    """Nothing at all came from the node lately, though it is still connected."""


async def while_heard(sender: Any, node_id: str, request: Awaitable[Any]) -> Any:
    """Await a request that changes nothing, unless its node falls silent.

    A node that is only slow gets the full time. A ``sender`` that cannot tell how
    long a node may still be silent just awaits the request.
    """
    patience = getattr(sender, "patience_with", None)
    if patience is None:
        return await request
    asking = asyncio.ensure_future(request)
    try:
        while not asking.done():
            left = patience(node_id)
            if left <= 0:
                raise NodeSilentError(
                    f"machine {node_id!r} does not answer", node=node_id
                )
            await asyncio.wait({asking}, timeout=left)
        return asking.result()
    finally:
        asking.cancel()


__all__ = ["NodeSilentError", "while_heard"]
