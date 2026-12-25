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
from kohakuterrarium.api.routes.persistence.lists.kept import kept_names
from kohakuterrarium.api.routing import Router
from kohakuterrarium.api.session_folders import SessionFolders, get_session_folders
from kohakuterrarium.api.work_folders import WorkFolders, get_work_folders
from kohakuterrarium.errors import KTError
from kohakuterrarium.studio.catalog.packages.scan import (
    dedupe_dirs,
    scan_creatures_in_dirs,
)
from kohakuterrarium.studio.persistence.last_folders import last_folders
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
    except (KTError, OSError) as exc:
        raise HTTPException(422, str(exc))


@router.get("/last-folder")
async def told_last_folder(
    path: str,
    on_node: str = HOST_NODE,
    service: Any = Depends(get_service),
    folders: SessionFolders = Depends(get_session_folders),
    work: WorkFolders = Depends(get_work_folders),
) -> dict[str, str]:
    """``{folder}`` where the caller last used a creature or recipe, or an empty text.

    It is one of the machine ``on_node`` in which the caller may work.
    """

    def used() -> list[str]:
        kept = kept_names(folders.own)
        return last_folders(folders.index(ready=False), path, on_node, without=kept)

    found = await run_in_io_executor(used)
    if found and work.limited:
        judged = await work.judge(found, service=service, node=on_node)
        found = [one for one, no in zip(found, judged.refusals, strict=True) if not no]
    return {"folder": found[0] if found else ""}


async def creatures_here(paths: HostPaths) -> list[dict[str, Any]]:
    """The creatures of this computer that a caller may use."""
    dirs = _creatures_dirs
    if paths.has_own_project:
        dirs = [*dirs, paths.own_project() / "creatures"]
    return await run_in_io_executor(scan_creatures_in_dirs, dirs)
