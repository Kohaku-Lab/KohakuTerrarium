"""Invite agents outside KT into a session, list them and take them out again."""

import asyncio
from typing import Any

from fastapi import Depends, HTTPException, Request
from fastapi.requests import HTTPConnection
from pydantic import BaseModel

from kohakuterrarium.api.auth.accounts.first_admin import owned_ids
from kohakuterrarium.api.auth.accounts.models import User
from kohakuterrarium.api.auth.dependencies import get_auth_config, get_optional_user
from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.link.door import OpenSession, find_among_open
from kohakuterrarium.api.link.keys import Link, LinkKeys
from kohakuterrarium.api.routing import Router
from kohakuterrarium.terrarium.multi_node.cluster import session_scope
from kohakuterrarium.terrarium.service.service import TerrariumService
from kohakuterrarium.utils.deferred import deferred

for_the_agent = deferred("kohakuterrarium.api.link.invitation:for_the_agent")

router = Router()

_NOT_RUNNING = {"code": "not_running", "message": "This session is not running."}


class InvitationPayload(BaseModel):
    """What the invited agent is in the session, and where it reaches this server.

    Without ``at`` it is the address the request came to. ``chosen`` says that the user
    named ``at`` for this agent, so that no other address is offered.
    """

    privileged: bool = False
    at: str = ""
    chosen: bool = False


def _links_of(
    conn: HTTPConnection, session: OpenSession, user: User | None
) -> list[Link]:
    owners = owned_ids(get_auth_config(conn), user)
    return LinkKeys().of_session(
        session.graph_id, session.session_name, owners, session.known_guests
    )


async def _open(service: TerrariumService, session_id: str) -> OpenSession:
    scope = session_scope(service, session_id)
    session = await find_among_open(
        service,
        lambda sessions: next((s for s in sessions if s.graph_id in scope), None),
    )
    if session is None:
        raise HTTPException(404, _NOT_RUNNING)
    return session


@router.post("/{session_id}/guests/invitations")
async def invite_guest(
    session_id: str,
    payload: InvitationPayload,
    request: Request,
    service: TerrariumService = Depends(get_service),
    user: User | None = Depends(get_optional_user),
) -> dict[str, Any]:
    """Create a one-time code, shown only in this answer; ``text`` is for the agent."""
    session = await _open(service, session_id)
    code, link = await asyncio.to_thread(
        lambda: LinkKeys().invite(
            graph_id=session.graph_id,
            session_name=session.session_name,
            privileged=payload.privileged,
            user_id=user.id if user is not None else None,
        )
    )
    return {
        "code": code,
        **for_the_agent(request, code, payload.at, payload.chosen),
        "guest_id": link.guest_id,
        "privileged": link.privileged,
        "expires_at": link.expires_at,
        "session": session.title,
    }


@router.get("/{session_id}/guests")
async def list_guests(
    session_id: str,
    request: Request,
    service: TerrariumService = Depends(get_service),
    user: User | None = Depends(get_optional_user),
) -> dict[str, Any]:
    """The agents that hold a key of this session, here or away, and open codes."""
    return await guests_of(session_id, request, service, user)


async def guests_of(
    session_id: str,
    conn: HTTPConnection,
    service: TerrariumService,
    user: User | None,
) -> dict[str, Any]:
    """The guests of a session and its open invitations, as ``user`` may see them."""
    session = await _open(service, session_id)
    links = await asyncio.to_thread(_links_of, conn, session, user)
    seated = {g["creature_id"]: g for g in session.guests}
    return {
        "guests": [
            {
                "guest_id": link.guest_id,
                "name": link.name,
                "privileged": link.privileged,
                "here": link.guest_id in seated,
                **(seated.get(link.guest_id, {}).get("guest") or {}),
            }
            for link in links
            if not link.is_invitation
        ],
        "invitations": [
            {
                "guest_id": link.guest_id,
                "privileged": link.privileged,
                "expires_at": link.expires_at,
            }
            for link in links
            if link.is_invitation
        ],
    }


@router.delete("/{session_id}/guests/{guest_id}")
async def remove_guest(
    session_id: str,
    guest_id: str,
    request: Request,
    service: TerrariumService = Depends(get_service),
    user: User | None = Depends(get_optional_user),
) -> dict[str, Any]:
    """Take back an invitation or a key; a guest that is here leaves at once.

    One that is gone already is removed too.
    """
    session = await _open(service, session_id)
    links = await asyncio.to_thread(_links_of, request, session, user)
    seated = guest_id in {g["creature_id"] for g in session.guests}
    if not seated and guest_id not in {link.guest_id for link in links}:
        if not await asyncio.to_thread(LinkKeys().is_gone, guest_id):
            raise HTTPException(404, "That guest is not in this session.")
    await asyncio.to_thread(LinkKeys().forget, guest_id)
    if seated:
        try:
            await service.remove_creature(guest_id)
        except KeyError:
            # Somebody else took it out meanwhile, unless it is still there.
            now = await _open(service, session_id)
            if guest_id in {g["creature_id"] for g in now.guests}:
                raise
    return {"removed": guest_id}
