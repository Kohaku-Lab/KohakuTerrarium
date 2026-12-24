"""Whether this install has been used before."""

import os
from pathlib import Path

from kohakuterrarium.utils.config_dir import config_path


def any_saved_session() -> bool:
    """Whether a session of any user is saved; stops at the first one."""
    explicit = os.environ.get("KT_SESSION_DIR")
    root = config_path()
    folders = [Path(explicit).expanduser() if explicit else root / "sessions"]
    try:
        folders += [user / "sessions" for user in (root / "users").iterdir()]
    except OSError:
        pass
    return any(map(_has_session, folders))


def _has_session(folder: Path) -> bool:
    try:
        with os.scandir(folder) as entries:
            return any(".kohakutr" in entry.name for entry in entries)
    except OSError:
        return False


__all__ = ["any_saved_session"]
