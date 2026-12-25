"""The switch "Let other machines join", for whoever runs this KohakuTerrarium."""

import asyncio
from typing import Any

from fastapi import Depends, HTTPException, Request
from pydantic import BaseModel, Field

from kohakuterrarium.api.auth.accounts.models import User
from kohakuterrarium.api.auth.dependencies import (
    get_optional_user,
    require_operator,
    verify_admin_token,
)
from kohakuterrarium.api.auth.nodes.worker_tokens import WorkerTokens
from kohakuterrarium.api.machines.choice import Place
from kohakuterrarium.api.machines.joining import Joining, JoiningError
from kohakuterrarium.api.routing import Router
from kohakuterrarium.errors import error_text

router = Router()


def the_switch(request: Request) -> Joining:
    """Dependency: the switch of this server."""
    return request.app.state.joining


class Change(BaseModel):
    """What to change; a value that is left out stays as it is."""

    on: bool | None = None
    place: Place | None = None
    port: int | None = Field(default=None, ge=1, le=65535)
    address: str | None = Field(default=None, max_length=300)


def _refused(exc: JoiningError) -> HTTPException:
    messages = {
        "given_at_start": "this server was started with --mode lab-host",
        "address_wrong": "not an IP address, a name, or a ws:// or wss:// address",
        "closed": "no other machine may join now",
    }
    detail = {"error": exc.reason, "message": messages.get(exc.reason, exc.reason)}
    return HTTPException(409, detail)


@router.get("", dependencies=[Depends(require_operator)])
async def read_switch(joining: Joining = Depends(the_switch)) -> dict[str, Any]:
    """Whether other machines may join, where, what is in the way, and who is here."""
    return joining.overview()


@router.put("", dependencies=[Depends(verify_admin_token)])
async def change_switch(
    body: Change, joining: Joining = Depends(the_switch)
) -> dict[str, Any]:
    """Open, close or move the address for other machines; it holds at once.

    An address that cannot be opened now is answered too: ``state`` is ``waiting`` and
    ``reason`` says why. Sessions are not touched.
    """
    values = body.model_dump(exclude_none=True)
    if "address" in values:
        values["address"] = values["address"].strip().rstrip("/")
    try:
        await joining.change(**values)
    except JoiningError as exc:
        raise _refused(exc) from exc
    return joining.overview()


@router.get("/token", dependencies=[Depends(verify_admin_token)])
async def read_token(
    request: Request,
    account: int | None = None,
    joining: Joining = Depends(the_switch),
    user: User | None = Depends(get_optional_user),
) -> dict[str, str]:
    """The token machines of the caller, or of ``account``, join with."""
    if joining.state == "closed":
        raise _refused(JoiningError("closed"))
    tokens = WorkerTokens(request.app.state)
    owner = account if account is not None else getattr(user, "id", None)
    try:
        return {"token": await asyncio.to_thread(tokens.present, owner)}
    except LookupError as exc:
        raise HTTPException(404, error_text(exc)) from exc


__all__ = ["router"]
