"""Provide the Studio workspace a request works in.

A page names the folder it shows. For a request that names none it is the one its
account opened last; without accounts there is one of these for the whole server.
"""

from pathlib import Path
from urllib.parse import unquote

from fastapi import Depends, HTTPException
from starlette.requests import HTTPConnection

from kohakuterrarium.api.auth.accounts.models import User
from kohakuterrarium.api.auth.config import AuthConfig
from kohakuterrarium.api.auth.dependencies import get_auth_config, get_optional_user
from kohakuterrarium.api.auth.host_paths import HostPaths, get_host_paths
from kohakuterrarium.errors import KTError
from kohakuterrarium.studio.editors.workspace.manifest import Workspace
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

_open_folder = deferred(
    "kohakuterrarium.studio.editors.workspace.fs:LocalWorkspace.open"
)

#: The folder a page shows, percent-encoded.
FOLDER_HEADER = "X-KT-Folder"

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


def _named_folder(name: str, paths: HostPaths) -> Workspace | None:
    """The folder a page names; ``None`` when it is gone or closed to the caller."""
    path = unquote(name)
    # Asked before the folder is touched: one on the network would be signed in to.
    if paths.limited and paths.refuses(path):
        return None
    try:
        return _open_folder(path)
    except (OSError, ValueError):
        return None


def get_workspace_optional(
    conn_info: HTTPConnection,
    paths: HostPaths = Depends(get_host_paths),
    owner: int | None = Depends(get_workspace_owner),
) -> Workspace | None:
    """The workspace of the request, for routes that also work without one."""
    name = conn_info.headers.get(FOLDER_HEADER)
    ws = _named_folder(name, paths) if name else open_workspace_of(owner)
    if ws is not None and paths.limited and paths.refuses(ws.root):
        return None
    return ws


def not_written(error: OSError) -> Exception:
    """The answer to a save the disk refused: which file and why.

    An error of KT itself has an answer already and stays as it is.
    """
    if isinstance(error, KTError):
        return error
    logger.warning("Studio could not write a file", error=str(error))
    file = Path(error.filename2 or error.filename or "").name
    reason = error.strerror or str(error)
    named = file and not file.endswith(".kt-tmp")
    message = f"{file}: {reason}" if named else reason
    return HTTPException(500, detail={"code": "write_failed", "message": message})


def about_package(ws: Workspace, paths: HostPaths, auth: AuthConfig) -> dict | None:
    """The package ``ws`` is, who else has it and whether the caller may change it.

    ``copy_shared``: what the caller copies out of it is for everybody, too.
    """
    package = ws.package()  # type: ignore[attr-defined]
    if package is None:
        return None
    writable = not (paths.limited and paths.refuses(ws.root, "write"))
    shared = auth.multi_user_enabled
    return {
        **package,
        "shared": shared,
        "writable": writable,
        "copy_shared": shared and not paths.has_own_project,
    }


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
