"""What starts at login, after KT was installed again in another folder."""

from kohakuterrarium.hosting.at_login.server import ServerStart
from kohakuterrarium.hosting.at_login.worker import LoginStart, installed


def refresh_starts() -> list[str]:
    """Point the starts whose KT is gone, or an older runtime of the terminal install, at
    the one that runs, and have those that name it start it as it is started now; gives
    their titles.

    Those of a KT that is still there, and those the user switched off, stay as they are.
    """
    starts = [*installed(LoginStart), *installed(ServerStart)]
    return [start.title for start in starts if start.follow()]


__all__ = ["refresh_starts"]
