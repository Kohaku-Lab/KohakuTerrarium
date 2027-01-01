"""The audit page: what is open here, and the buttons that close one thing.

It belongs to whoever runs the host. The creatures it shows are the caller's own
and all of the connected machines.
"""

import asyncio
from datetime import datetime
from typing import Any

from fastapi import Depends, Request
from pydantic import BaseModel
from starlette.datastructures import State

from kohakuterrarium.api.auth.accounts.models import User
from kohakuterrarium.api.auth.accounts.users import list_users
from kohakuterrarium.api.auth.config import AuthConfig
from kohakuterrarium.api.auth.db import connection
from kohakuterrarium.api.auth.dependencies import get_auth_config, verify_admin_token
from kohakuterrarium.api.auth.unsaved_logins import unsaved_logins
from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.machines.joining import Joining
from kohakuterrarium.api.remote_access.manager import RemoteAccess
from kohakuterrarium.api.remote_access.pairing.devices import UNUSED_DAYS
from kohakuterrarium.api.remote_access.ways.home import PLACE as HOME
from kohakuterrarium.api.routing import Router
from kohakuterrarium.laboratory._internal.host import HostEngine
from kohakuterrarium.studio.audit.finding import (
    CHOSEN,
    NOTE,
    OTHERS,
    OWNER,
    Finding,
    unread_findings,
)
from kohakuterrarium.terrarium.service.service import TerrariumService
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.network.host_api import is_loopback

on_node = deferred("kohakuterrarium.studio.audit.report:on_node")
report = deferred("kohakuterrarium.studio.audit.report:report")

router = Router(dependencies=[Depends(verify_admin_token)])


class NodeBody(BaseModel):
    """The machine that is meant; empty for this one."""

    node: str = ""


class ForgetBody(NodeBody):
    """A tool that the session of ``creature`` always allows."""

    creature: str
    tool: str


def login_findings(
    config: AuthConfig, bound_host: str, is_app: bool = False
) -> list[Finding]:
    """What a server bound to ``bound_host`` leaves open to other people."""
    if config.unread:
        known = "unknown" if config.only_here else "kept"
        found = [Finding(f"settings.login_{known}", OWNER, {"fault": config.unread})]
    else:
        found = []
    if config.only_here:
        return found
    if not is_loopback(bound_host) and not config.guards_every_request:
        values = {"address": bound_host or "0.0.0.0"}
        found.append(Finding("reach.no_login", OTHERS, values, fix="login"))
    if is_app and not config.guards_every_request:
        for name in config.app_names:
            found.append(Finding("reach.let_in", CHOSEN, {"name": name}, fix="remote"))
    elif not config.refuse_public_without_login and not config.guards_every_request:
        found.append(Finding("reach.public_allowed", CHOSEN, fix="remote"))
    asks_accounts = config.multi_user == "required"
    if config.host_token_enabled and config.loopback_bypass and not asks_accounts:
        found.append(Finding("reach.token_local", CHOSEN))
    if config.multi_user_enabled and config.registration == "open":
        found.append(Finding("accounts.open_registration", OTHERS, fix="invite_only"))
    return found


def users_of(config: AuthConfig) -> list[User]:
    """Every account, none on a server without them. Blocks."""
    if not config.multi_user_enabled:
        return []
    with connection() as conn:
        return list_users(conn)


def unsaved_findings(config: AuthConfig) -> list[Finding]:
    """How many logins could not be saved, once there was another try. Blocks."""
    if not config.multi_user_enabled:
        return []
    with connection() as conn:
        waiting = unsaved_logins(conn)
        waiting.save(conn)
        count = len(waiting)
    if not count:
        return []
    return [Finding("accounts.unsaved_logins", OWNER, {"count": str(count)})]


def account_findings(users: list[User]) -> list[Finding]:
    """The accounts besides the administrators' that may do everything."""
    full = [u for u in users if u.is_active and u.role != "admin" and not u.limited]
    if not full:
        return []
    return [Finding("accounts.full", OTHERS, {"count": str(len(full))}, fix="accounts")]


def _open(side: dict[str, Any]) -> list[dict[str, Any]]:
    return [one for one in side["openings"] if one["address"]]


