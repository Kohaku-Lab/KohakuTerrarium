"""What the folder of each account takes on the disk of the server."""

import os
import shutil
from collections.abc import Mapping
from pathlib import Path

from kohakuterrarium.utils.config_dir import config_dir


def _bytes_below(folder: Path) -> int:
    """The bytes of every file in ``folder``; links are not followed."""
    total = 0
    for where, _, files in os.walk(folder):
        for name in files:
            try:
                # Of an open file, Windows keeps an old size in the folder's list.
                total += os.lstat(os.path.join(where, name)).st_size
            except OSError:
                continue
    return total


def account_space(names: Mapping[int, str]) -> dict[str, object]:
    """The size of the folder of every account, the largest first, and the free bytes.

    ``names`` are the accounts there are; the folder of a deleted one has the name
    ``None``. Reads every folder (requires blocking).
    """
    root = config_dir() / "users"
    folders = [one for one in root.glob("*") if one.name.isdigit() and one.is_dir()]
    accounts = [
        {
            "id": int(one.name),
            "username": names.get(int(one.name)),
            "folder": str(one),
            "bytes": _bytes_below(one),
        }
        for one in folders
    ]
    accounts.sort(key=lambda one: one["bytes"], reverse=True)
    return {"accounts": accounts, "free": shutil.disk_usage(config_dir()).free}


__all__ = ["account_space"]
