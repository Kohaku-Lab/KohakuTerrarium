"""The first command that runs with a new KT home: which sessions are there already."""

from kohakuterrarium.errors import NoHomeError
from kohakuterrarium.utils.config_dir import OWN_SESSIONS, config_path
from kohakuterrarium.utils.deferred import deferred

look_first = deferred("kohakuterrarium.session.own.seals:look_first")


def note_first_use() -> None:
    """Tell own sessions from brought ones before a command writes anything (blocking)."""
    try:
        if not (config_path() / OWN_SESSIONS).exists():
            look_first()
    except NoHomeError:
        # The command itself says so if it needs a home.
        return


__all__ = ["note_first_use"]
