"""Find files of a folder by a part of their name.

The names of a folder are listed once and kept for a moment, so that typing a name
does not read the disk with every key.
"""

import asyncio
import threading
import time
from collections import OrderedDict
from pathlib import Path
from typing import Any

from kohakuterrarium.studio.attach.workspace.files import existing_folder
from kohakuterrarium.utils.file.walk import walk_files

_KEPT_SECONDS = 30.0
# A name nobody has is looked for again after this long: the file may be new.
_NEW_FILE_SECONDS = 3.0
_KEPT_FOLDERS = 4
_MAX_NAMES = 50_000

_lock = threading.Lock()
_kept: "OrderedDict[str, tuple[float, list[str]]]" = OrderedDict()


async def find_files(root: str, query: str, limit: int = 30) -> dict[str, Any]:
    """The files below ``root`` whose path holds ``query``, the best first.

    Returns ``{"children": [{"path", "name"}]}``, ``name`` being the path below ``root``.
    """
    return await asyncio.to_thread(_find_files, root, query, limit)


def _find_files(root: str, query: str, limit: int) -> dict[str, Any]:
    folder = existing_folder(root)
    wanted = query.strip().replace("\\", "/").lower()
    found = _matches(_names(folder, _KEPT_SECONDS), wanted)
    if not found:
        found = _matches(_names(folder, _NEW_FILE_SECONDS), wanted)
    return {
        "children": [
            {"path": str(folder / name), "name": name}
            for name in found[: max(1, min(limit, 200))]
        ]
    }


def _names(folder: Path, max_age: float) -> list[str]:
    """The paths of the files below ``folder``, listed at most ``max_age`` seconds ago."""
    key = str(folder)
    with _lock:
        listed, names = _kept.get(key, (0.0, []))
        if listed and time.monotonic() - listed <= max_age:
            _kept.move_to_end(key)
            return names
        names = [
            path.relative_to(folder).as_posix()
            for path in walk_files(folder, cap=_MAX_NAMES)
        ]
        _kept[key] = (time.monotonic(), names)
        _kept.move_to_end(key)
        while len(_kept) > _KEPT_FOLDERS:
            _kept.popitem(last=False)
        return names


def _matches(names: list[str], wanted: str) -> list[str]:
    """``names`` that hold ``wanted``: at the start of the file name, in it, in the path."""
    ranked = []
    for name in names:
        lower = name.lower()
        at = lower.find(wanted)
        if at < 0:
            continue
        file_name = lower.rpartition("/")[2]
        if file_name.startswith(wanted):
            rank = 0
        elif wanted in file_name:
            rank = 1
        else:
            rank = 2
        ranked.append((rank, lower.count("/"), len(name), lower, name))
    ranked.sort()
    return [entry[-1] for entry in ranked]


__all__ = ["find_files"]
