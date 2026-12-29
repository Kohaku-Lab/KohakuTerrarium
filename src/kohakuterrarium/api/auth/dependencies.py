"""Provide FastAPI dependencies for auth policy, admin gates, and users.

Application state supplies a coherent auth snapshot when available. Direct router
mounts fall back to loading configuration. User resolution supports both HTTP and
WebSocket connections, preferring browser sessions over bearer API tokens.
"""

import secrets

from fastapi import Depends, HTTPException
from starlette.requests import HTTPConnection

from kohakuterrarium.api.auth.accounts.models import User
from kohakuterrarium.api.auth.accounts.sessions import (
    get_session_user,
    touch_last_seen,
)
from kohakuterrarium.api.auth.accounts.tokens import get_token_user
from kohakuterrarium.api.auth.config import AuthConfig, load_auth_config
from kohakuterrarium.api.auth.db import connection
from kohakuterrarium.api.auth.gates.socket_ticket import ticket_of
from kohakuterrarium.api.auth.logins import Asking

# Login and dependency code must use the same cookie name.
SESSION_COOKIE_NAME = "kt_session"

# ASGI scope entry holding the user the login gate resolved for this connection.
USER_SCOPE_KEY = "kohakuterrarium.user"


def get_auth_config(conn_info: HTTPConnection) -> AuthConfig:
    """Return the app snapshot or load policy when no app snapshot exists.

    ``HTTPConnection`` keeps the dependency valid for both HTTP and WebSocket routes.
    """
    cached = getattr(conn_info.app.state, "auth_config", None)
    if isinstance(cached, AuthConfig):
        return cached
    return load_auth_config()


def admin_token_matches(cfg: AuthConfig, supplied: str) -> bool:
    """Whether ``supplied`` is the configured admin token; never without one."""
    return bool(
        cfg.admin_token_enabled
        and supplied
        and _constant_time_match(supplied, cfg.admin_token)
    )


def holds_admin_token(conn_info: HTTPConnection) -> bool:
    """Whether a request, or the one that got a socket its ticket, had the admin token."""
    ticket = ticket_of(conn_info.scope)
    return (ticket is not None and ticket.admin_token) or admin_token_matches(
        get_auth_config(conn_info), conn_info.headers.get("x-admin-token", "")
    )


def _constant_time_match(supplied: str, expected: str) -> bool:
    """Compare UTF-8 secrets with the same constant-time semantics as middleware."""
    try:
        return secrets.compare_digest(
            supplied.encode("utf-8"), expected.encode("utf-8")
        )
    except (AttributeError, UnicodeEncodeError):  # pragma: no cover - defensive
        return False


def _bearer_token_from_header(authorization: str | None) -> str:
    """Return a stripped bearer token, or an empty string for malformed headers."""
    if not authorization:
        return ""
    parts = authorization.split(None, 1)
    if len(parts) != 2:
        return ""
    scheme, token = parts
    if scheme.lower() != "bearer":
        return ""
    return token.strip()


def asking_of(conn_info: HTTPConnection) -> Asking:
    """What the request shows to prove who asks, whether it is right or not."""
    return Asking(
        conn_info.cookies.get(SESSION_COOKIE_NAME, ""),
        _bearer_token_from_header(conn_info.headers.get("authorization")),
    )


def get_optional_user(conn_info: HTTPConnection) -> User | None:
    """Resolve an optional user from a session cookie, then a bearer token.

    Disabled user auth performs no database lookup. Cookie access goes through the
    connection object so routes may independently use a ``session_id`` path parameter
    without FastAPI parameter-name collisions. It declares no request parameter:
    FastAPI would prepare it again for every route.
    """
    cfg = get_auth_config(conn_info)
    if not cfg.multi_user_enabled:
        return None  # Disabled user auth has no user identity to resolve.

    if USER_SCOPE_KEY in conn_info.scope:
        return conn_info.scope[USER_SCOPE_KEY]

    session_id = conn_info.cookies.get(SESSION_COOKIE_NAME, "")

    with connection() as conn:
        # Session validation enforces both the expiry and the configured idle time.
        if session_id:
            user = get_session_user(
                conn,
                session_id,
                idle_minutes=cfg.session_idle_minutes,
            )
            if user is not None:
                touch_last_seen(conn, session_id, expire_hours=cfg.session_expire_hours)
                return user
        # Bearer tokens are the fallback when no valid browser session exists.
        bearer = _bearer_token_from_header(conn_info.headers.get("authorization"))
        if bearer:
            user = get_token_user(conn, bearer)
            if user is not None:
                return user
    return None


