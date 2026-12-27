"""The MCP servers that every session of a project has, at ``/api/projects/{id}/mcp``."""

from collections.abc import Awaitable
from typing import Any

from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field

from kohakuterrarium.api.auth import User, get_optional_user
from kohakuterrarium.api.caller.session_folders import (
    SessionFolders,
    get_session_folders,
)
from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routes.persistence.projects.call import user_id_of
from kohakuterrarium.api.routes.persistence.projects.listing import with_live
from kohakuterrarium.api.routing import Router
from kohakuterrarium.errors import MCPError
from kohakuterrarium.mcp.entry.pasted import read_pasted
from kohakuterrarium.studio.identity.mcp.record import MCPServerRequest
from kohakuterrarium.studio.persistence.projects import build_view
from kohakuterrarium.studio.persistence.projects.asking import ServersOfProject
from kohakuterrarium.terrarium.service.service import TerrariumService

router = Router()


class ProjectServers(BaseModel):
    """Servers for every session of a project; each replaces one of its name."""

    servers: list[MCPServerRequest] = Field(min_length=1)


class SwitchedServer(BaseModel):
    """Whether a server is on for the project."""

    enabled: bool


class PastedServers(BaseModel):
    """What the README of a server gives to paste."""

    text: str


class _Asked:
    """The project that a request is about."""

    def __init__(
        self,
        project_id: str,
        folders: SessionFolders = Depends(get_session_folders),
        service: TerrariumService = Depends(get_service),
        user: User | None = Depends(get_optional_user),
    ) -> None:
        self._id = project_id
        self._folders, self._service = folders, service
        self._account = user_id_of(user)

    async def servers(self) -> ServersOfProject:
        """Its servers; 404 when the caller has no such project."""

        def find(index: Any, *, live: Any) -> Any:
            return build_view(index, user_id=self._account, live=live).get(self._id)

        project = await with_live(self._service, self._folders, find)
        if project is None:
            raise HTTPException(404, f"Unknown project: {self._id}")
        return ServersOfProject(self._service, project, user_id=self._account)


@router.get("/{project_id}/mcp")
async def list_servers(asked: _Asked = Depends()):
    """The servers of a project and those for every creature: ``name``, ``about`` (the
    program, or the host of the address), ``source`` and ``enabled``; nothing else of them.
    """
    return {"servers": await _answer((await asked.servers()).rows())}


@router.post("/{project_id}/mcp/read")
async def read_servers(req: PastedServers, asked: _Asked = Depends()):
    """The servers a pasted text describes, and what it leaves open; nothing is saved."""
    await asked.servers()
    try:
        return read_pasted(req.text).to_dict()
    except MCPError as e:
        raise HTTPException(400, str(e)) from e


@router.post("/{project_id}/mcp")
async def add_servers(req: ProjectServers, asked: _Asked = Depends()):
    """Give every session of a project servers, which saves the project."""
    added = [one.model_dump(exclude_defaults=True) for one in req.servers]
    await _answer((await asked.servers()).put(added))
    return {"status": "saved"}


@router.put("/{project_id}/mcp/{name}")
async def switch_server(name: str, req: SwitchedServer, asked: _Asked = Depends()):
    """Turn a server on or off for a project: one of its own, or one for every creature."""
    await _answer((await asked.servers()).switch(name, req.enabled))
    return {"status": "saved"}


@router.delete("/{project_id}/mcp/{name}")
async def remove_server(name: str, asked: _Asked = Depends()):
    """Take a server away from every session of a project."""
    await _answer((await asked.servers()).take(name))
    return {"status": "removed", "name": name}


async def _answer(change: Awaitable[Any]) -> Any:
    try:
        return await change
    except KeyError as e:
        raise HTTPException(404, e.args[0] if e.args else str(e)) from e
    except (MCPError, ValueError) as e:
        raise HTTPException(400, str(e)) from e
