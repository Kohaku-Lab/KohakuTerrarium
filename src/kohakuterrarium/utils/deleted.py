"""Where a file of a creature lies that was deleted in Studio and can still come back.

Each account has a shelf for them beside its sessions, with a folder for each deletion and
what it was in its ``about.json``. A session that ran with such a file finds it there.
"""

import os
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from kohakuterrarium.utils.config_dir import saved_sessions_dirs
from kohakuterrarium.utils.file.atomic import read_json

ABOUT = "about.json"
DELETED = "Recently deleted"


def studio_shelf(session_dir: str | Path) -> Path:
    """The shelf of the account whose sessions are in ``session_dir``."""
    return Path(session_dir).parent / "studio" / DELETED


def lies_at(path: Path) -> Path:
    """``path`` while it is there, else where it lies among the deleted; itself when it is
    nowhere (requires blocking)."""
    if path.exists():
        return path
    wanted = _key(path)
    newest, found = 0.0, path
    for folder, about in _deletions():
        for place in _places(about):
            was = _key(Path(about["root"]) / place)
            if wanted != was and not wanted.startswith(was + os.sep):
                continue
            here = Path(f"{folder / place}{os.path.realpath(path)[len(was):]}")
            at = about.get("at") or 0.0
            if at >= newest and here.exists():
                newest, found = at, here
    return found


def _deletions() -> Iterator[tuple[Path, dict[str, Any]]]:
    for sessions in saved_sessions_dirs():
        shelf = studio_shelf(sessions)
        for file in shelf.glob(f"*/{ABOUT}") if shelf.is_dir() else ():
            about = read_json(file)
            if isinstance(about, dict) and about.get("root"):
                yield file.parent, about


def _places(about: dict[str, Any]) -> list[str]:
    """The files and folders of a deletion, as they lay below its ``root``."""
    rows = about.get("sessions") or []
    return [place for row in rows for place in (row["current"], *row["beside"])]


def _key(path: Path) -> str:
    return os.path.normcase(os.path.realpath(path))


__all__ = ["ABOUT", "DELETED", "lies_at", "studio_shelf"]
