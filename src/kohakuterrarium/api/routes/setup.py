"""Setup over HTTP: what a screen shows, connecting a model, the first creature.

Setup belongs to whoever runs the host. Without accounts that is everybody who
can open the server; with accounts it takes the admin role or the admin token.
Anybody else is told who has to act, and nothing about the host.
"""

import asyncio
import json
import secrets
from collections.abc import AsyncIterator
from pathlib import Path
from typing import TYPE_CHECKING

from fastapi import Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from starlette.requests import HTTPConnection

from kohakuterrarium.api.auth import verify_admin_token
from kohakuterrarium.api.auth.accounts.models import User
from kohakuterrarium.api.auth.accounts.users import count_admins
from kohakuterrarium.api.auth.config import AuthConfig
from kohakuterrarium.api.auth.db import connection
from kohakuterrarium.api.auth.dependencies import get_auth_config, get_optional_user
from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routes.catalog.install_flight import install_flight
from kohakuterrarium.api.routing import Router
from kohakuterrarium.errors import InvalidRequestError, NotFoundError
from kohakuterrarium.studio.node.sessions.here import ask_here
from kohakuterrarium.terrarium.service.service import TerrariumService
from kohakuterrarium.utils.async_utils import end_tasks
from kohakuterrarium.utils.deferred import deferred, deferred_module

if TYPE_CHECKING:
    from kohakuterrarium.studio.setup.connect.attempt import Attempt
    from kohakuterrarium.studio.setup.flow import SetupFlow

setup = deferred_module("kohakuterrarium.studio.setup.flow")
run = deferred_module("kohakuterrarium.studio.setup.tutorial.run")
ConnectRequest = deferred("kohakuterrarium.studio.setup.connect.request:ConnectRequest")
build_guest = deferred("kohakuterrarium.studio.setup.view:build_guest")

HEARTBEAT_SECONDS = 10

router = Router()
_owner = [Depends(verify_admin_token)]
_running: dict[str, "Attempt"] = {}


def is_connecting() -> bool:
    """Whether a model is being connected now, for which a package may come in."""
    return bool(_running)


class ConnectBody(BaseModel):
    """One choice of the user; ``key`` is used for the check and never returned."""

    kind: str
    provider: str = ""
    key: str = Field(default="", repr=False)
    base_url: str = ""
    model: str = ""
    api: str = ""
    same_computer: bool = False
    beside: bool = False
    signed_in: bool = False
    way: str = ""


class CodeBody(BaseModel):
    """The code a sign-in page showed, or the address at which it ended, for the attempt
    that waits for it."""

    attempt: str
    code: str = Field(repr=False)


class StartBody(BaseModel):
    """``ready`` for the creatures of kt-biome, ``own`` for a plain new one.

    Empty keeps the creature that setup connected.
    """

    choice: str = ""


class ApprovalsBody(BaseModel):
    """``ask`` before changes, or ``free``: never ask, running creatures too."""

    choice: str


class TutorialBody(BaseModel):
    """``start``, ``act``, ``done``, ``next``, ``leave`` or ``remove``.

    ``demo`` starts without a model; ``lesson`` is the one that is done.
    """

    action: str
    demo: bool = False
    lesson: str = ""


class SourceBody(BaseModel):
    """The other application whose login is meant."""

    source: str


def get_flow(conn: HTTPConnection) -> "SetupFlow":
    """The setup of this host; one per server."""
    state = conn.app.state
    if not isinstance(getattr(state, "setup_flow", None), setup.SetupFlow):
        state.setup_flow = setup.SetupFlow()
    return state.setup_flow


def guest_reason(
    conn: HTTPConnection, user: User | None = Depends(get_optional_user)
) -> str:
    """Why the caller may not set up this host; empty for one who may."""
    try:
        verify_admin_token(conn, user)
    except HTTPException:
        pass
    else:
        return ""
    config = get_auth_config(conn)
    if not config.admin_token_enabled:
        with connection() as accounts:
            if not count_admins(accounts):
                return "admin_first"
    if _must_sign_in(config, user):
        return "sign_in"
    if user is not None and user.role != "admin":
        return "not_ready"
    return "admin_token" if config.admin_token_enabled else "not_ready"


def _must_sign_in(config: AuthConfig, user: User | None) -> bool:
    return user is None and config.multi_user == "required"


@router.get("")
async def read_setup(
    lang: str = Query(default="en"),
    reason: str = Depends(guest_reason),
    flow: "SetupFlow" = Depends(get_flow),
):
    """What the setup screen shows to this caller."""
    if not reason:
        return await flow.view(lang)
    needed = reason == "admin_first"
    if reason in ("not_ready", "admin_token"):
        needed = not await asyncio.to_thread(flow.answers)
    return build_guest(reason, lang=lang, needed=needed)


@router.post("/detect", dependencies=_owner)
async def detect(
    lang: str = Query(default="en"), flow: "SetupFlow" = Depends(get_flow)
):
    """Look for logins, keys and servers on the host and return the view."""
    return await flow.view(lang, search=True)


@router.post("/connect", dependencies=_owner)
async def connect(
    body: ConnectBody,
    lang: str = Query(default="en"),
    flow: "SetupFlow" = Depends(get_flow),
):
    """Check one choice and save it once it answered, as lines of JSON.

    The first line names the attempt, ``ping`` keeps the connection open, and
    closing it cancels the attempt.
    """
    attempt = flow.connect(ConnectRequest(**body.model_dump()), lang)
    return StreamingResponse(
        _lines(attempt),
        media_type="application/x-ndjson",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )


