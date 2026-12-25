"""The folders a creature or a recipe was used in, read from the saved sessions."""

import os
from collections.abc import Collection
from functools import cache
from pathlib import Path
from typing import Any

from kohakuterrarium.errors import KTError
from kohakuterrarium.packages.resolve import is_package_ref, resolve_any_path
from kohakuterrarium.studio.persistence.projects.paths import (
    LOCAL_NODE,
    normalize_node,
)


def last_folders(
    index: Any, config: str, node: str = "", *, without: Collection[str] = ()
) -> list[str]:
    """Where sessions of ``config`` worked on ``node``, the latest first (requires blocking).

    ``index`` is a :class:`SessionIndex` or several joined. Of this computer only folders
    that are still there are told; ``without`` names sessions that do not count.
    """
    machine = normalize_node(node)
    place = cache(_place)
    wanted = place(config, machine, "")
    rows = [
        row
        for row in index.matching()
        if row.get("pwd")
        and row.get("config_path")
        and normalize_node(row.get("node_id")) == machine
        and row.get("name") not in without
    ]
    rows.sort(key=lambda row: str(row.get("last_active") or ""), reverse=True)
    folders: list[str] = []
    for row in rows:
        folder = str(row["pwd"])
        if folder in folders or place(row["config_path"], machine, folder) != wanted:
            continue
        if machine != LOCAL_NODE or os.path.isdir(folder):
            folders.append(folder)
    return folders


def _place(config: str, machine: str, base: str) -> str:
    """One spelling for a config: its folder here, or its text for another machine."""
    if machine != LOCAL_NODE:
        return config.replace("\\", "/").rstrip("/")
    try:
        path = resolve_any_path(config)
    except (KTError, OSError, ValueError):
        return config
    if not is_package_ref(config):
        path = Path(base) / path
    if path.is_file():
        path = path.parent
    return os.path.normcase(os.path.realpath(path))


__all__ = ["last_folders"]
