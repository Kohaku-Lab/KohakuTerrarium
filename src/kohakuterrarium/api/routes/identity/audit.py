"""The audit page: what is open here, and the buttons that close one thing.

It belongs to whoever runs the host. The creatures it shows are the caller's own
and all of the connected machines.
"""

from typing import Any

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel

from kohakuterrarium.api.auth.config import AuthConfig
from kohakuterrarium.api.auth.dependencies import get_auth_config, verify_admin_token
from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.remote_access.manager import RemoteAccess
from kohakuterrarium.studio.audit.finding import OTHERS, OWNER, Finding
from kohakuterrarium.studio.audit.report import on_node, report
from kohakuterrarium.terrarium.service.service import TerrariumService
from kohakuterrarium.utils.host_api import is_loopback

router = APIRouter(dependencies=[Depends(verify_admin_token)])


class NodeBody(BaseModel):
    """The machine that is meant; empty for this one."""

    node: str = ""


class ForgetBody(NodeBody):
    """A tool that the session of ``creature`` always allows."""

    creature: str
    tool: str


def login_findings(config: AuthConfig, bound_host: str) -> list[Finding]:
    """What a server bound to ``bound_host`` leaves open to other people."""
    found = []
    if not is_loopback(bound_host) and not config.guards_every_request:
        values = {"address": bound_host or "0.0.0.0"}
        found.append(Finding("reach.no_login", OTHERS, values, fix="guide"))
    if not config.refuse_public_without_login and not config.guards_every_request:
        found.append(Finding("reach.public_allowed", OTHERS, fix="remote"))
    if config.multi_user_enabled and config.registration == "open":
        found.append(Finding("accounts.open_registration", OTHERS, fix="invite_only"))
    return found


def tunnel_findings(remote: RemoteAccess) -> list[Finding]:
    """The open tunnel. Paired devices are counted; only their own list names them."""
    status = remote.status()
    if not status["address"]:
        return []
    values = {"address": status["address"], "devices": str(len(status["devices"]))}
    return [Finding("reach.tunnel", OWNER, values, fix="remote")]


@router.get("")
async def read_audit(
    request: Request,
    config: AuthConfig = Depends(get_auth_config),
    service: TerrariumService = Depends(get_service),
) -> dict[str, Any]:
    """Every finding, those that other people can use first."""
    bound = getattr(request.app.state, "bound_host", "127.0.0.1")
    reach = [
        *login_findings(config, bound),
        *tunnel_findings(request.app.state.remote_access),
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
