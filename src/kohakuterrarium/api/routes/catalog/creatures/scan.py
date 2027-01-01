"""Discover creature configs under application-configured base directories."""

from pathlib import Path
from typing import Any

from fastapi import Depends, HTTPException

from kohakuterrarium.api._io_executor import run_in_io_executor
from kohakuterrarium.api.auth.dependencies import may_change_host
from kohakuterrarium.api.auth.host_paths import HostPaths, get_host_paths
from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routes.catalog.bring import offered_there
from kohakuterrarium.api.routes.catalog.elsewhere import HOST_NODE
from kohakuterrarium.api.routing import Router
from kohakuterrarium.errors import KTError
from kohakuterrarium.studio.catalog.packages.scan import (
    dedupe_dirs,
    scan_creatures_in_dirs,
)
from kohakuterrarium.utils.deferred import deferred

before_start = deferred("kohakuterrarium.studio.catalog.before_start:before_start")

router = Router()

# Startup configuration remains replaceable so rescans can change search roots.
_creatures_dirs: list[Path] = []


def set_creatures_dirs(creatures: list[str]) -> None:
    """Replace scan roots after resolving and deduplicating absolute paths."""
    global _creatures_dirs
    _creatures_dirs = dedupe_dirs(creatures)


@router.get("")
async def list_creature_configs(
    on_node: str = "_host",
    service: Any = Depends(get_service),
    paths: HostPaths = Depends(get_host_paths),
    may_install: bool = Depends(may_change_host),
):
    """Discover configurations for the selected execution node.

    Those of this computer that another machine lacks follow its own.
    """
    here = await creatures_here(paths)
    if on_node and on_node != HOST_NODE:
        return await offered_there(service, on_node, here, may_install=may_install)
    return here


@router.get("/before-start")
async def told_before_start(
    path: str, paths: HostPaths = Depends(get_host_paths)
) -> dict[str, Any]:
    """The description of a creature or recipe, and when it would first wake by itself."""
    if not path.startswith("@"):
        paths.check(path)
    try:
        return await run_in_io_executor(before_start, path)
    except FileNotFoundError as exc:
        raise HTTPException(404, str(exc))
    except (KTError, OSError) as exc:
        raise HTTPException(422, str(exc))


async def creatures_here(paths: HostPaths) -> list[dict[str, Any]]:
    """The creatures of this computer that a caller may use."""
    dirs = _creatures_dirs
    if paths.has_own_project:
        dirs = [*dirs, paths.own_project() / "creatures"]
    return await run_in_io_executor(scan_creatures_in_dirs, dirs)
