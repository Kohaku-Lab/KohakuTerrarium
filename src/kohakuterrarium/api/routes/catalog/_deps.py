"""Provide the Studio workspace each account has open.

Without accounts there is one for the whole server.
"""

from fastapi import Depends, HTTPException
from starlette.requests import HTTPConnection

from kohakuterrarium.api.auth.config import AuthConfig
from kohakuterrarium.api.auth.dependencies import get_auth_config, get_optional_user
from kohakuterrarium.api.auth.host_paths import HostPaths, get_host_paths
from kohakuterrarium.api.auth.models import User
from kohakuterrarium.studio.editors.workspace.manifest import Workspace

_open: dict[int | None, Workspace] = {}


def set_workspace(ws: Workspace | None, owner: int | None = None) -> None:
    """Set (or clear) the open workspace of ``owner``, ``None`` without accounts."""
    _open.pop(owner, None)
    if ws is not None:
        _open[owner] = ws


def open_workspace_of(owner: int | None = None) -> Workspace | None:
    """The workspace ``owner`` has open."""
    return _open.get(owner)


def get_workspace_owner(
    conn_info: HTTPConnection, user: User | None = Depends(get_optional_user)
) -> int | None:
    """Whose workspace a request works in: the account, or ``None`` without one."""
    accounts = get_auth_config(conn_info).multi_user_enabled
    return user.id if accounts and user is not None else None


def get_workspace_optional(
    paths: HostPaths = Depends(get_host_paths),
    owner: int | None = Depends(get_workspace_owner),
) -> Workspace | None:
    """The caller's open workspace, for routes that also work without one."""
    ws = open_workspace_of(owner)
    if ws is not None and paths.limited and paths.refuses(ws.root):
        return None
    return ws


def about_package(ws: Workspace, paths: HostPaths, auth: AuthConfig) -> dict | None:
    """The package ``ws`` is, who else has it and whether the caller may change it."""
    package = ws.package()  # type: ignore[attr-defined]
    if package is None:
        return None
    writable = not (paths.limited and paths.refuses(ws.root, "write"))
    return {**package, "shared": auth.multi_user_enabled, "writable": writable}


def get_workspace_to_read(
    ws: Workspace | None = Depends(get_workspace_optional),
) -> Workspace:
    """The caller's open workspace, or a 409 when there is none."""
    if ws is None:
        raise HTTPException(
            status_code=409,
            detail={
                "code": "no_workspace",
                "message": "No workspace open. POST /api/studio/workspace/open first.",
            },
        )
    return ws


def get_workspace(
    conn_info: HTTPConnection,
    ws: Workspace = Depends(get_workspace_to_read),
    paths: HostPaths = Depends(get_host_paths),
) -> Workspace:
    """The caller's open workspace; 403 where a limited account may only read it."""
    if paths.limited and conn_info.scope.get("method", "GET") not in ("GET", "HEAD"):
        paths.check(ws.root, "write")
    return ws
