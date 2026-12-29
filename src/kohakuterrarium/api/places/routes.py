"""``/api/places``: where creatures work, as the page, the phone and the terminal show it.

``node`` names a connected machine whose creature works there; without it the server's
own way to the place is used.
"""

import asyncio
from collections.abc import Callable
from functools import partial
from typing import Any
from urllib.parse import urlsplit

from fastapi import Depends, HTTPException, Request
from pydantic import BaseModel, Field

from kohakuterrarium.api.auth.accounts.models import User
from kohakuterrarium.api.auth.dependencies import get_optional_user, is_operator
from kohakuterrarium.api.auth.host_paths import HostPaths, get_host_paths
from kohakuterrarium.api.caller.work_folders import WorkFolders, get_work_folders
from kohakuterrarium.api.deps import (
    get_service,
    get_service_factory,
    service_for_account,
)
from kohakuterrarium.api.remote_access.pages.link import web_origin
from kohakuterrarium.api.routes.sessions_v2._helpers import machine_of
from kohakuterrarium.api.routing import Router
from kohakuterrarium.hypha.calling.desk import CODE_S, CallDesk
from kohakuterrarium.hypha.errors import PlaceTextError
from kohakuterrarium.hypha.place import CONTAINER, IMAGE, Place
from kohakuterrarium.hypha.saved import SavedPlaces, open_to_accounts
from kohakuterrarium.terrarium.multi_node.service import HOST_NODE
from kohakuterrarium.terrarium.service.service import TerrariumService
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.network.host_api import is_loopback
from kohakuterrarium.utils.network.lan_address import lan_address

line_for = deferred("kohakuterrarium.hypha.calling.script:line_for")

router = Router()


class PlaceBody(BaseModel):
    """A place to save; ``for_accounts`` opens it to accounts with limits."""

    text: str = Field(max_length=500)
    name: str = Field(max_length=200)
    for_accounts: bool = False
    made_here: bool = False


class PlaceText(BaseModel):
    """A place by its text or saved name."""

    text: str = Field(max_length=500)
    node: str = HOST_NODE
    key: str = ""


class NewContainer(BaseModel):
    """An image to make a container of; empty for the one KT chooses."""

    image: str = Field(default="", max_length=300)
    node: str = HOST_NODE


class CallBody(BaseModel):
    """What the machine that calls will be named, empty for its own name; and an address
    of this server that KT does not know of, such as that of a proxy before it."""

    name: str = Field(default="", max_length=40)
    address: str = Field(default="", max_length=300)


def _not_limited(paths: HostPaths = Depends(get_host_paths)) -> None:
    if paths.limited:
        raise HTTPException(403, "Your account may not change the places")


def place_for(text: str, paths: HostPaths) -> Place:
    """The place ``text`` names for a caller; 400 for none, 403 for a closed one
    (blocking)."""
    try:
        place = SavedPlaces().find(text)
    except PlaceTextError as error:
        raise HTTPException(400, str(error)) from error
    if paths.limited and not open_to_accounts(place):
        raise HTTPException(403, f"Your account may not work at {place.label}")
    return place


async def found_place(text: str, paths: HostPaths) -> Place:
    """:func:`place_for` on the event loop."""
    return await asyncio.to_thread(place_for, text, paths)


async def chosen_place(text: str | None, paths: HostPaths) -> str | None:
    """The place of a start as a worker understands it too; None when none is named and
    empty for the computer the creature lives on."""
    return (await found_place(text, paths)).written if text else text


@router.get("")
async def list_places(
    paths: HostPaths = Depends(get_host_paths),
    operator: bool = Depends(is_operator),
    service: TerrariumService = Depends(get_service),
) -> dict[str, Any]:
    """The saved places, the machines that call, and the image of a new container."""
    saved = [one.to_dict() for one in await asyncio.to_thread(SavedPlaces().all)]
    if paths.limited:
        saved = [one for one in saved if one["for_accounts"]]
    calling = [] if paths.limited else await _ask(service, "callers", HOST_NODE)
    return {
        "places": saved,
        "callers": calling,
        "image": IMAGE,
        "may_change": not paths.limited,
        "may_open": operator,
    }


