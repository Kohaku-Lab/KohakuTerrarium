"""ASGI dispatcher for ``/api/ext/<package>/...``.

Serves a package's UI asset files and forwards every other path to a
sub-application built from the package's ``ui.api`` router (the raw-route
fallback; owner RPC is the primary channel). A router that uses the engine is
run in the process of the creatures. Sub-apps are rebuilt when the
installed-package set changes, so installs, removals and manifest edits
take effect without remounting anything.
"""

from typing import Any

from starlette.requests import HTTPConnection
from starlette.responses import FileResponse, JSONResponse
from starlette.types import Receive, Scope, Send

from kohakuterrarium.api.auth.config import AuthConfig, load_auth_config
from kohakuterrarium.api.auth.dependencies import get_optional_user
from kohakuterrarium.api.auth.gates.asset_token import verify_asset_token
from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.ext import EXT_PACKAGE_SCOPE_KEY
from kohakuterrarium.api.ext.apps import PackageApps
from kohakuterrarium.api.ext.beside import pass_on
from kohakuterrarium.api.ext.policy import slot_enabled
from kohakuterrarium.packages.slots.ui import UISlot, get_package_ui, resolve_ui_asset
from kohakuterrarium.studio.node.sessions.here import directory_of
from kohakuterrarium.utils.media_types import media_type


def _route_path(scope: Scope) -> str:
    """The request path below the mount point (Starlette keeps the full path)."""
    path: str = scope.get("path", "")
    root = scope.get("root_path", "")
    if root and path.startswith(root):
        return path[len(root) :] or "/"
    return path


class ExtensionDispatcher:
    """Route one request to package UI assets or the package's API sub-app."""

    def __init__(self, parent: Any) -> None:
        self._parent = parent
        self._apps = PackageApps(parent.state)

    def _auth_config(self) -> AuthConfig:
        cached = getattr(self._parent.state, "auth_config", None)
        return cached if isinstance(cached, AuthConfig) else load_auth_config()

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] not in ("http", "websocket"):
            return
        rel = _route_path(scope).lstrip("/")
        pkg, _, rest = rel.partition("/")
        slot = get_package_ui(pkg) if pkg else None
        if slot is None:
            await _error(scope, receive, send, 404, "extension_not_found", pkg)
            return
        if not slot_enabled(slot):
            await _error(scope, receive, send, 404, "extension_disabled", pkg)
            return
        head, _, tail = rest.partition("/")
        if head == "ui":
            await self._serve_asset(scope, receive, send, slot, tail)
            return
        if not await self._user_allowed(scope):
            await _error(scope, receive, send, 401, "auth_required", "")
            return
        made = self._apps.get(slot)
        if made.app is None:
            status = 500 if made.error else 404
            await _error(scope, receive, send, status, "extension_api", made.error)
            return
        child = dict(scope)
        child["root_path"] = scope.get("root_path", "") + "/" + pkg
        child[EXT_PACKAGE_SCOPE_KEY] = slot.package
        if made.uses_engine:
            conn = HTTPConnection({**scope, "app": self._parent})
            service = get_service(conn, get_optional_user(conn))
            if directory_of(service) is not None:
                await pass_on(service, conn, child, receive, send)
                return
        await made.app(child, receive, send)

    async def _serve_asset(
        self, scope: Scope, receive: Receive, send: Send, slot: UISlot, tail: str
    ) -> None:
        method = scope.get("method", "").upper()
        if scope["type"] != "http" or method not in ("GET", "HEAD"):
            await _error(scope, receive, send, 405, "method_not_allowed", "")
            return
        token, _, file_path = tail.partition("/")
        secret = getattr(self._parent.state, "ui_asset_secret", None)
        if not isinstance(secret, bytes) or not verify_asset_token(
            secret, token, slot.package
        ):
            await _error(scope, receive, send, 403, "asset_token_invalid", _RUN_OUT)
            return
        target = resolve_ui_asset(slot, file_path)
        if target is None:
            await _error(scope, receive, send, 404, "asset_not_found", file_path)
            return
        response = FileResponse(
            str(target),
            media_type=media_type(target),
            headers={"Cache-Control": "private, max-age=300"},
        )
        await response(scope, receive, send)

    async def _user_allowed(self, scope: Scope) -> bool:
        """Raw routes need a signed-in user when the host requires accounts."""
        cfg = self._auth_config()
        if not (cfg.multi_user_enabled and cfg.multi_user == "required"):
            return True
        conn = HTTPConnection({**scope, "app": self._parent})
        return get_optional_user(conn) is not None


_RUN_OUT = "This address of a file has run out. Load the page of KohakuTerrarium again."


async def _error(
    scope: Scope, receive: Receive, send: Send, status: int, code: str, detail: str
) -> None:
    """Reject with JSON over HTTP, or close a WebSocket handshake with 4000+status."""
    if scope["type"] == "websocket":
        await send({"type": "websocket.close", "code": 4000 + status, "reason": code})
        return
    response = JSONResponse(
        status_code=status, content={"error": code, "detail": detail}
    )
    await response(scope, receive, send)
