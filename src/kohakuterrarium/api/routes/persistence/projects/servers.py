"""The MCP servers that every session of a project has, at ``/api/projects/{id}/mcp``."""

from typing import Any

from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field

from kohakuterrarium.api.auth import User, get_optional_user
from kohakuterrarium.api.caller.session_folders import (
    SessionFolders,
    get_session_folders,
)
from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routes.persistence._executor import (
    run_in_persistence_executor,
)
from kohakuterrarium.api.routes.persistence.projects.listing import with_live
from kohakuterrarium.api.routes.persistence.projects.call import (
    call_projects,
    user_id_of,
)
from kohakuterrarium.api.routing import Router
from kohakuterrarium.errors import MCPError, NotFoundError
from kohakuterrarium.mcp.entry.pasted import read_pasted
from kohakuterrarium.studio.identity.mcp.record import MCPServerRequest
from kohakuterrarium.studio.persistence.projects import build_view
from kohakuterrarium.studio.persistence.projects.servers import (
    project_servers,
    put_project_servers,
    take_project_server,
)
from kohakuterrarium.terrarium.service.service import TerrariumService

router = Router()


class ProjectServers(BaseModel):
    """Servers for every session of a project; each replaces one of its name."""

    servers: list[MCPServerRequest] = Field(min_length=1)


class PastedServers(BaseModel):
    """What the README of a server gives to paste."""

    text: str


@router.get("/{project_id}/mcp")
async def list_servers(
    project_id: str,
    folders: SessionFolders = Depends(get_session_folders),
    user: User | None = Depends(get_optional_user),
):
    """The servers of a project, without what they are given in secret."""
    del folders
    servers = await run_in_persistence_executor(
        call_projects, project_servers, project_id, user_id=user_id_of(user)
    )
    hidden = ("env", "headers")
    return {
        "servers": [
            {key: one[key] for key in one if key not in hidden} for one in servers
        ]
    }


@router.post("/{project_id}/mcp/read")
async def read_servers(
    project_id: str,
    req: PastedServers,
    folders: SessionFolders = Depends(get_session_folders),
):
    """The servers a pasted text describes, and what it leaves open; nothing is saved."""
    del project_id, folders
    try:
        return read_pasted(req.text).to_dict()
    except MCPError as e:
        raise HTTPException(400, str(e)) from e


@router.post("/{project_id}/mcp")
async def add_servers(
    project_id: str,
    req: ProjectServers,
    folders: SessionFolders = Depends(get_session_folders),
    service: TerrariumService = Depends(get_service),
    user: User | None = Depends(get_optional_user),
):
    """Give every session of a project servers, which saves the project."""
    servers = [one.model_dump(exclude_defaults=True) for one in req.servers]
    account = user_id_of(user)

    def put(index: Any, *, live: Any) -> None:
        project = build_view(index, user_id=account, live=live).get(project_id)
        if project is None:
            raise NotFoundError(f"Unknown project: {project_id}")
        put_project_servers(project, servers, user_id=account)

    await with_live(service, folders, put)
    return {"status": "saved"}


@router.delete("/{project_id}/mcp/{name}")
async def remove_server(
    project_id: str,
    name: str,
    folders: SessionFolders = Depends(get_session_folders),
    user: User | None = Depends(get_optional_user),
):
    """Take a server away from every session of a project."""
    del folders
    await run_in_persistence_executor(
        call_projects, take_project_server, project_id, name, user_id=user_id_of(user)
    )
    return {"status": "removed", "name": name}