@router.get("/at", dependencies=[Depends(_not_limited)])
async def who_works_at(
    name: str, service: TerrariumService = Depends(get_service)
) -> dict[str, Any]:
    """The names of the creatures that work at the saved place ``name`` now."""
    place = (await asyncio.to_thread(SavedPlaces().by_name)).get(name)
    there = []
    for one in await service.list_creatures():
        if place is None or not one.works_at or one.works_at["base"] != place.base:
            continue
        # A container of the same name on another machine is another one.
        if (
            place.kind != CONTAINER
            or await machine_of(service, one.creature_id) == HOST_NODE
        ):
            there.append(one.name)
    return {"creatures": there}


@router.post("", dependencies=[Depends(_not_limited)])
async def save_place(
    body: PlaceBody,
    was: str = "",
    operator: bool = Depends(is_operator),
    service: TerrariumService = Depends(get_service),
) -> dict[str, Any]:
    """Save a place under a name; ``was`` is the name of the entry to change."""
    facts = {"made_here": body.made_here, "for_accounts": body.for_accounts}
    account = await _ask(service, "account", HOST_NODE)
    if body.for_accounts and not operator:
        raise HTTPException(403, "Only an administrator opens a place to accounts")
    try:
        saved = await asyncio.to_thread(
            lambda: SavedPlaces().save(
                body.text, body.name, was=was, account=account, **facts
            )
        )
    except PlaceTextError as error:
        raise HTTPException(400, str(error)) from error
    return saved.to_dict()


@router.delete("/{name}", dependencies=[Depends(_not_limited)])
async def remove_place(
    name: str,
    clean: bool = False,
    service: TerrariumService = Depends(get_service),
) -> dict[str, Any]:
    """Take a place off the list. ``clean`` first removes what KT put there; a container
    that KT made goes as a whole."""
    saved = {one.place.name: one for one in await asyncio.to_thread(SavedPlaces().all)}
    if clean and (one := saved.get(name)) is not None:
        asked = {"text": one.place.text, "container": one.made_here}
        await service.node_call("places.clean", asked, node=HOST_NODE)
    return (await asyncio.to_thread(SavedPlaces().remove, name)).to_dict()


async def _ask(service: TerrariumService, do: str, node: str, **given: Any) -> Any:
    try:
        return await service.node_call(f"places.{do}", given, node=node)
    except KeyError as error:
        raise HTTPException(404, f"Unknown machine: {node}") from error


def _named(place: Place, told: dict[str, Any]) -> dict[str, Any]:
    return {**told, "place": {"base": place.base, "label": place.label}}


@router.post("/check")
async def check_place(
    body: PlaceText,
    service: TerrariumService = Depends(get_service),
    paths: HostPaths = Depends(get_host_paths),
) -> dict[str, Any]:
    """Whether a place answers: ``ok`` with ``about`` and ``ms``, or the ``reason``."""
    place = await found_place(body.text, paths)
    return _named(place, await _ask(service, "check", body.node, text=place.written))


@router.post("/know-host", dependencies=[Depends(_not_limited)])
async def know_host(
    body: PlaceText,
    service: TerrariumService = Depends(get_service),
    paths: HostPaths = Depends(get_host_paths),
) -> dict[str, Any]:
    """Accept the key of a server, as :func:`check_place` told it."""
    place = await found_place(body.text, paths)
    given = {"text": place.text, "key": body.key}
    return _named(place, await _ask(service, "know_host", body.node, **given))


@router.get("/containers", dependencies=[Depends(_not_limited)])
async def list_containers(
    node: str = HOST_NODE, service: TerrariumService = Depends(get_service)
) -> dict[str, Any]:
    """The containers there, or why there are none to show."""
    return await _ask(service, "containers", node)


