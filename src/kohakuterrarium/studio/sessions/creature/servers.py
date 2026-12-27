"""For whom an MCP server is: give a creature one, move it, take it away.

What is for the creature, its session or every creature is changed where the creature
runs; what is for its project in the projects of the account, on the host.
"""

import asyncio
from collections.abc import Callable
from typing import Any

from kohakuterrarium.core.config.creature_servers import (
    CREATURE,
    EVERYONE,
    PROJECT,
    SESSION,
)
from kohakuterrarium.errors import InvalidRequestError, NotFoundError
from kohakuterrarium.hypha.place import files_node
from kohakuterrarium.studio.node import operations
from kohakuterrarium.studio.persistence.projects.membership import ProjectRoot
from kohakuterrarium.studio.persistence.projects.ops import build_view
from kohakuterrarium.studio.persistence.projects.servers import (
    put_project_servers,
    take_project_server,
)
from kohakuterrarium.studio.persistence.session_index import get_session_index_default
from kohakuterrarium.terrarium.service.service import TerrariumService
from kohakuterrarium.utils.config_dir import saved_sessions_dir

operations.load()

# The narrowest first.
FOR_WHOM = (CREATURE, SESSION, PROJECT, EVERYONE)


def _index() -> Any:
    return get_session_index_default(saved_sessions_dir())


class ServersOf:
    """The MCP servers of one creature, for who may change them.

    ``index`` gives the sessions of the account ``user_id``, by which its projects are
    known.
    """

    def __init__(
        self,
        service: TerrariumService,
        creature_id: str,
        *,
        index: Callable[[], Any] = _index,
        user_id: int | None = None,
    ) -> None:
        self._service = service
        self._cid = creature_id
        self._index = index
        self._user_id = user_id

    async def place(self) -> dict[str, str]:
        """``node`` and ``folder`` it works in, and the folder of its ``config``."""
        said = await self._ask("creatures.mcp_place")
        node = files_node(self._home(), said["place"])
        return {"node": node, "folder": said["folder"], "config": said["config"]}

    async def project(self) -> ProjectRoot | None:
        """The project it works in, None when its folder is none."""
        place = await self.place()
        at = (place["node"], place["folder"])

        def find() -> ProjectRoot | None:
            view = build_view(self._index(), user_id=self._user_id, live=[at])
            return view.resolve(*at)

        return await asyncio.to_thread(find)

    async def choices(self) -> dict[str, Any]:
        """For whom a server of this creature can be, and its ``project``."""
        project = await self.project()
        found = [one for one in FOR_WHOM if one != PROJECT or project is not None]
        return {"for_whom": found, "project": project.ref() if project else None}

    async def put(
        self, servers: list[dict[str, Any]], whose: str, *, turn_on: bool = True
    ) -> dict[str, Any]:
        """Give ``servers`` to whom they are for; ``servers`` of the answer are all that
        this creature has then."""
        if whose not in FOR_WHOM or not servers:
            raise InvalidRequestError(f"An MCP server cannot be for {whose!r}")
        if whose != PROJECT:
            asked = {"servers": servers, "whose": whose, "turn_on": turn_on}
            return await self._ask("creatures.put_mcp_servers", **asked)
        if (project := await self.project()) is None:
            raise NotFoundError("This creature works in no project")
        await asyncio.to_thread(
            put_project_servers, project, servers, user_id=self._user_id
        )
        return await self._look(servers[-1]["name"], turn_on)

    async def take(self, name: str, whose: str) -> dict[str, Any]:
        """Take a server away from whom it is for."""
        if whose != PROJECT:
            asked = {"name": name, "whose": whose}
            return await self._ask("creatures.take_mcp_server", **asked)
        project = await self.project()
        await asyncio.to_thread(
            take_project_server,
            project.id if project else "",
            name,
            user_id=self._user_id,
        )
        return await self._look(name, False)

    async def move(self, name: str, whose: str, to: str) -> dict[str, Any]:
        """Have a server be for ``to`` and no longer for ``whose``."""
        if whose not in FOR_WHOM:
            raise InvalidRequestError(f"An MCP server cannot be moved from {whose!r}")
        entry = await self._ask("creatures.mcp_entry", name=name, whose=whose)
        moved = await self.put([entry], to, turn_on=False)
        return moved if to == whose else await self.take(name, whose)

    async def _look(self, name: str, turn_on: bool) -> dict[str, Any]:
        if keeper := getattr(self._service, "host_settings", None):
            await keeper.bring_up_to_date(self._home())
        return await self._ask("creatures.look_for_mcp", name=name, turn_on=turn_on)

    def _home(self) -> str:
        home_of = getattr(self._service, "home_of", None)
        return (home_of(self._cid) if home_of else None) or ""

    async def _ask(self, do: str, **about: Any) -> Any:
        asked = {"creature_id": self._cid, **about}
        return await self._service.node_call(do, asked, creature=self._cid)


__all__ = ["FOR_WHOM", "ServersOf"]