async def _lines(attempt: "Attempt") -> AsyncIterator[str]:
    name = secrets.token_urlsafe(16)
    queue: asyncio.Queue[dict | None] = asyncio.Queue()

    async def run() -> None:
        try:
            async for event in attempt.events():
                queue.put_nowait(event)
        finally:
            queue.put_nowait(None)

    _running[name] = attempt
    task = asyncio.create_task(run())
    try:
        yield _line({"type": "attempt", "attempt": name})
        while True:
            try:
                event = await asyncio.wait_for(queue.get(), HEARTBEAT_SECONDS)
            except asyncio.TimeoutError:
                event = {"type": "ping"}
            if event is None:
                return
            yield _line(event)
    finally:
        _running.pop(name, None)
        await end_tasks(task)


def _line(event: dict) -> str:
    return json.dumps(event, ensure_ascii=False) + "\n"


@router.post("/code", dependencies=_owner)
async def paste_code(body: CodeBody):
    """Hand the pasted code to a waiting sign-in."""
    attempt = _running.get(body.attempt)
    if attempt is None:
        raise NotFoundError("This sign-in is no longer running")
    attempt.paste_code(body.code)
    return {"ok": True}


@router.post("/start", dependencies=_owner)
async def start(
    body: StartBody,
    lang: str = Query(default="en"),
    flow: "SetupFlow" = Depends(get_flow),
):
    """Prepare the first creature and its folder; the screen opens the session."""
    if body.choice:
        creature = await flow.choose_start(body.choice)
    else:
        creature = await flow.first_creature() or await flow.choose_start("ready")
    view = await flow.view(lang)
    folder = Path(view["defaults"]["folder"])
    await asyncio.to_thread(folder.mkdir, parents=True, exist_ok=True)
    message = view["texts"]["first_message"]["text"]
    return {"creature": creature, "folder": str(folder), "message": message}


@router.post("/approvals", dependencies=_owner)
async def approvals(
    body: ApprovalsBody,
    lang: str = Query(default="en"),
    flow: "SetupFlow" = Depends(get_flow),
):
    """Choose whether creatures ask before they change something; returns the choice."""
    flow.choose_approvals(body.choice)
    return (await flow.view(lang))["approvals"]


@router.get("/offers")
async def read_offers(
    lang: str = Query(default="en"),
    reason: str = Depends(guest_reason),
    user: User | None = Depends(get_optional_user),
    flow: "SetupFlow" = Depends(get_flow),
):
    """The recommended packages this caller was not told of yet; none for one who may
    not install them."""
    if reason:
        return {"offers": []}
    return {"offers": await flow.offers(lang, user_id=_id(user))}


@router.post("/offers/{package}", dependencies=_owner)
async def take_offer(
    package: str,
    lang: str = Query(default="en"),
    flow: "SetupFlow" = Depends(get_flow),
):
    """Install a recommended package; ``offer`` as it is then, or the ``problem``."""

    async def install() -> dict:
        return await flow.take(package, lang)

    return await install_flight.run(f"offer:{package}", package, install)


@router.delete("/offers/{package}", dependencies=_owner)
async def put_offer_away(
    package: str,
    user: User | None = Depends(get_optional_user),
    flow: "SetupFlow" = Depends(get_flow),
):
    """Do not mention a recommended package to this user again."""
    await asyncio.to_thread(flow.put_away, package, user_id=_id(user))
    return {"ok": True}


def _id(user: User | None) -> int | None:
    return user.id if user is not None else None


@router.get("/tutorial", dependencies=_owner)
async def read_tutorial(
    lang: str = Query(default="en"),
    service: TerrariumService = Depends(get_service),
):
    """The practice session and the lesson the user is in."""
    return await ask_here(service, "tutorial.view", lang=lang)


@router.post("/tutorial", dependencies=_owner)
async def tutorial(
    body: TutorialBody,
    lang: str = Query(default="en"),
    service: TerrariumService = Depends(get_service),
):
    """One step of the tutorial; returns the view, and in ``todo`` what the screen does."""
    todo = None
    match body.action:
        case "start":
            await ask_here(service, "tutorial.start", lang=lang, demo=body.demo)
        case "act":
            todo = await ask_here(service, "tutorial.act", lang=lang)
        case "done":
            await asyncio.to_thread(run.finish, body.lesson)
        case "next":
            await asyncio.to_thread(run.go_on)
        case "leave":
            await asyncio.to_thread(run.leave)
        case "remove":
            await ask_here(service, "tutorial.remove")
        case _:
            raise InvalidRequestError(f"Unknown action: {body.action}")
    view = await ask_here(service, "tutorial.view", lang=lang)
    return {**view, "todo": todo}


@router.post("/answered", dependencies=_owner)
def answered(flow: "SetupFlow" = Depends(get_flow)):
    """Remember that the first question was answered."""
    flow.first_answer()
    return {"ok": True}


@router.post("/dismiss", dependencies=_owner)
def dismiss(flow: "SetupFlow" = Depends(get_flow)):
    """Leave setup; it does not open by itself again."""
    flow.dismiss()
    return {"ok": True}


@router.post("/reopen", dependencies=_owner)
def reopen(flow: "SetupFlow" = Depends(get_flow)):
    """Offer setup again."""
    flow.reopen()
    return {"ok": True}


@router.post("/withdraw", dependencies=_owner)
def withdraw(body: SourceBody, flow: "SetupFlow" = Depends(get_flow)):
    """Stop using the login of another application."""
    flow.withdraw(body.source)
    return {"ok": True}


__all__ = ["router"]
