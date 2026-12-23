"""The process of the desktop shell that a server belongs to."""

import time

from kohakuterrarium.utils.process_identity import identity, match

POLL_SECONDS = 1.0


class ShellProcess:
    """The desktop shell this server belongs to."""

    def __init__(self, pid: int, recorded: str | None = None) -> None:
        self._pid = pid
        self._identity = recorded or identity(pid)
        self._next_look = 0.0

    def has_ended(self) -> bool:
        """Whether the shell is gone, also when another program has its process id."""
        if self._pid <= 0 or time.monotonic() < self._next_look:
            return False
        self._next_look = time.monotonic() + POLL_SECONDS
        return match(self._pid, self._identity, None).ended


__all__ = ["ShellProcess"]
