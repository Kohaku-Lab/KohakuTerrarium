"""Tell the running nodes of this computer that a setting was saved."""

import asyncio
from collections.abc import Iterable
from typing import Any

from kohakuterrarium.studio.node.sessions.here import ask_here
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

TELL_SECONDS = 5.0


async def tell_nodes(services: Iterable[Any], operation: str) -> list[Any]:
    """Run ``operation`` on the node of each service; gives the answers that came.

    The setting is on disk: a node that is away reads it when it starts.
    """
    told = [
        asyncio.wait_for(ask_here(one, operation), TELL_SECONDS) for one in services
    ]
    came = []
    for answer in await asyncio.gather(*told, return_exceptions=True):
        if isinstance(answer, Exception):
            logger.warning(
                "a node did not hear of a setting", what=operation, error=str(answer)
            )
        else:
            came.append(answer)
    return came


__all__ = ["tell_nodes"]
