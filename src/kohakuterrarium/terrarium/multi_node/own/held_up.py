"""Answers in place of a node process that is held up."""

import asyncio
from collections.abc import Awaitable, Callable
from typing import TypeVar

from kohakuterrarium.laboratory._internal.app.heard import NodeSilentError
from kohakuterrarium.laboratory._internal.protocol import HOST_NODE_ID
from kohakuterrarium.terrarium.multi_node.own.directory import OwnDirectory
from kohakuterrarium.utils.timing.found_at import found_at

Answer = TypeVar("Answer")

_LOOK_SECONDS = 0.2
# So many looks one that is silent has to answer when nothing stands in for it: about
# ten seconds, in which a process that has just started loads what it is asked for.
_SILENT_LOOKS = 50


async def unless_held_up(
    directory: OwnDirectory,
    ask: Callable[[], Awaitable[Answer]],
    instead: Callable[[], Awaitable[Answer | None]],
) -> Answer:
    """What ``ask`` gives, or ``instead`` once the node process is held up.

    ``ask`` is for what changes nothing. When ``instead`` has nothing, a process that
    starts is waited for, and one that stays silent is a :class:`NodeSilentError`.
    """
    asking: asyncio.Future | None = None
    tried = False
    silent = 0
    try:
        while True:
            if directory.is_held_up and not tried:
                tried = True
                found_at()
                if (found := await instead()) is not None:
                    return found
            silent = silent + 1 if directory.is_silent() else 0
            if silent > _SILENT_LOOKS:
                raise NodeSilentError(
                    "the creatures of this computer do not answer", node=HOST_NODE_ID
                )
            if asking is None:
                asking = asyncio.ensure_future(ask())
            await asyncio.wait({asking}, timeout=_LOOK_SECONDS)
            if asking.done():
                return asking.result()
    finally:
        if asking is not None:
            asking.cancel()


__all__ = ["unless_held_up"]
