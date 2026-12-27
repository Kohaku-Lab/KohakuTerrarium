"""MCP servers of one creature: add one for it alone, or take that away.

Which it has, and turning one off or on, is among its modules (``mcp``).
"""

from collections.abc import Awaitable
from typing import Any

from fastapi import Depends, HTTPException
from pydantic import BaseModel

from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routes.sessions_v2._helpers import resolve_creature_id
from kohakuterrarium.api.routing import Router
from kohakuterrarium.errors import MCPError
from kohakuterrarium.mcp.entry.pasted import read_pasted
from kohakuterrarium.studio.identity.mcp.record import MCPServerRequest
from kohakuterrarium.studio.sessions.creature import servers as creature_servers
from kohakuterrarium.terrarium.service.service import TerrariumService

router = Router()


class AddedServers(BaseModel):
    """Servers for one creature; each takes the place of one that has its name."""

    servers: list[MCPServerRequest]


class PastedServers(BaseModel):
    """What the README of a server gives to paste."""

    text: str


@router.post("/{session_id}/creatures/{creature_id}/mcp/read")
async def read_servers(
    session_id: str,
    creature_id: str,
    req: PastedServers,
    service: TerrariumService = Depends(get_service),
):
    """The servers a pasted text describes, and what it leaves open; nothing is saved."""
    await resolve_creature_id(service, creature_id, session_id)
    try:
        return read_pasted(req.text).to_dict()
    except MCPError as e:
        raise HTTPException(400, str(e)) from e


@router.post("/{session_id}/creatures/{creature_id}/mcp")
async def add_servers(
    session_id: str,
    creature_id: str,
    req: AddedServers,
    service: TerrariumService = Depends(get_service),
):
    """Give this creature servers of its own; the answer lists all it has then."""
    cid = await resolve_creature_id(service, creature_id, session_id)
    servers = [one.model_dump(exclude_defaults=True) for one in req.servers]
    return await _answer(creature_servers.add_servers(service, cid, servers))


@router.delete("/{session_id}/creatures/{creature_id}/mcp/{name}")
async def remove_server(
    session_id: str,
    creature_id: str,
    name: str,
    service: TerrariumService = Depends(get_service),
):
    """Take away a server that was added to this creature alone."""
    cid = await resolve_creature_id(service, creature_id, session_id)
    return await _answer(creature_servers.remove_server(service, cid, name))


async def _answer(asked: Awaitable[dict[str, Any]]) -> dict[str, Any]:
    try:
        return await asked
    except KeyError as e:
        raise HTTPException(404, e.args[0] if e.args else str(e)) from e
    except (MCPError, ValueError) as e:
        raise HTTPException(400, str(e)) from e
