"""The memory of a creature, read and changed by the user."""

from typing import Any

from kohakuterrarium.core.memory.model import SESSION
from kohakuterrarium.terrarium.creature.memory import (
    agent_change_memory,
    agent_earlier,
    agent_take_memory_over,
    read_memory,
)
from kohakuterrarium.terrarium.service.node.registry import node_op
from kohakuterrarium.terrarium.service.service import LocalTerrariumService


@node_op("memory.read")
async def read(service: LocalTerrariumService, *, creature_id: str) -> dict[str, Any]:
    """The notes in a creature's memory, the newest first."""
    return await read_memory(service.engine.get_creature(creature_id).agent)


@node_op("memory.earlier")
async def earlier(
    service: LocalTerrariumService, *, creature_id: str, name: str, where: str = SESSION
) -> dict[str, Any]:
    """What a note of a creature said before, also one that is deleted."""
    agent = service.engine.get_creature(creature_id).agent
    return {"texts": await agent_earlier(agent, name, where)}


@node_op("memory.take_over")
async def take_over(
    service: LocalTerrariumService, *, creature_id: str, folder: str
) -> dict[str, Any]:
    """Give the project the kept notes it had while its folder was ``folder``."""
    agent = service.engine.get_creature(creature_id).agent
    return await agent_take_memory_over(agent, folder)


@node_op("memory.team_read")
async def team_read(
    service: LocalTerrariumService, *, graph_id: str
) -> list[dict[str, Any]]:
    """The team notes of the part of a graph that runs here, deletions included."""
    return service.engine._environments[graph_id].team_notes.rows()


@node_op("memory.team_join")
async def team_join(
    service: LocalTerrariumService, *, graph_id: str, rows: list[dict[str, Any]]
) -> bool:
    """Take in the team notes of the other parts of a graph."""
    return service.engine._environments[graph_id].team_notes.join(rows)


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
