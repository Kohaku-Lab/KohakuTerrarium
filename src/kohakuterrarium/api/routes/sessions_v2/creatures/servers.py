"""MCP servers of one creature: add one, say for whom it is, take it away.

Which it has, and turning one off or on, is among its modules (``mcp``). ``whose`` and
``to`` are ``creature`` (it alone, in this session), ``session``, ``project`` or
``everyone``.
"""

from collections.abc import Awaitable
from pathlib import Path
from typing import Any, Literal

from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field

from kohakuterrarium.api.auth import User, get_optional_user
from kohakuterrarium.api.auth.dependencies import may_change_host
from kohakuterrarium.api.auth.host_paths import HostPaths, get_host_paths
from kohakuterrarium.api.caller.session_folders import (
    SessionFolders,
    get_session_folders,
)
from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routes.persistence.projects.call import user_id_of
from kohakuterrarium.api.routes.sessions_v2._helpers import resolve_creature_id
from kohakuterrarium.api.routing import Router
from kohakuterrarium.errors import MCPError
from kohakuterrarium.mcp.entry.pasted import read_pasted
from kohakuterrarium.studio.identity.mcp.record import MCPServerRequest
from kohakuterrarium.studio.sessions.creature.servers import ServersOf
from kohakuterrarium.terrarium.service.service import TerrariumService

router = Router()

ForWhom = Literal["creature", "session", "project", "everyone"]


class AddedServers(BaseModel):
    """Servers and for whom they are; each takes the place of one that has its name."""

    servers: list[MCPServerRequest] = Field(min_length=1)
    whose: ForWhom = "creature"


class MovedServer(BaseModel):
    """For whom a server was, and for whom it is from now on."""

    whose: ForWhom
    to: ForWhom


class PastedServers(BaseModel):
    """What the README of a server gives to paste."""

    text: str


class _Asked:
    """The creature that a request is about, and what its caller may change."""

    def __init__(
        self,
        session_id: str,
        creature_id: str,
        service: TerrariumService = Depends(get_service),
        folders: SessionFolders = Depends(get_session_folders),
        user: User | None = Depends(get_optional_user),
        for_all: bool = Depends(may_change_host),
    ) -> None:
        self._about = (service, creature_id, session_id)
        self._account = {"index": folders.index, "user_id": user_id_of(user)}
        self.for_all = for_all

    async def servers(self, *whose: str) -> ServersOf:
        """Its servers; 403 where those for every creature are to be changed by somebody
        who may not change them in the settings either."""
        cid = await resolve_creature_id(*self._about)
        if "everyone" in whose and not self.for_all:
            raise HTTPException(403, "Only an administrator changes these servers")
        return ServersOf(self._about[0], cid, **self._account)


@router.get("/{session_id}/creatures/{creature_id}/mcp")
async def read_choices(
    asked: _Asked = Depends(), paths: HostPaths = Depends(get_host_paths)
):
    """For whom the caller may add a server to this creature (``for_whom``), its
    ``project``, and its name in ``studio`` when its config can be opened there."""
    servers = await asked.servers()
    choices = await _answer(servers.choices())
    if not asked.for_all:
        choices["for_whom"].remove("everyone")
    place = await _answer(servers.place())
    return {**choices, "studio": _in_studio(place, paths)}


@router.post("/{session_id}/creatures/{creature_id}/mcp/read")
async def read_servers(req: PastedServers, asked: _Asked = Depends()):
    """The servers a pasted text describes, and what it leaves open; nothing is saved."""
    await asked.servers()
    try:
        return read_pasted(req.text).to_dict()
    except MCPError as e:
        raise HTTPException(400, str(e)) from e


@router.post("/{session_id}/creatures/{creature_id}/mcp")
async def add_servers(req: AddedServers, asked: _Asked = Depends()):
    """Give servers to whom they are for; the answer lists all this creature has then."""
    servers = [one.model_dump(exclude_defaults=True) for one in req.servers]
    return await _answer((await asked.servers(req.whose)).put(servers, req.whose))


@router.put("/{session_id}/creatures/{creature_id}/mcp/{name}")
async def move_server(name: str, req: MovedServer, asked: _Asked = Depends()):
    """Have a server be for others than before."""
    servers = await asked.servers(req.whose, req.to)
    return await _answer(servers.move(name, req.whose, req.to))


@router.delete("/{session_id}/creatures/{creature_id}/mcp/{name}")
async def remove_server(
    name: str, whose: ForWhom = "creature", asked: _Asked = Depends()
):
    """Take a server away from whom it is for."""
    return await _answer((await asked.servers(whose)).take(name, whose))


def _in_studio(place: dict[str, str], paths: HostPaths) -> str | None:
    folder = Path(place["config"]) if place["config"] else None
    if folder is None or place["node"] not in ("", "_host"):
        return None
    creatures = paths.own_project() / "creatures"
    return folder.name if folder.parent == creatures else None


async def _answer(asked: Awaitable[Any]) -> Any:
    try:
        return await asked
    except KeyError as e:
        raise HTTPException(404, e.args[0] if e.args else str(e)) from e
    except (MCPError, ValueError) as e:
        raise HTTPException(400, str(e)) from e
