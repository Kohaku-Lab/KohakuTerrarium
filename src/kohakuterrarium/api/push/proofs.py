"""What let a device in when it was switched on, and whether that is still good.

A device gets notifications as long as its page would get in: a login that ended, a
paired device that was removed or another host token ends them. Functions block.
"""

import hashlib
from typing import Any

from starlette.requests import HTTPConnection

from kohakuterrarium.api.auth.config import AuthConfig
from kohakuterrarium.api.auth.crypto import hash_token
from kohakuterrarium.api.auth.db import connection
from kohakuterrarium.api.auth.dependencies import (
    SESSION_COOKIE_NAME,
    get_auth_config,
)
from kohakuterrarium.api.auth.entrance_mark import device_of
from kohakuterrarium.api.auth.models import User
from kohakuterrarium.api.auth.sessions import get_session_user
from kohakuterrarium.api.auth.users import get_user_by_id
from kohakuterrarium.api.deps import has_accounts, needs_login
from kohakuterrarium.api.push.devices import PushDevice


def _hash(secret: str) -> str:
    return hashlib.sha256(secret.encode("utf-8", "replace")).hexdigest()


def _host_token(config: AuthConfig) -> str:
    return _hash(config.host_token) if config.host_token_enabled else ""


def proof_of(conn: HTTPConnection, user: User | None) -> dict[str, str]:
    """What the request that switches a device on proves itself with."""
    config = get_auth_config(conn)
    proof = {"host": _host_token(config)}
    if (paired := device_of(conn.scope)) is not None:
        proof["paired"] = paired.id
    if user is None:
        return proof
    login = conn.cookies.get(SESSION_COOKIE_NAME, "")
    with connection() as db:
        known = get_session_user(db, login, idle_minutes=config.session_idle_minutes)
    if known is not None and known.id == user.id:
        proof["login"] = _hash(login)
    else:
        bearer = conn.headers.get("authorization", "").partition(" ")[2].strip()
        proof["token"] = hash_token(bearer)
    return proof


def still_holds(state: Any, device: PushDevice) -> bool:
    """Whether a page of ``device`` would still get in, to the same account."""
    config: AuthConfig = state.auth_config
    proof = device.proof
    if proof.get("host", "") != _host_token(config):
        return False
    paired = proof.get("paired")
    if paired is not None and paired not in state.remote_access.devices.ids():
        return False
    if device.user is None:
        return not needs_login(state)
    return has_accounts(state) and _is_logged_in(config, device)


def _is_logged_in(config: AuthConfig, device: PushDevice) -> bool:
    with connection() as db:
        if "token" in device.proof:
            user = get_user_by_id(db, device.user)
            rows = db.execute(
                "SELECT token_hash FROM api_tokens WHERE user_id = ?", (device.user,)
            )
            known = device.proof["token"] in [row["token_hash"] for row in rows]
            return known and user is not None and user.is_active
        rows = db.execute(
            "SELECT session_id FROM sessions WHERE user_id = ?", (device.user,)
        ).fetchall()
        login = device.proof.get("login")
        for session_id in (row["session_id"] for row in rows):
            if _hash(session_id) == login:
                idle = config.session_idle_minutes
                return get_session_user(db, session_id, idle_minutes=idle) is not None
    return False


__all__ = ["proof_of", "still_holds"]
