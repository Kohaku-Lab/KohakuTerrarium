"""Require a signed-in user for the whole API when accounts are ``required``.

The gate covers every path under ``/api/`` and ``/ws/``, mounted package apps
included, so a route is closed to anonymous callers unless it is listed in
:data:`PUBLIC_PATHS`. A valid admin token passes too: operators use it without an
account. In ``optional`` and ``off`` mode the gate does nothing.
"""

from starlette.concurrency import run_in_threadpool
from starlette.requests import HTTPConnection
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from kohakuterrarium.api.auth.dependencies import (
    USER_SCOPE_KEY,
    get_auth_config,
    get_optional_user,
    holds_admin_token,
    login_required_error,
)
from kohakuterrarium.api.auth.gates.asset_token import scope_has_valid_asset_token
from kohakuterrarium.api.auth.gates.link_paths import LINK_PATHS

PUBLIC_PATHS: frozenset[str] = frozenset(
    {
        "/api/auth/capabilities",
        # Judges who asks by itself, and is gone once there is an administrator.
        "/api/auth/first-admin",
        "/api/auth/host",
        "/api/auth/login",
        "/api/auth/logout",
        "/api/auth/register",
        # A guest's code or key is its login.
        *LINK_PATHS,
        "/api/setup",
    }
)

_GATED_PREFIXES: tuple[str, ...] = ("/api/", "/ws/")


class UserLoginMiddleware:
    """Refuse anonymous HTTP requests and WebSocket handshakes with one 401."""

    def __init__(self, app: ASGIApp):
        self._app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] not in ("http", "websocket") or not self._gated(scope):
            await self._app(scope, receive, send)
            return
        conn = HTTPConnection(scope)
        user = await run_in_threadpool(get_optional_user, conn)
        if user is None and not holds_admin_token(conn):
            error = login_required_error()
            refusal = JSONResponse(
                {"detail": error.detail}, error.status_code, error.headers
            )
            await refusal(scope, receive, send)
            return
        scope[USER_SCOPE_KEY] = user
        await self._app(scope, receive, send)

    @staticmethod
    def _gated(scope: Scope) -> bool:
        path = scope.get("path", "")
        return (
            path.startswith(_GATED_PREFIXES)
            and path not in PUBLIC_PATHS
            and get_auth_config(HTTPConnection(scope)).multi_user == "required"
            # Package UI files are loaded by ``import()``, which cannot send headers.
            and not scope_has_valid_asset_token(scope)
        )


__all__ = ["PUBLIC_PATHS", "UserLoginMiddleware"]
