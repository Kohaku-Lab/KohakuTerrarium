"""Agents outside KT that manage the caller's whole KT: invite, see, write to, end."""

import asyncio
from pathlib import Path
from typing import Any

from fastapi import Depends, Query, Request
from pydantic import BaseModel, Field
from starlette.requests import HTTPConnection

from kohakuterrarium.api.answers.file_answer import file_answer
from kohakuterrarium.api.auth.accounts.first_admin import owned_ids
from kohakuterrarium.api.auth.accounts.models import User
from kohakuterrarium.api.auth.dependencies import (
    get_auth_config,
    get_optional_user,
    refuse_anonymous,
)
from kohakuterrarium.api.link.keys import Link, LinkKeys
from kohakuterrarium.api.managers.answers import AnswerBody
from kohakuterrarium.api.managers.keeper import AccountManagers
from kohakuterrarium.api.routing import Router
from kohakuterrarium.api.symbionts.keeper import symbionts_of
from kohakuterrarium.errors import NotFoundError
from kohakuterrarium.studio.attach.workspace.files import upload_file
from kohakuterrarium.studio.attach.workspace.source import file_here
from kohakuterrarium.utils.deferred import deferred

for_the_agent = deferred("kohakuterrarium.api.link.invitation:for_the_agent")

router = Router()


class SayBody(BaseModel):
    """Words of the user; ``files`` are the parts of a message for pictures and files.

    One that is too large for a message is sent before to ``/files``, and has the
    ``place`` of that answer as its path.
    """

    text: str = ""
    files: list[dict[str, Any]] = Field(default_factory=list)


class InvitationBody(BaseModel):
    """Where the agent reaches this server; by default where the request came to.

    ``chosen`` says that the user named ``at`` for this agent.
    """

    at: str = ""
    chosen: bool = False


class ReadBody(BaseModel):
    """The last entry of the timeline that was on the screen."""

    seq: int


async def get_symbionts(
    conn_info: HTTPConnection, user: User | None = Depends(get_optional_user)
) -> AccountManagers:
    """Dependency: the Symbionts of the caller's account."""
    refuse_anonymous(conn_info, user)
    return symbionts_of(conn_info, user)


def _links_of(conn: HTTPConnection, user: User | None) -> list[Link]:
    return LinkKeys().of_whole_kt(owned_ids(get_auth_config(conn), user))


async def symbiont_rows(conn: HTTPConnection, user: User | None) -> dict[str, Any]:
    """Those with a key, those that left, and the invitations still open."""
    symbionts = await get_symbionts(conn, user)
    links = await asyncio.to_thread(_links_of, conn, user)
    return {
        "symbionts": await symbionts.ask("list"),
        "invitations": [
            {"guest_id": link.guest_id, "expires_at": link.expires_at}
            for link in links
            if link.is_invitation
        ],
    }


@router.get("")
async def list_symbionts(
    request: Request, user: User | None = Depends(get_optional_user)
) -> dict[str, Any]:
    return await symbiont_rows(request, user)


@router.post("/invitations")
async def invite_symbiont(
    request: Request,
    body: InvitationBody | None = None,
    symbionts: AccountManagers = Depends(get_symbionts),
    user: User | None = Depends(get_optional_user),
) -> dict[str, Any]:
    """Create a one-time code, shown only in this answer; ``text`` is for the agent."""
    body = body or InvitationBody()
    code, link = await asyncio.to_thread(
        lambda: LinkKeys().invite(privileged=True, user_id=user.id if user else None)
    )
    return {
        "code": code,
        **for_the_agent(request, code, body.at, body.chosen),
        "guest_id": link.guest_id,
        "expires_at": link.expires_at,
        "whole_kt": True,
    }


@router.delete("/{symbiont_id}")
async def end_symbiont(
    symbiont_id: str,
    request: Request,
    symbionts: AccountManagers = Depends(get_symbionts),
    user: User | None = Depends(get_optional_user),
) -> dict[str, Any]:
    """Take back an invitation or a key; its timeline is kept.

    One that is gone already is removed too.
    """
    links = await asyncio.to_thread(_links_of, request, user)
    has_key = symbiont_id in {link.guest_id for link in links}
    if has_key:
        await asyncio.to_thread(LinkKeys().forget, symbiont_id)
    seated = await symbionts.ask("dismiss", symbiont_id=symbiont_id)
    if not seated and not has_key:
        if not await asyncio.to_thread(LinkKeys().is_gone, symbiont_id):
            raise NotFoundError("That Symbiont does not manage this KT.")
    return {"removed": symbiont_id}


@router.delete("/{symbiont_id}/record")
async def forget_symbiont(
    symbiont_id: str, symbionts: AccountManagers = Depends(get_symbionts)
) -> dict[str, Any]:
    """Delete the timeline and the list of one that has left."""
    await symbionts.ask("forget", symbiont_id=symbiont_id)
    return {"forgotten": symbiont_id}


@router.get("/{symbiont_id}/timeline")
async def symbiont_timeline(
    symbiont_id: str,
    limit: int = Query(50, ge=1, le=500),
    before: int | None = None,
    symbionts: AccountManagers = Depends(get_symbionts),
) -> dict[str, Any]:
    return await symbionts.ask(
        "timeline", symbiont_id=symbiont_id, limit=limit, before=before
    )


@router.get("/{symbiont_id}/work")
async def symbiont_work(
    symbiont_id: str, symbionts: AccountManagers = Depends(get_symbionts)
) -> list[dict[str, Any]]:
    return await symbionts.ask("work", symbiont_id=symbiont_id)


@router.post("/{symbiont_id}/messages")
async def write_to_symbiont(
    symbiont_id: str, body: SayBody, symbionts: AccountManagers = Depends(get_symbionts)
) -> dict[str, Any]:
    """Words of the user; they wake it if it waits, else it reads them later."""
    return await symbionts.ask(
        "user_says", symbiont_id=symbiont_id, text=body.text, files=body.files
    )


@router.post("/{symbiont_id}/files")
async def bring_file(
    symbiont_id: str,
    name: str,
    request: Request,
    symbionts: AccountManagers = Depends(get_symbionts),
) -> dict[str, Any]:
    """Save the request body, the bytes of one file, for the next message."""
    room = await symbionts.ask("room_for", symbiont_id=symbiont_id, name=name)
    saved = await upload_file(room["path"], request.stream())
    return {"place": room["place"], "size": saved["size"]}


@router.post("/{symbiont_id}/questions/{question}")
async def answer_symbiont(
    symbiont_id: str,
    question: str,
    body: AnswerBody,
    symbionts: AccountManagers = Depends(get_symbionts),
) -> dict[str, Any]:
    """The answer of the user to one version of a question it put."""
    return await symbionts.ask(
        "user_answers",
        symbiont_id=symbiont_id,
        question=question,
        action=body.action,
        values=body.values,
    )


@router.get("/{symbiont_id}/files/{path:path}")
async def symbiont_file(
    symbiont_id: str,
    path: str,
    request: Request,
    symbionts: AccountManagers = Depends(get_symbionts),
):
    """The copy of a file it showed with a question, or was given."""
    found = await symbionts.ask("shown_file", symbiont_id=symbiont_id, path=path)
    source = await asyncio.to_thread(file_here, Path(found))
    return file_answer(source, request.headers)


@router.post("/{symbiont_id}/read")
async def timeline_read(
    symbiont_id: str,
    body: ReadBody,
    symbionts: AccountManagers = Depends(get_symbionts),
) -> dict[str, Any]:
    return await symbionts.ask("user_read", symbiont_id=symbiont_id, seq=body.seq)
