"""The memory of a creature, read and changed by the user."""

from typing import Any

from kohakuterrarium.core.memory.model import SESSION
from kohakuterrarium.terrarium.creature.memory import (
    agent_change_memory,
    read_memory,
)
from kohakuterrarium.terrarium.service.node.registry import node_op
from kohakuterrarium.terrarium.service.service import LocalTerrariumService


@node_op("memory.read")
async def read(service: LocalTerrariumService, *, creature_id: str) -> dict[str, Any]:
    """The notes in a creature's memory, the newest first."""
    return await read_memory(service.engine.get_creature(creature_id).agent)


@node_op("memory.write")
async def write(
    service: LocalTerrariumService,
    *,
    creature_id: str,
    name: str,
    text: str | None,
    base: str | None = None,
    where: str = SESSION,
) -> dict[str, Any]:
    """Save, keep or delete a note for the user; ``conflict`` holds a newer one instead."""
    agent = service.engine.get_creature(creature_id).agent
    return await agent_change_memory(agent, name, text, base, where)
