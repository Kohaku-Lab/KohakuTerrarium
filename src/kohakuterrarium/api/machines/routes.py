"""``/api/lab/joining``, the switch "Let other machines join", and ``/api/lab/joined``,
this computer as a machine of other KohakuTerrariums, whose creatures then work here."""

import asyncio
from collections.abc import Iterator
from contextlib import contextmanager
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
from kohakuterrarium.errors import KTError, error_text
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.platform.mobile_sandbox import is_mobile_profile

make_joining = deferred("kohakuterrarium.machines.joined.joining:JoiningOthers")

router = Router()
joined_router = Router(dependencies=[Depends(verify_admin_token)])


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


def joined_hosts(request: Request) -> Any:
    """Dependency: the hosts this computer joined; 404 in the app of a phone, which
    works for a computer in a way of its own."""
    if is_mobile_profile():
        raise HTTPException(404, "a phone joins in the settings of its app")
    state = request.app.state
    if getattr(state, "joining_others", None) is None:
        state.joining_others = make_joining()
    return state.joining_others


class JoinRequest(BaseModel):
    address: str = Field(max_length=300)
    code: str = Field(max_length=40, repr=False)
    name: str = Field(default="", max_length=64)


class AddressRequest(BaseModel):
    address: str = Field(max_length=300)


class AtLoginRequest(BaseModel):
    on: bool


@contextmanager
def _telling() -> Iterator[None]:
    """Answers a ``JoinError``, the one of KT's errors that joining raises."""
    try:
        yield
    except KTError as exc:
        status = 404 if exc.reason == "not_joined" else 409
        detail = {"error": exc.reason, "message": str(exc), "detail": exc.detail}
        raise HTTPException(status, detail) from exc


@joined_router.get("")
async def read_joined(joined: Any = Depends(joined_hosts)) -> dict[str, Any]:
    """The hosts this computer joined and how each stands, and the number to compare
    while one is asked."""
    return await joined.overview()


@joined_router.post("")
async def join(
    body: JoinRequest, joined: Any = Depends(joined_hosts)
) -> dict[str, Any]:
    """Bring a code to a host; it starts here once somebody there allows it."""
    with _telling():
        await joined.ask(body.address, body.code, body.name)
    return await joined.overview()


@joined_router.delete("/asking")
async def give_up(joined: Any = Depends(joined_hosts)) -> dict[str, Any]:
    """Wait for the answer of a host no more."""
    await joined.give_up()
    return await joined.overview()


@joined_router.put("/{pairing}/address")
async def move(
    pairing: str, body: AddressRequest, joined: Any = Depends(joined_hosts)
) -> dict[str, Any]:
    """Look for a host at its new address, once it proved there that it is the same."""
    with _telling():
        await joined.move(pairing, body.address)
    return await joined.overview()


@joined_router.post("/{pairing}/again")
async def join_again(
    pairing: str, joined: Any = Depends(joined_hosts)
) -> dict[str, Any]:
    """Come back after the user of the host disconnected this computer, or after the
    worker ended here."""
    with _telling():
        await joined.join_again(pairing)
    return await joined.overview()


@joined_router.put("/{pairing}/at-login")
async def switch_login(
    pairing: str, body: AtLoginRequest, joined: Any = Depends(joined_hosts)
) -> dict[str, Any]:
    """Whether this computer joins again whenever its user logs in."""
    with _telling():
        await joined.switch_login(pairing, body.on)
    return await joined.overview()


@joined_router.delete("/{pairing}")
async def leave(pairing: str, joined: Any = Depends(joined_hosts)) -> dict[str, Any]:
    """End the work for a host; without ``told`` its user has to remove the computer."""
    with _telling():
        is_told = await joined.leave(pairing)
    return {**await joined.overview(), "told": is_told}


__all__ = ["joined_router", "router"]
