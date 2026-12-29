"""What only the server knows of the settings, for the managers in the nodes.

Plain data without any key, token, password or pairing code: of those it says at
most whether one is set.
"""

from typing import Any

from kohakuterrarium.api.auth.accounts.models import User
from kohakuterrarium.api.auth.config import AuthConfig
from kohakuterrarium.api.deps import has_accounts
from kohakuterrarium.api.machines.workers import has_workers
from kohakuterrarium.api.routes.identity.audit import (
    account_findings,
    joining_findings,
    login_findings,
    machine_findings,
    remote_findings,
    unsaved_findings,
    users_of,
)
from kohakuterrarium.terrarium.multi_node.record import record_of
from kohakuterrarium.utils.network.host_api import own_port


def server_facts(app: Any, user: User | None, service: Any) -> dict[str, Any]:
    """The facts for one account; blocks. Asked often, so it searches for nothing.

    ``runs_host`` says whether it sees the settings of the whole KT, ``changes_host``
    whether it changes them with its login alone; without the first,
    only what concerns the account itself is in it.
    """
    state = app.state
    config = getattr(state, "auth_config", None) or AuthConfig()
    accounts = has_accounts(state)
    runs_host = not accounts or (user is not None and user.role == "admin")
    facts: dict[str, Any] = {
        "runs_host": runs_host,
        # Without accounts the page asks everybody for the admin token, if there is one.
        "changes_host": runs_host and (accounts or not config.admin_token_enabled),
        "accounts": {"on": accounts, "name": user.username if user else ""},
        "machines": _machines(state, service),
    }
    if not runs_host:
        return facts
    bound = getattr(state, "bound_host", "")
    users = users_of(config)
    facts["address"] = _address(bound, own_port())
    facts["accounts"] |= {
        "mode": config.multi_user,
        "registration": config.registration,
        "count": sum(one.is_active for one in users) if accounts else 0,
        "host_token": config.host_token_enabled,
        "admin_token": config.admin_token_enabled,
    }
    joining = getattr(state, "joining", None)
    if joining is not None:
        facts["machines"]["switch"] = joining.overview()
    remote = getattr(state, "remote_access", None)
    is_app = remote is not None and remote.public.is_app
    findings = [
        *login_findings(config, bound or "127.0.0.1", is_app),
        *joining_findings(joining),
        *unsaved_findings(config),
        *account_findings(users),
        *machine_findings(getattr(service, "host", None)),
    ]
    remote = getattr(state, "remote_access", None)
    if remote is not None:
        overview = remote.overview()
        facts["remote"] = _remote(overview)
        findings += remote_findings(overview)
    facts["logins"] = [finding.as_dict() for finding in findings]
    return facts


def _address(host: str, port: int | None) -> str:
    return f"http://{host}:{port}" if host and port else ""


def _open(side: dict[str, Any]) -> list[dict[str, str]]:
    """Every address of a side of the switch, by its way."""
    return [
        {"way": one["way"], "address": one["address"]}
        for one in side["openings"]
        if one["address"]
    ]


def _remote(overview: dict[str, Any]) -> dict[str, Any]:
    agents = overview["agents"]
    return {
        "state": overview["state"],
        "way": overview["way"],
        "address": overview["address"],
        "open": _open(overview),
        "devices": [one["page"] or one["name"] for one in overview["devices"]],
        "public": overview["public"]["allowed"],
        "machines": {
            "state": overview["machines"]["state"],
            "address": overview["machines"]["address"],
            "open": _open(overview["machines"]),
            "names": [one["name"] for one in overview["machines"]["machines"]],
        },
        "agents": {
            "state": agents["state"],
            "way": agents["way"],
            "address": agents["address"],
            "open": _open(agents),
            "names": [one["name"] for one in agents["agents"]],
            "folders": [one["path"] for one in agents["folders"]],
        },
    }


def _machines(state: Any, service: Any) -> dict[str, Any]:
    if not has_workers(state, service):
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
        "takes": state.lab_mode == "lab-host",
        "connected": connected,
        "away": [name for name in away if name not in names],
    }


__all__ = ["server_facts"]
