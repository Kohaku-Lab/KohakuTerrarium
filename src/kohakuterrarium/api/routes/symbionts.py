"""Agents outside KT that manage the caller's whole KT: invite, see, write to, end."""

import asyncio
from typing import Any

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel
from starlette.requests import HTTPConnection

from kohakuterrarium.api.auth.dependencies import get_optional_user, refuse_anonymous
from kohakuterrarium.api.auth.models import User
from kohakuterrarium.api.link.keys import LinkKeys
from kohakuterrarium.api.symbionts.keeper import symbionts_of
from kohakuterrarium.errors import NotFoundError
from kohakuterrarium.link.lines import invitation_text
from kohakuterrarium.studio.symbionts import view
from kohakuterrarium.studio.symbionts.host import SymbiontHost

router = APIRouter()


class SayBody(BaseModel):
    text: str


class InvitationBody(BaseModel):
    """Where the agent reaches this server; by default where the request came to."""

    at: str = ""


class ReadBody(BaseModel):
    """The last entry of the timeline that was on the screen."""

    seq: int


async def get_host(
    conn_info: HTTPConnection, user: User | None = Depends(get_optional_user)
) -> SymbiontHost:
    """Dependency: the Symbionts of the caller's account."""
    refuse_anonymous(conn_info, user)
    return await symbionts_of(conn_info, user)


def _user_id(user: User | None) -> int | None:
    return user.id if user is not None else None


@router.get("")
async def list_symbionts(
    host: SymbiontHost = Depends(get_host),
    user: User | None = Depends(get_optional_user),
) -> dict[str, Any]:
    """Those with a key, those that left, and the invitations still open."""
    links = await asyncio.to_thread(LinkKeys().of_whole_kt, _user_id(user))
    return {
        "symbionts": [view.row(one) for one in host.seated()]
        + [view.past_row(*record) for record in host.past()],
        "invitations": [
            {"guest_id": link.guest_id, "expires_at": link.expires_at}
            for link in links
            if link.is_invitation
        ],
    }


@router.post("/invitations")
async def invite_symbiont(
    request: Request,
    body: InvitationBody | None = None,
    host: SymbiontHost = Depends(get_host),
    user: User | None = Depends(get_optional_user),
) -> dict[str, Any]:
    """Create a one-time code, shown only in this answer; ``text`` is for the agent."""
    code, link = await asyncio.to_thread(
        lambda: LinkKeys().invite(privileged=True, user_id=_user_id(user))
    )
    return {
        "code": code,
        "text": invitation_text(code, (body and body.at) or str(request.base_url)),
        "guest_id": link.guest_id,
        "expires_at": link.expires_at,
        "whole_kt": True,
    }


@router.delete("/{symbiont_id}")
async def end_symbiont(
    symbiont_id: str,
    host: SymbiontHost = Depends(get_host),
    user: User | None = Depends(get_optional_user),
) -> dict[str, Any]:
    """Take back an invitation or a key; its timeline is kept."""
    keys = LinkKeys()
    links = await asyncio.to_thread(keys.of_whole_kt, _user_id(user))
    seated = symbiont_id in {one.symbiont.id for one in host.seated()}
    if not seated and symbiont_id not in {link.guest_id for link in links}:
        raise NotFoundError(f"There is no Symbiont {symbiont_id!r}")
    await asyncio.to_thread(keys.forget, symbiont_id)
    await host.dismiss(symbiont_id)
    return {"removed": symbiont_id}


@router.delete("/{symbiont_id}/record")
async def forget_symbiont(
    symbiont_id: str, host: SymbiontHost = Depends(get_host)
) -> dict[str, Any]:
    """Delete the timeline and the list of one that has left."""
    await host.forget(symbiont_id)
    return {"forgotten": symbiont_id}


@router.get("/{symbiont_id}/timeline")
async def symbiont_timeline(
    symbiont_id: str,
    limit: int = Query(50, ge=1, le=500),
    before: int | None = None,
    host: SymbiontHost = Depends(get_host),
) -> dict[str, Any]:
    folder, _symbiont = host.find(symbiont_id)
    return view.timeline(folder, limit, before)


@router.get("/{symbiont_id}/work")
async def symbiont_work(
    symbiont_id: str, host: SymbiontHost = Depends(get_host)
) -> list[dict[str, Any]]:
    folder, _symbiont = host.find(symbiont_id)
    return view.work(folder)


@router.post("/{symbiont_id}/messages")
async def write_to_symbiont(
    symbiont_id: str, body: SayBody, host: SymbiontHost = Depends(get_host)
) -> dict[str, Any]:
    """Words of the user; they wake it if it waits, else it reads them later."""
    return host.get(symbiont_id).user_says(body.text)


@router.post("/{symbiont_id}/read")
async def timeline_read(
    symbiont_id: str, body: ReadBody, host: SymbiontHost = Depends(get_host)
) -> dict[str, Any]:
    one = host.get(symbiont_id)
    one.user_read(body.seq)
    return view.row(one)
