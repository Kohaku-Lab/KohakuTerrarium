"""Give a creature MCP servers, take one away, and join those of the parts of a team."""

import asyncio
from typing import Any

from kohakuterrarium.core.config.creature_servers import (
    CREATURE,
    EVERYONE,
    PROJECT,
    SESSION,
    servers_of,
)
from kohakuterrarium.core.hands import hands_of
from kohakuterrarium.errors import InvalidRequestError, NotFoundError
from kohakuterrarium.mcp.entry.checked import checked_entry
from kohakuterrarium.studio.identity.mcp.servers import delete_server, upsert_server
from kohakuterrarium.terrarium.creature.modules import mcp_inventory
from kohakuterrarium.terrarium.service.node.registry import node_op
from kohakuterrarium.terrarium.session.observers import announce_change


@node_op("creatures.put_mcp_servers")
async def put_mcp_servers(
    service: Any,
    *,
    creature_id: str,
    servers: list[dict[str, Any]],
    whose: str = CREATURE,
    turn_on: bool = True,
) -> dict[str, Any]:
    """Give ``servers`` to this creature, to all of its session or of this machine; each
    takes the place of its name. ``turn_on``: this creature has them on."""
    agent = _creature(service, creature_id).agent
    entries = [checked_entry(server) for server in servers]
    for entry in entries:
        match whose:
            case "creature":
                await agent.add_mcp_server(entry)
            case "session":
                agent.environment.mcp_servers.put(entry)
            case "everyone":
                await asyncio.to_thread(upsert_server, entry)
            case _:
                raise InvalidRequestError(f"Nobody is called {whose!r} here")
        if turn_on:
            agent.forget_mcp_switch(entry["name"])
    return await _looked(service, creature_id, whose, entries[-1]["name"])


@node_op("creatures.take_mcp_server")
async def take_mcp_server(
    service: Any, *, creature_id: str, name: str, whose: str = CREATURE
) -> dict[str, Any]:
    """Take a server away from whom it is for."""
    agent = _creature(service, creature_id).agent
    match whose:
        case "creature":
            await agent.remove_mcp_server(name)
        case "session":
            agent.environment.mcp_servers.drop(name)
        case "everyone":
            if not await asyncio.to_thread(delete_server, name):
                raise NotFoundError(f"MCP server not found: {name}")
        case _:
            raise InvalidRequestError(f"Nobody is called {whose!r} here")
    return await _looked(service, creature_id, whose, name)


@node_op("creatures.look_for_mcp")
async def look_for_mcp(
    service: Any, *, creature_id: str, name: str, turn_on: bool = False
) -> dict[str, Any]:
    """Have a creature follow what was changed elsewhere for the server ``name``."""
    agent = _creature(service, creature_id).agent
    if turn_on:
        agent.forget_mcp_switch(name)
    return await _looked(service, creature_id, PROJECT, name)


@node_op("creatures.mcp_entry")
async def mcp_entry(
    service: Any, *, creature_id: str, name: str, whose: str
) -> dict[str, Any]:
    """How a server that a creature has is reached, with its keys; for another list."""
    return _entry(_creature(service, creature_id).agent, name, whose)


@node_op("creatures.mcp_place")
async def mcp_place(service: Any, *, creature_id: str) -> dict[str, str]:
    """Where a creature works, which says its project, and the folder of its config."""
    agent = _creature(service, creature_id).agent
    hands = hands_of(agent)
    return {
        "place": hands.place.base if hands else "",
        "folder": str((hands.folder if hands else agent.workspace.get()) or ""),
        "config": str(agent.config.agent_path or ""),
    }


@node_op("team.mcp_read")
async def team_read(service: Any, *, graph_id: str) -> list[dict[str, Any]]:
    """The servers of the part of a graph that runs here, those that are gone included."""
    return service.engine._environments[graph_id].mcp_servers.rows()


@node_op("team.mcp_join")
async def team_join(service: Any, *, graph_id: str, rows: list[dict[str, Any]]) -> bool:
    """Take in the servers of the other parts of a graph."""
    if not service.engine._environments[graph_id].mcp_servers.join(rows):
        return False
    await _team_looks(service, graph_id)
    return True


def _creature(service: Any, creature_id: str) -> Any:
    try:
        return service.engine.get_creature(creature_id)
    except KeyError:
        raise NotFoundError(f"creature {creature_id!r} not found") from None


def _entry(agent: Any, name: str, whose: str) -> dict[str, Any]:
    server = agent.mcp_servers().get(name)
    if server is None or server.source != whose:
        raise NotFoundError(f"This creature has no MCP server {name!r} from there")
    settled = servers_of(agent.config, project=agent.project_servers)[name]
    return {**server.entry, **({} if settled.enabled else {"enabled": False})}


async def _looked(
    service: Any, creature_id: str, whose: str, name: str
) -> dict[str, Any]:
    creature = _creature(service, creature_id)
    await creature.agent.look_for_mcp_servers(name)
    if whose == SESSION:
        await _team_looks(service, creature.graph_id)
    elif whose != EVERYONE:
        await service.engine.checkpoint_graph(creature.graph_id)
        announce_change(service.engine, creature.graph_id)
    return {"servers": mcp_inventory(creature.agent)}


async def _team_looks(service: Any, graph_id: str) -> None:
    """Save the servers of a graph with its creatures, and have each connect to them."""
    engine = service.engine
    for creature_id in sorted(engine.get_graph(graph_id).resident_ids):
        agent = engine.get_creature(creature_id).agent
        if hasattr(agent, "look_for_mcp_servers"):
            await agent.look_for_mcp_servers()
    await engine.checkpoint_graph(graph_id)
    announce_change(engine, graph_id)


__all__ = [
    "look_for_mcp",
    "mcp_entry",
    "mcp_place",
    "put_mcp_servers",
    "take_mcp_server",
    "team_join",
    "team_read",
]
