"""``/api/remote-access/agents``: agents elsewhere that use this computer."""

from typing import Any

from fastapi import Depends, Request
from pydantic import BaseModel, Field

from kohakuterrarium.api.auth.dependencies import (
    User,
    get_optional_user,
    require_operator,
)
from kohakuterrarium.api.remote_access.manager import RemoteAccess
from kohakuterrarium.api.remote_access.rules import (
    CloseRequest,
    answers,
    no_longer_waits,
    refused,
    remote_access,
)
from kohakuterrarium.api.remote_access.ways.base import WayError
from kohakuterrarium.api.routing import Router

router = Router(dependencies=[Depends(require_operator)])


class OpenBody(BaseModel):
    way: str


class AnswerBody(BaseModel):
    allow: bool


class FolderBody(BaseModel):
    path: str = Field(max_length=4096)


class KeyBody(BaseModel):
    """What the list calls the agent that gets an address of its own, and by which way it
    comes; without one by that opened last."""

    name: str = Field(default="", max_length=200)
    way: str = ""


class AgentBody(BaseModel):
    """What an agent may use besides files and commands; a missing one stays."""

    screen: bool | None = None
    manage: bool | None = None


@router.post("/open")
async def open_for_agents(
    body: OpenBody, remote: RemoteAccess = Depends(remote_access)
) -> dict[str, Any]:
    """Start opening a way for agents; the status tells how it goes."""
    try:
        await remote.open(body.way, remote.agents)
    except WayError as exc:
        raise refused(exc) from exc
    return remote.status()


@router.post("/close")
async def close_for_agents(
    body: CloseRequest | None = None, remote: RemoteAccess = Depends(remote_access)
) -> dict[str, Any]:
    """Shut agents out at one address, or everywhere without a way; paired devices keep
    an address they use as well."""
    await remote.close(remote.agents, body and body.way)
    return remote.status()


@router.post("/expect")
async def expect_agent(
    remote: RemoteAccess = Depends(remote_access),
) -> dict[str, Any]:
    """The user adds an agent now: the pages ask by themselves when it comes."""
    remote.agents.desk.expect()
    return remote.status()


@router.post("/requests/{request_id}", dependencies=[Depends(answers)])
async def answer_agent(
    request_id: str, body: AnswerBody, remote: RemoteAccess = Depends(remote_access)
) -> dict[str, Any]:
    """Allow or refuse an agent that waits."""
    if not remote.agents.desk.answer(request_id, body.allow):
        raise no_longer_waits()
    return remote.status()


@router.post("/folders")
async def add_folder(
    body: FolderBody, remote: RemoteAccess = Depends(remote_access)
) -> dict[str, Any]:
    """Let agents start in a folder."""
    await remote.agents.add_folder(body.path)
    return remote.status()


@router.delete("/folders/{name}")
async def remove_folder(
    name: str, remote: RemoteAccess = Depends(remote_access)
) -> dict[str, Any]:
    """Take a folder off the list and end what agents run in it; its files stay."""
    await remote.agents.remove_folder(name)
    return remote.status()


@router.post("/keys")
async def add_key(
    body: KeyBody, remote: RemoteAccess = Depends(remote_access)
) -> dict[str, Any]:
    """Make an address with a key for an agent that cannot sign in."""
    try:
        agent_id = await remote.agents.add_key(body.name, body.way)
    except WayError as exc:
        raise refused(exc) from exc
    return {"id": agent_id, "address": remote.agents.address_of(agent_id)}


@router.get("/{agent_id}/address")
async def agent_address(
    agent_id: str, remote: RemoteAccess = Depends(remote_access)
) -> dict[str, str]:
    """The address of an agent with a key; whoever knows it is that agent."""
    return {"address": remote.agents.address_of(agent_id)}


@router.patch("/{agent_id}")
async def change_agent(
    agent_id: str,
    body: AgentBody,
    request: Request,
    remote: RemoteAccess = Depends(remote_access),
    user: User | None = Depends(get_optional_user),
) -> dict[str, Any]:
    """Give an agent a screen or the whole KT, or take it back."""
    await remote.agents.change(
        agent_id,
        screen=body.screen,
        manage=body.manage,
        user_id=user.id if user else None,
    )
    return remote.status()


@router.delete("/{agent_id}")
async def remove_agent(
    agent_id: str, remote: RemoteAccess = Depends(remote_access)
) -> dict[str, Any]:
    """Shut one agent out; to come back it has to be allowed again."""
    await remote.remove_agent(agent_id)
    return remote.status()


__all__ = ["router"]
