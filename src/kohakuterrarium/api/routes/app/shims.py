"""Terminal command (``kt``) management for the machine running the server.

The shims let a desktop-app install run ``kt`` from a terminal. Installing writes
launcher scripts into a per-user directory and, on request, adds that directory to
the user's PATH, on the machine of the server wherever the request comes from.
"""

from typing import Any

from fastapi import Depends, HTTPException, Request
from pydantic import BaseModel

from kohakuterrarium.api.auth.dependencies import verify_admin_token
from kohakuterrarium.api.routes.app.local import is_source_development
from kohakuterrarium.api.routing import Router
from kohakuterrarium.utils.deferred import deferred_module
from kohakuterrarium.utils.platform.user_path import (
    add_to_user_path,
    is_on_user_path,
    remove_from_user_path,
)

shims = deferred_module("kohakuterrarium.hosting.installs.shims")

router = Router()


class InstallRequest(BaseModel):
    add_to_path: bool = True


class UninstallRequest(BaseModel):
    remove_from_path: bool = True


def _refuse_in_source_mode(request: Request) -> None:
    if is_source_development(request):
        raise HTTPException(
            409, "terminal command installation is unavailable in source mode"
        )


def _status(request: Request) -> dict[str, Any]:
    if is_source_development(request):
        return {"supported": False, "installed": [], "commands": []}
    plan = shims.build_plan()
    installed = [
        name
        for name in shims.SHIM_SUBCOMMANDS
        if shims.is_ours(shims.shim_path(plan, name))
    ]
    return {
        "supported": plan.mode != shims.MODE_DEFER_PIPX,
        "mode": plan.mode,
        "note": plan.note,
        "target_dir": str(plan.target_dir),
        "commands": list(shims.SHIM_SUBCOMMANDS),
        "installed": installed,
        "on_path": is_on_user_path(plan.target_dir),
    }


@router.get("/shims")
async def get_shims(request: Request) -> dict[str, Any]:
    """Report whether the terminal commands are installed and reachable."""
    return _status(request)


@router.post(
    "/shims/install",
    dependencies=[Depends(verify_admin_token)],
)
async def install_shims(request: Request, body: InstallRequest) -> dict[str, Any]:
    """Write the launcher scripts and optionally put their directory on PATH."""
    _refuse_in_source_mode(request)
    plan = shims.build_plan()
    if plan.mode == shims.MODE_DEFER_PIPX:
        raise HTTPException(409, plan.note)
    messages = shims.apply_plan(plan)
    if body.add_to_path:
        add_to_user_path(plan.target_dir)
    return {**_status(request), "messages": messages}


@router.post(
    "/shims/uninstall",
    dependencies=[Depends(verify_admin_token)],
)
async def uninstall_shims(request: Request, body: UninstallRequest) -> dict[str, Any]:
    """Remove the launcher scripts this app wrote, and optionally the PATH entry."""
    _refuse_in_source_mode(request)
    plan = shims.build_plan()
    removed = []
    for name in shims.SHIM_SUBCOMMANDS:
        path = shims.shim_path(plan, name)
        if shims.is_ours(path):
            path.unlink()
            removed.append(name)
    if body.remove_from_path:
        remove_from_user_path(plan.target_dir)
    return {**_status(request), "removed": removed}
