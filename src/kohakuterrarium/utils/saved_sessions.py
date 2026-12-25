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
    return any(map(has_saved_session, folders))


def has_saved_session(folder: Path, but: str = "") -> bool:
    """Whether a session is saved in ``folder``, besides the file named ``but``."""
    try:
        with os.scandir(folder) as entries:
            return any(
                ".kohakutr" in entry.name and not (but and entry.name.startswith(but))
                for entry in entries
            )
    except OSError:
        return False


__all__ = ["any_saved_session", "has_saved_session"]
