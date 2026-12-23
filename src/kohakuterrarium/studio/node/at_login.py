"""Whether the worker of a node starts when its user logs in."""

import asyncio
from typing import Any

from kohakuterrarium.serving.at_login import here
from kohakuterrarium.terrarium.service.node.registry import node_op


@node_op("login.state")
async def state(service: Any) -> dict[str, Any]:
    """``supported``, ``on`` and the file that is ``gone``."""
    return await asyncio.to_thread(here.state)


@node_op("login.switch")
async def switch(service: Any, *, on: bool) -> dict[str, Any]:
    return await asyncio.to_thread(here.switch, on)


@node_op("login.renew_token")
async def renew_token(service: Any, *, token: str) -> None:
    """Keep a new token for the starts to come."""
    await asyncio.to_thread(here.renew_token, token)


__all__ = ["renew_token", "state", "switch"]