def login_required_error() -> HTTPException:
    """The 401 every anonymous caller of a host with required accounts gets."""
    return HTTPException(
        status_code=401,
        detail={
            "error": "auth_required",
            "message": "Log in to this KohakuTerrarium first: on its page, or with an API "
            "token of your account in the header Authorization: Bearer TOKEN.",
        },
        headers={"X-Auth-Required": "user"},
    )


def refuse_anonymous(conn_info: HTTPConnection, user: User | None) -> None:
    """Raise :func:`login_required_error` when accounts are required."""
    if user is None and get_auth_config(conn_info).multi_user == "required":
        raise login_required_error()


def _admin_token_required_error() -> HTTPException:
    return HTTPException(
        status_code=401,
        detail={
            "error": "admin_required",
            "message": "This needs the admin token of the server, in the header "
            "X-Admin-Token.",
        },
        headers={
            # Distinguish administrative authorization from a user-login challenge.
            "X-Auth-Required": "admin",
        },
    )


def _refuse_non_admin(user: User | None) -> None:
    """Ask an anonymous caller to log in and refuse a user without the admin role."""
    if user is None:
        raise login_required_error()
    if user.role != "admin":
        raise HTTPException(
            status_code=403,
            detail={
                "error": "admin_only",
                "message": "Only an administrator of this KohakuTerrarium may do this.",
            },
        )


def verify_admin_token(
    conn_info: HTTPConnection,
    user: User | None = Depends(get_optional_user),
) -> None:
    """Gate a change of the host's configuration.

    The admin role is enough, and so is the admin token. A host with neither
    accounts nor an admin token is open.
    """
    cfg = get_auth_config(conn_info)
    if holds_admin_token(conn_info) or (user is not None and user.role == "admin"):
        return
    if cfg.admin_token_enabled:
        raise _admin_token_required_error()
    if cfg.multi_user_enabled:
        _refuse_non_admin(user)


def may_change_host(
    conn_info: HTTPConnection,
    user: User | None = Depends(get_optional_user),
) -> bool:
    """Whether :func:`verify_admin_token` lets the caller pass."""
    try:
        verify_admin_token(conn_info, user)
    except HTTPException:
        return False
    return True


def require_operator(
    conn_info: HTTPConnection,
    user: User | None = Depends(get_optional_user),
) -> None:
    """Gate an action on the whole host: the admin role or a valid admin token.

    A host without user accounts is not gated.
    """
    cfg = get_auth_config(conn_info)
    if not cfg.multi_user_enabled or holds_admin_token(conn_info):
        return
    if user is not None and user.role != "admin" and cfg.admin_token_enabled:
        raise _admin_token_required_error()
    _refuse_non_admin(user)


def is_operator(
    conn_info: HTTPConnection,
    user: User | None = Depends(get_optional_user),
) -> bool:
    """Whether :func:`require_operator` lets the caller pass."""
    try:
        require_operator(conn_info, user)
    except HTTPException:
        return False
    return True


def get_current_user(conn_info: HTTPConnection) -> User:
    """Require a resolved user and return a user-specific authentication challenge."""
    user = get_optional_user(conn_info)
    if user is None:
        cfg = get_auth_config(conn_info)
        if cfg.multi_user_enabled:
            raise login_required_error()
        # User-specific endpoints remain unavailable when accounts are disabled.
        raise HTTPException(
            status_code=401,
            detail={
                "error": "multi_user_disabled",
                "message": "user accounts are not enabled on this host",
            },
        )
    return user


__all__ = [
    "SESSION_COOKIE_NAME",
    "USER_SCOPE_KEY",
    "admin_token_matches",
    "get_auth_config",
    "get_current_user",
    "get_optional_user",
    "holds_admin_token",
    "is_operator",
    "login_required_error",
    "may_change_host",
    "refuse_anonymous",
    "require_operator",
    "verify_admin_token",
]
