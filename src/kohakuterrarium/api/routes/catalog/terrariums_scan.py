"""Discover terrarium configs under application-configured base directories."""

from pathlib import Path

from fastapi import Depends

from kohakuterrarium.api._io_executor import run_in_io_executor
from kohakuterrarium.api.auth.host_paths import HostPaths, get_host_paths
from kohakuterrarium.api.routing import Router
from kohakuterrarium.studio.catalog.packages.scan import (
    dedupe_dirs,
    scan_terrariums_in_dirs,
)

router = Router()

_terrariums_dirs: list[Path] = []


def set_terrariums_dirs(terrariums: list[str]) -> None:
    """Replace scan roots after resolving and deduplicating absolute paths."""
    global _terrariums_dirs
    _terrariums_dirs = dedupe_dirs(terrariums)


@router.get("")
async def list_terrarium_configs(paths: HostPaths = Depends(get_host_paths)):
    """Scan configured roots without blocking the event loop on filesystem I/O."""
    dirs = _terrariums_dirs
    if paths.has_own_project:
        dirs = [*dirs, paths.own_project() / "terrariums"]
    return await run_in_io_executor(scan_terrariums_in_dirs, dirs)
