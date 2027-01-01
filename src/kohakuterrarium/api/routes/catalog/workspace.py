"""Open, summarize, and close the catalog workspace of the caller."""

import asyncio
from collections.abc import Callable
from pathlib import Path
from typing import Any

from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field

from kohakuterrarium.api.auth import verify_admin_token
from kohakuterrarium.api.auth.config import AuthConfig
from kohakuterrarium.api.auth.dependencies import get_auth_config
from kohakuterrarium.api.auth.host_paths import HostPaths, get_host_paths
from kohakuterrarium.api.deps import get_service_factory
from kohakuterrarium.api.routes.catalog._deps import (
    about_package,
    get_workspace,
    get_workspace_optional,
    get_workspace_owner,
    get_workspace_to_read,
    not_written,
    set_workspace,
)
from kohakuterrarium.api.routing import Router
from kohakuterrarium.errors import PackageError
from kohakuterrarium.packages.resolve import is_package_ref, resolve_package_path
from kohakuterrarium.studio.editors.workspace.manifest import Workspace
from kohakuterrarium.studio.node.sessions.here import ask_here, runs_here
from kohakuterrarium.utils.deferred import deferred

_open_workspace = deferred(
    "kohakuterrarium.studio.editors.workspace.fs:LocalWorkspace.open"
)

router = Router()

OWN_PROJECT = "@"


class OpenBody(BaseModel):
    """The folder to open; ``unless_open`` keeps the one that is open already."""

    path: str
    unless_open: bool = False


class PackageBody(BaseModel):
    """A package to make in ``folder``; ``parts`` are paths in the workspace."""

    name: str
    folder: str
    parts: list[str] = Field(default_factory=list)


def _resolve_root(path: str, paths: HostPaths) -> str:
    """A filesystem path, or an ``@pkg/...`` ref.

    ``@`` alone creates the caller's project; ``@/...`` is the server's, as in configs.
    """
    if not is_package_ref(path):
        return path
    if path == OWN_PROJECT:
        return str(paths.own_project(create=True))
    try:
        return str(resolve_package_path(path))
    except PackageError as e:
        raise HTTPException(400, detail={"code": "bad_ref", "message": str(e)})


def _summary(ws: Workspace, paths: HostPaths, auth: AuthConfig) -> dict:
    """What Studio lists, the package it is of, and whether it is the caller's project.

    ``own_project``: that one is another than the project of the server.
    ``writable``: the caller may change and delete what is in it.
    """
    summary = ws.summary()  # type: ignore[attr-defined]
    return {
        **summary,
        "is_project": Path(ws.root) == paths.own_project().resolve(),
        "own_project": paths.has_own_project,
        "writable": not (paths.limited and paths.refuses(ws.root, "write")),
        "package": about_package(ws, paths, auth),
    }


@router.get("")
async def get_summary(
    ws: Workspace = Depends(get_workspace),
    paths: HostPaths = Depends(get_host_paths),
    auth: AuthConfig = Depends(get_auth_config),
) -> dict:
    return _summary(ws, paths, auth)


@router.get("/project")
async def get_project(paths: HostPaths = Depends(get_host_paths)) -> dict:
    root = paths.own_project()
    return {"root": str(root), "ref": "@", "exists": root.is_dir()}


@router.post("/open")
async def open_workspace(
    body: OpenBody,
    already: Workspace | None = Depends(get_workspace_optional),
    paths: HostPaths = Depends(get_host_paths),
    owner: int | None = Depends(get_workspace_owner),
    auth: AuthConfig = Depends(get_auth_config),
) -> dict:
    if body.unless_open and already is not None:
        return _summary(already, paths, auth)
    root = _resolve_root(body.path, paths)
    if paths.limited:
        paths.check(root)
    try:
        ws = _open_workspace(root)
    except FileNotFoundError as e:
        raise HTTPException(
            400,
            detail={
                "code": "not_found",
                "message": str(e),
            },
        )
    except NotADirectoryError as e:
        raise HTTPException(
            400,
            detail={
                "code": "not_a_directory",
                "message": str(e),
            },
        )
    set_workspace(ws, owner)
    return _summary(ws, paths, auth)


@router.post("/package", status_code=201, dependencies=[Depends(verify_admin_token)])
async def make_package(
    body: PackageBody,
    ws: Workspace = Depends(get_workspace_to_read),
    paths: HostPaths = Depends(get_host_paths),
    service: Callable[[], Any] = Depends(get_service_factory),
) -> dict:
    """Make a package of parts of the open workspace, and link it as an installed one.

    Answers with its ``name``, its ``root`` and the other packages it ``needs``.
    """
    if paths.limited:
        paths.check(body.folder, "write")
    try:
        made = await asyncio.to_thread(
            ws.make_package, body.name, body.folder, body.parts  # type: ignore[attr-defined]
        )
        if runs_here(known := service()):
            source, given = (
                str(Path(at) / "creatures") for at in (ws.root, made["root"])
            )
            await ask_here(known, "raising.given", source=source, given=given)
        return made
    except FileExistsError as e:
        raise HTTPException(409, detail={"code": "name_exists", "message": str(e)})
    except FileNotFoundError as e:
        raise HTTPException(404, detail={"code": "not_found", "message": str(e)})
    except OSError as e:
        raise not_written(e)
    except ValueError as e:
        raise HTTPException(400, detail={"code": "invalid_name", "message": str(e)})


@router.post("/close", status_code=204)
async def close_workspace(owner: int | None = Depends(get_workspace_owner)) -> None:
    set_workspace(None, owner)
    return None