@router.post("/containers", dependencies=[Depends(_not_limited)])
async def make_container(
    body: NewContainer, service: TerrariumService = Depends(get_service)
) -> dict[str, Any]:
    """Make a container to work in; a job whose result has its ``text``."""
    asked = {"image": body.image}
    return await service.start_job("places.new_container", asked, node=body.node)


@router.get("/package-tools")
async def package_tools(
    config_path: str,
    node: str = HOST_NODE,
    service: TerrariumService = Depends(get_service),
    work: WorkFolders = Depends(get_work_folders),
) -> dict[str, Any]:
    """The tools of a creature that only the switch for packages lets go on."""
    await work.check_config(config_path, service=service, node=node)
    found = await _ask(service, "package_tools", node, config_path=config_path)
    return {"tools": found}


def _addresses(request: Request, typed: str) -> list[dict[str, str]]:
    """Where a machine can reach this server now: the address the user ``typed``, the one
    opened for other devices, the one the page is open at, and that in the home network
    when the server listens there."""
    found: dict[str, str] = {}
    if typed:
        if (own := web_origin(typed)) is None:
            raise HTTPException(400, "This is no web address")
        found[own] = "typed"
    for opening in request.app.state.remote_access.open_for_devices():
        found.setdefault(opening.origin, "opened")
    page = web_origin(request.headers.get("origin", "")) or ""
    if page and not is_loopback(urlsplit(page).hostname or ""):
        found.setdefault(page, "page")
    bound = getattr(request.app.state, "bound_host", "127.0.0.1")
    if not is_loopback(bound):
        host = lan_address() if bound in ("0.0.0.0", "::", "") else bound
        port = (request.scope.get("server") or ("", 80))[1]
        if host:
            name = f"[{host}]" if ":" in host else host
            found.setdefault(f"http://{name}:{port}", "network")
    return [{"kind": kind, "address": address} for address, kind in found.items()]


@router.post("/calls", dependencies=[Depends(_not_limited)])
async def new_call(
    body: CallBody,
    request: Request,
    service: Callable[[], TerrariumService] = Depends(get_service_factory),
    user: User | None = Depends(get_optional_user),
) -> dict[str, Any]:
    """The line to paste into a terminal of another computer, for each address; without
    an address ``lines`` is empty and the user opens one first."""
    service()
    desk: CallDesk = request.app.state.call_desk
    owner, lines = user.id if user else None, []
    # Asked anew at each call: the account may have changed or be gone by then.
    now = partial(service_for_account, request.app.state, owner)
    for one in await asyncio.to_thread(_addresses, request, body.address):
        code = desk.new_code(one["address"], now, body.name, owner)
        lines.append(
            {
                **one,
                "code": code,
                "line": line_for(one["address"], code),
                "line_stay": line_for(one["address"], code, stay=True),
            }
        )
    return {"lines": lines, "seconds": int(CODE_S)}


@router.get("/calls/{code}", dependencies=[Depends(_not_limited)])
async def read_call(code: str, request: Request) -> dict[str, Any]:
    """Whether a machine used the code: ``waiting``, ``used`` with its ``name``, ``over``."""
    desk: CallDesk = request.app.state.call_desk
    entry = desk.read(code)
    return {"state": desk.state(code), "name": entry.name if entry else ""}


@router.delete("/callers/{name}", dependencies=[Depends(_not_limited)])
async def let_go(
    name: str,
    request: Request,
    service: TerrariumService = Depends(get_service),
    user: User | None = Depends(get_optional_user),
) -> dict[str, Any]:
    """Let a machine that calls go; it does not come back by itself."""
    desk: CallDesk = request.app.state.call_desk
    desk.forget(name, user.id if user else None)
    return {"callers": await _ask(service, "let_go", HOST_NODE, name=name)}


__all__ = ["chosen_place", "found_place", "place_for", "router"]
