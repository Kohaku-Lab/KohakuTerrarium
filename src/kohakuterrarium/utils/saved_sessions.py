"""Whether this install has been used before."""

import os
from collections.abc import Collection
from pathlib import Path

from kohakuterrarium.utils.config_dir import config_path


def any_saved_session(but: Collection[str] = ()) -> bool:
    """Whether a session of any user is saved, besides the files named ``but``; stops at
    the first one."""
    explicit = os.environ.get("KT_SESSION_DIR")
    root = config_path()
    folders = [Path(explicit).expanduser() if explicit else root / "sessions"]
    try:
        folders += [user / "sessions" for user in (root / "users").iterdir()]
    except OSError:
        pass
    return any(has_saved_session(folder, *but) for folder in folders)


def has_saved_session(folder: Path, *but: str) -> bool:
    """Whether a session is saved in ``folder``, besides the files named ``but``."""
    others = tuple(filter(None, but))
    try:
        with os.scandir(folder) as entries:
            return any(
                ".kohakutr" in entry.name and not entry.name.startswith(others)
                for entry in entries
            )
    except OSError:
        return False


__all__ = ["any_saved_session", "has_saved_session"]