def remote_findings(overview: dict[str, Any]) -> list[Finding]:
    """What is open for devices, agents and machines, the website that was refused last, and unused
    devices, from an overview of :class:`RemoteAccess`."""
    devices = overview["devices"]
    found = []
    for one in _open(overview):
        at_home = one["way"] == HOME
        place = HOME if at_home else one["address"]
        paired = sum(place in device["places"] for device in devices)
        values = {"address": one["address"], "devices": str(paired)}
        kind = "reach.home" if at_home else "reach.tunnel"
        found.append(Finding(kind, OWNER, values, fix="remote"))
    agents = overview["agents"]
    for one in _open(agents):
        count = sum(one["way"] == agent["way"] for agent in agents["agents"])
        values = {"address": one["address"], "agents": str(count)}
        found.append(Finding("reach.agents", OWNER, values, fix="remote"))
    machines = overview["machines"]
    for one in _open(machines):
        count = str(len(machines["machines"]))
        values = {"address": one["address"], "machines": count}
        found.append(Finding("reach.machines_afar", OWNER, values, fix="machines"))
    refused = overview["pages"]["refused"]
    if refused:
        values = {"page": refused["name"], "count": str(refused["count"])}
        found.append(Finding("reach.page_refused", NOTE, values, fix="remote"))
    unused = tuple(
        {
            "label": device["page"] or device["name"],
            "detail": datetime.fromtimestamp(device["used_at"]).date().isoformat(),
            "device": device["id"],
        }
        for device in devices
        if device["unused"]
    )
    if unused:
        values = {"days": str(UNUSED_DAYS)}
        found.append(
            Finding("devices.unused", OWNER, values, unused, fix="remove_device")
        )
    return found


def machine_findings(laboratory: HostEngine | None) -> list[Finding]:
    """The connected machines whose messages others on the network can read."""
    names = laboratory.unencrypted_clients() if laboratory is not None else []
    if not names:
        return []
    items = tuple({"label": name} for name in names)
    return [Finding("lab.unencrypted", OTHERS, items=items, fix="lab_guide")]


def joining_findings(joining: Joining | None) -> list[Finding]:
    """The address other machines can join at, unless only this computer reaches it."""
    if joining is None or not joining.reaches_out:
        return []
    creatures = str(joining.overview()["creatures"])
    values = {"address": joining.address or "", "creatures": creatures}
    fix = "machines" if joining.given else "machines_off"
    return [Finding("reach.machines", OWNER, values, fix=fix)]


@router.get("")
async def read_audit(
    request: Request,
    config: AuthConfig = Depends(get_auth_config),
    service: TerrariumService = Depends(get_service),
) -> dict[str, Any]:
    """Every finding, those that other people can use first."""
    if config.only_here:
        await request.app.state.only_here.holds()
        config = request.app.state.auth_config
    return await audit_of(request.app.state, config, service)


async def audit_of(
    state: State, config: AuthConfig, service: TerrariumService
) -> dict[str, Any]:
    """The findings of the server with ``state``, and the machines that did not answer."""
    bound = getattr(state, "bound_host", "127.0.0.1")
    remote: RemoteAccess = state.remote_access
    reach = [
        *login_findings(config, bound, remote.public.is_app),
        *unread_findings(state.unread_settings),
        *await asyncio.to_thread(unsaved_findings, config),
        *account_findings(await asyncio.to_thread(users_of, config)),
        *machine_findings(getattr(service, "host", None)),
        *joining_findings(state.joining),
        *remote_findings(remote.overview()),
    ]
    logins = [{**f.as_dict(), "node": ""} for f in reach]
    found = await report(service)
    return {**found, "findings": [*logins, *found["findings"]]}


@router.post("/ask")
async def ask_first(
    body: NodeBody, service: TerrariumService = Depends(get_service)
) -> dict[str, bool]:
    """Have new sessions ask before creatures change something."""
    await on_node(service, body.node, "audit.ask")
    return {"changed": True}


@router.post("/forget")
async def forget(
    body: ForgetBody, service: TerrariumService = Depends(get_service)
) -> dict[str, bool]:
    """Ask about a tool again that its session always allows."""
    args = {"creature_id": body.creature, "tool": body.tool}
    return {"changed": await on_node(service, body.node, "audit.forget", args)}
