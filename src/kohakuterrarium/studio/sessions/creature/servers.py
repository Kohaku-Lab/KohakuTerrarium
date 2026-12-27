"""MCP servers that one creature has for itself, wherever it runs."""

from typing import Any

from kohakuterrarium.studio.node import operations
from kohakuterrarium.terrarium.service.service import TerrariumService

operations.load()


async def add_servers(
    service: TerrariumService, creature_id: str, servers: list[dict[str, Any]]
) -> dict[str, Any]:
    """Give a creature ``servers`` of its own; ``servers`` of the answer are all it has."""
    asked = {"creature_id": creature_id, "servers": servers}
    return await service.node_call(
        "creatures.add_mcp_servers", asked, creature=creature_id
    )


async def remove_server(
    service: TerrariumService, creature_id: str, name: str
) -> dict[str, Any]:
    """Take away one that was added to this creature alone."""
    asked = {"creature_id": creature_id, "name": name}
    return await service.node_call(
        "creatures.remove_mcp_server", asked, creature=creature_id
    )


__all__ = ["add_servers", "remove_server"]
