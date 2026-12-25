"""Ends the node process of an account that has had nothing to do for a while.

It starts again, and brings its sessions back, as soon as the account asks for
anything or something needs its creatures.
"""

import asyncio
import time

from kohakuterrarium.api.auth.nodes.scopes import Scopes
from kohakuterrarium.machines.node.apart.keeper import READY
from kohakuterrarium.machines.node.apart.node import ApartNode
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

LOOK_SECONDS = 60.0


async def end_idle_nodes(scopes: Scopes, seconds: float) -> None:
    """End every node process that is idle for ``seconds``, until cancelled."""
    while True:
        await asyncio.sleep(min(LOOK_SECONDS, seconds))
        for node in _unused(scopes, seconds):
            try:
                await _end(scopes, node, seconds)
            except Exception:
                logger.exception("an idle node was not ended")


def _unused(scopes: Scopes, seconds: float) -> list[ApartNode]:
    """The processes that run that long already and that nobody has asked."""
    return [
        node
        for node in scopes.unused(seconds)
        if isinstance(node, ApartNode)
        and node.keeper.status.state == READY
        and time.time() - node.keeper.status.since >= seconds
    ]


async def _end(scopes: Scopes, node: ApartNode, seconds: float) -> None:
    folder = str(node.session_dir)
    if reasons := await node.stays_for():
        logger.debug("an idle node goes on", session_dir=folder, why=reasons)
        return
    # Somebody may have come while it was asked.
    if node in _unused(scopes, seconds) and await node.keeper.sleep():
        logger.info("an idle node has ended until it is needed", session_dir=folder)


__all__ = ["end_idle_nodes"]
