"""What only the server knows of the settings, for the managers in the nodes.

Plain data without any key, token, password or pairing code: of those it says at
most whether one is set.
"""

from typing import Any

from kohakuterrarium.api.auth.config import AuthConfig
from kohakuterrarium.api.auth.db import connection
from kohakuterrarium.api.auth.models import User
from kohakuterrarium.api.auth.users import list_users
from kohakuterrarium.api.deps import has_accounts
from kohakuterrarium.api.remote_access.manager import RemoteAccess
from kohakuterrarium.api.routes.identity.audit import (
    account_findings,
    login_findings,
    machine_findings,
    remote_findings,
)
from kohakuterrarium.terrarium.multi_node.record import record_of
from kohakuterrarium.utils.host_api import own_port


def server_facts(app: Any, user: User | None, service: Any) -> dict[str, Any]:
    """The facts for one account; blocks.

    ``runs_host`` says whether it sees the settings of the whole KT; without that,
    only what concerns the account itself is in it.
    """
    state = app.state
    config = getattr(state, "auth_config", None) or AuthConfig()
    accounts = has_accounts(state)
    runs_host = not accounts or (user is not None and user.role == "admin")
    facts: dict[str, Any] = {
        "runs_host": runs_host,
        "accounts": {"on": accounts, "name": user.username if user else ""},
        "machines": _machines(state, service),
    }
    if not runs_host:
        return facts
    bound = getattr(state, "bound_host", "")
    facts["address"] = _address(bound, own_port())
    facts["accounts"] |= {
        "mode": config.multi_user,
        "registration": config.registration,
        "count": _count_users() if accounts else 0,
        "host_token": config.host_token_enabled,
        "admin_token": config.admin_token_enabled,
    }
    findings = [
        *login_findings(config, bound or "127.0.0.1"),
        *account_findings(config),
        *machine_findings(getattr(service, "host", None)),
    ]
    remote = getattr(state, "remote_access", None)
    if remote is not None:
        facts["remote"] = _remote(remote)
        findings += remote_findings(remote)
    facts["logins"] = [finding.as_dict() for finding in findings]
    return facts


def _address(host: str, port: int | None) -> str:
    return f"http://{host}:{port}" if host and port else ""


def _count_users() -> int:
    with connection() as conn:
        return sum(user.is_active for user in list_users(conn))


def _remote(remote: RemoteAccess) -> dict[str, Any]:
    status = remote.status()
    return {
        "state": status["state"],
        "way": status["way"],
        "address": status["address"],
        "devices": [device["page"] or device["name"] for device in status["devices"]],
        "public": status["public"]["allowed"],
    }


def _machines(state: Any, service: Any) -> dict[str, Any]:
    if getattr(state, "lab_mode", "") != "lab-host":
        return {"takes": False, "connected": [], "away": []}
    host = service.host
    readable = host.unencrypted_clients()
    names = sorted(host.alive_clients())
    connected = [
        {
            "name": name,
            "version": host.client_versions(name)[1],
            "private": name not in readable,
        }
        for name in names
    ]
    away = [one["node_id"] for one in record_of(service).absent_workers()]
    return {
        "takes": True,
        "connected": connected,
        "away": [name for name in away if name not in names],
    }


__all__ = ["server_facts"]
