"""The MCP servers of a project, asked of the machine where its sessions run."""

import asyncio
from collections.abc import Callable
from typing import Any

from kohakuterrarium.studio.node import operations
from kohakuterrarium.studio.persistence.projects.membership import ProjectRoot
from kohakuterrarium.studio.persistence.projects.servers import (
    home_of_project,
    list_servers,
    put_servers,
    save_project,
    switch_server,
    take_server,
)
from kohakuterrarium.terrarium.service.service import TerrariumService

operations.load()


class ServersOfProject:
    """The servers that every session of ``project``, one of the account ``user_id``, has."""

    def __init__(
        self,
        service: TerrariumService,
        project: ProjectRoot,
        *,
        user_id: int | None = None,
    ) -> None:
        self._service = service
        self._project = project
        self._user_id = user_id

    async def rows(self) -> list[dict[str, Any]]:
        """They and those for every creature, without what they are given."""
        return await self._ask(list_servers, "projects.list_mcp")

    async def put(self, servers: list[dict[str, Any]]) -> None:
        """Add ``servers``, which saves the project; each replaces one of its name."""
        await self._ask(put_servers, "projects.put_mcp", servers=servers)
        place = self._project.node, self._project.path
        if home_of_project(self._project.node)[0]:
            await asyncio.to_thread(save_project, *place, user_id=self._user_id)

    async def take(self, name: str) -> None:
        """Take a server away."""
        await self._ask(take_server, "projects.take_mcp", name=name)

    async def switch(self, name: str, enabled: bool) -> None:
        """Turn one of them on or off for this project."""
        about = {"name": name, "enabled": enabled}
        await self._ask(switch_server, "projects.switch_mcp", **about)

    async def _ask(self, here: Callable[..., Any], there: str, **about: Any) -> Any:
        home, node = home_of_project(self._project.node)
        path = self._project.path
        if not home:
            account = {"user_id": self._user_id}
            return await asyncio.to_thread(here, node, path, **about, **account)
        asked = {"node": node, "path": path, **about}
        return await self._service.node_call(there, asked, node=home)


__all__ = ["ServersOfProject"]
