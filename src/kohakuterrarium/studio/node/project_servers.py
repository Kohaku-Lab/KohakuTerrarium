"""The MCP servers of the projects on this machine: for its creatures, and to change them."""

import asyncio
from typing import Any, TypeVar

from kohakuterrarium.core.hands import hands_of
from kohakuterrarium.hypha.place import files_node
from kohakuterrarium.terrarium.service.node.registry import node_op
from kohakuterrarium.utils.deferred import deferred

list_servers = deferred(
    "kohakuterrarium.studio.persistence.projects.servers:list_servers"
)
put_servers = deferred(
    "kohakuterrarium.studio.persistence.projects.servers:put_servers"
)
servers_for = deferred(
    "kohakuterrarium.studio.persistence.projects.servers:servers_for"
)
switch_server = deferred(
    "kohakuterrarium.studio.persistence.projects.servers:switch_server"
)
take_server = deferred(
    "kohakuterrarium.studio.persistence.projects.servers:take_server"
)
projects_in = deferred("kohakuterrarium.studio.persistence.projects.store:projects_in")
records_in = deferred("kohakuterrarium.studio.persistence.projects.store:records_in")

E = TypeVar("E")


def follow_projects(engine: E) -> E:
    """Have the creatures of ``engine`` get the servers of their projects.

    They are in the projects file of its account on this machine. What other folders are
    projects, a worker of a laboratory is told by its host. Returns the engine.
    """

    def servers(agent: Any) -> list[dict[str, Any]]:
        told = engine.settings_of_host
        hands = hands_of(agent)
        node = files_node("", hands.place.base if hands else "")
        folder = hands.folder if hands else agent.workspace.get()
        records = records_in(projects_in(engine.data_dir))
        others = told.projects if told else ()
        return servers_for(records, node, str(folder or ""), others)

    engine.project_servers = servers
    return engine


@node_op("projects.list_mcp")
async def list_mcp(_service: Any, *, node: str, path: str) -> list[dict[str, Any]]:
    """The servers of a project on this machine, without what they are given."""
    return await asyncio.to_thread(list_servers, node, path)


@node_op("projects.put_mcp")
async def put_mcp(
    _service: Any, *, node: str, path: str, servers: list[dict[str, Any]]
) -> None:
    """Give every session of a project on this machine servers."""
    await asyncio.to_thread(put_servers, node, path, servers=servers)


@node_op("projects.take_mcp")
async def take_mcp(_service: Any, *, node: str, path: str, name: str) -> None:
    """Take a server away from a project on this machine."""
    await asyncio.to_thread(take_server, node, path, name=name)


@node_op("projects.switch_mcp")
async def switch_mcp(
    _service: Any, *, node: str, path: str, name: str, enabled: bool
) -> None:
    """Turn a server on or off for a project on this machine."""
    await asyncio.to_thread(switch_server, node, path, name=name, enabled=enabled)


__all__ = ["follow_projects", "list_mcp", "put_mcp", "switch_mcp", "take_mcp"]
