"""What opens the sounds and videos of a node: which there is, getting it, deleting it."""

import asyncio
from dataclasses import asdict
from typing import Any

from kohakuterrarium.core.given.played.converter.here import CONVERTER
from kohakuterrarium.core.token_ledger import context_figures
from kohakuterrarium.errors import KTError
from kohakuterrarium.terrarium.service.node.registry import node_op
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# A download goes on after its call; the state of the converter tells how it goes.
_going_on: set[asyncio.Task] = set()


@node_op("media.settings")
async def read(service: Any) -> dict[str, Any]:
    """The converter there is, and what there is to download."""
    return asdict(await asyncio.to_thread(CONVERTER.state))


@node_op("media.set_up")
async def set_up(service: Any) -> dict[str, Any]:
    """Begin to download the converter and return at once."""
    task = asyncio.create_task(_fetch(service))
    _going_on.add(task)
    task.add_done_callback(_going_on.discard)
    # one turn, so that the answer already says that it is being fetched
    await asyncio.sleep(0.05)
    return await read(service)


@node_op("media.remove")
async def remove(service: Any) -> dict[str, Any]:
    """Delete the converter that was downloaded."""
    await CONVERTER.remove()
    _tell_creatures(service)
    return await read(service)


def is_setting_up() -> bool:
    """Whether the converter is being fetched now."""
    return bool(_going_on)


async def _fetch(service: Any) -> None:
    try:
        await CONVERTER.set_up()
    except KTError as exc:
        logger.warning("The converter could not be fetched", error=str(exc))
        return
    _tell_creatures(service)


def _tell_creatures(service: Any) -> None:
    """Every open view of a creature of this node learns what it gets of files now."""
    for creature in service.engine.list_creatures():
        agent = creature.agent
        try:
            told = {
                "model": getattr(agent.llm, "model", ""),
                "llm_name": agent.llm_identifier(),
                **context_figures(agent),
            }
            # ``logged``: what changed is the machine, so the session does not keep it.
            agent.output_router.notify_activity(
                "session_info", "", metadata={**told, "logged": True}
            )
        except Exception as exc:
            logger.warning("A creature was not told", error=str(exc))


__all__ = ["is_setting_up", "read", "remove", "set_up"]
