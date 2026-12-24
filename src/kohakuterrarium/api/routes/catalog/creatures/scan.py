"""Discover creature configs under application-configured base directories."""

from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException

from kohakuterrarium.api._io_executor import run_in_io_executor
from kohakuterrarium.api.auth.host_paths import HostPaths, get_host_paths
from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routes.catalog.elsewhere import HOST_NODE, ask_catalog
from kohakuterrarium.studio.catalog.packages.scan import (
    dedupe_dirs,
    scan_creatures_in_dirs,
)

router = APIRouter()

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
):
    """Discover configurations on the selected execution node."""
    if on_node and on_node != HOST_NODE:
        found = await ask_catalog(service, on_node, "creatures", {}, 10.0)
        if not isinstance(found.get("creatures"), list):
            raise HTTPException(502, f"No creature configs from {on_node}")
        return found["creatures"]
    dirs = _creatures_dirs
    if paths.limited:
        dirs = [*dirs, paths.own_project() / "creatures"]
    return await run_in_io_executor(scan_creatures_in_dirs, dirs)
