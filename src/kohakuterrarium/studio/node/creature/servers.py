"""Give one creature an MCP server of its own, or take one away again."""

from typing import Any

from kohakuterrarium.errors import NotFoundError
from kohakuterrarium.terrarium.creature.modules import mcp_inventory
from kohakuterrarium.terrarium.service.node.registry import node_op
from kohakuterrarium.terrarium.session.observers import announce_change


@node_op("creatures.add_mcp_servers")
async def add_mcp_servers(
    service: Any, *, creature_id: str, servers: list[dict[str, Any]]
) -> dict[str, Any]:
    """Add ``servers`` for this creature only; each takes the place of its name."""
    creature = _creature(service, creature_id)
    for server in servers:
        await creature.agent.add_mcp_server(server)
    return await _saved(service, creature)


@node_op("creatures.remove_mcp_server")
async def remove_mcp_server(
    service: Any, *, creature_id: str, name: str
) -> dict[str, Any]:
    """Take away a server that was added for this creature only."""
    creature = _creature(service, creature_id)
    await creature.agent.remove_mcp_server(name)
    return await _saved(service, creature)


def _creature(service: Any, creature_id: str) -> Any:
    try:
        return service.engine.get_creature(creature_id)
    except KeyError:
        raise NotFoundError(f"creature {creature_id!r} not found") from None


async def _saved(service: Any, creature: Any) -> dict[str, Any]:
    await service.engine.checkpoint_graph(creature.graph_id)
    announce_change(service.engine, creature.graph_id)
    return {"servers": mcp_inventory(creature.agent)}


__all__ = ["add_mcp_servers", "remove_mcp_server"]
