"""Let ``kt serve tunnel`` manage use from outside without a login of its own.

The command proves that it runs as the owner of the config folder: it signs with
the key in a file there. The server answers such a request itself, before the launch cookie,
host token and account checks, only for the paths of this package, and only when it comes
from this computer.
"""

from pathlib import Path

from fastapi import FastAPI
from starlette.datastructures import Headers
from starlette.requests import HTTPConnection
from starlette.types import ASGIApp, Receive, Scope, Send

from kohakuterrarium.api.auth.config import AuthConfig
from kohakuterrarium.api.auth.gates.caller import is_at_the_computer
from kohakuterrarium.api.remote_access.manager import RemoteAccess
from kohakuterrarium.api.remote_access.routes import router
from kohakuterrarium.utils.network.remote_control_key import CONTROL_HEADER, is_signed

PREFIX = "/api/remote-access"


def _control_app(remote_access: RemoteAccess) -> FastAPI:
    app = FastAPI(openapi_url=None)
    app.state.auth_config = AuthConfig()
    app.state.remote_access = remote_access
    app.include_router(router, prefix=PREFIX)
    return app


class ControlMiddleware:
    """Answer requests signed with the control key; pass every other one on."""

    def __init__(self, app: ASGIApp, remote_access: RemoteAccess) -> None:
        self._app = app
        self._folder: Path = remote_access.folder
        self._control = _control_app(remote_access)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        mine = scope["type"] == "http" and self._has_key(scope)
        await (self._control if mine else self._app)(scope, receive, send)

    def _has_key(self, scope: Scope) -> bool:
        path = scope["path"]
        if path != PREFIX and not path.startswith(PREFIX + "/"):
            return False
        header = Headers(scope=scope).get(CONTROL_HEADER, "")
        return is_at_the_computer(HTTPConnection(scope)) and is_signed(
            self._folder, header, scope["method"], path
        )


__all__ = ["ControlMiddleware"]
