"""What a command that has ended by itself left running, such as a server it started."""

import asyncio
import os
import signal
import sys
from pathlib import Path
from typing import Protocol

from kohakuterrarium.utils.process.identity import is_running
from kohakuterrarium.utils.process.job import ProcessJob

_GRACE_SECONDS = 3.0
_KILL_SECONDS = 5.0
_LOOK_SECONDS = 0.05


class LeftBehind(Protocol):
    """The programs that go on; holding it ends nothing."""

    def runs(self) -> bool: ...

    async def end(self) -> bool:
        """End all of it; whether nothing runs any more."""
        ...


class LeftInJob:
    """Windows: what still runs of the job of a command."""

    def __init__(self, job: ProcessJob) -> None:
        self._job = job

    def runs(self) -> bool:
        return self._job.running() > 0

    async def end(self) -> bool:
        self._job.terminate()
        return await _gone(self, _KILL_SECONDS)


class LeftInGroup:
    """Elsewhere: what still runs of the process group ``group`` of a command.

    A program that made a session of its own is not among it.
    """

    def __init__(self, group: int) -> None:
        self._group = group
        self._over = False

    def runs(self) -> bool:
        if self._over:
            return False
        try:
            os.killpg(self._group, 0)
        except ProcessLookupError:
            self._over = True
        except PermissionError:
            pass
        # The command itself has ended, so its number is free only once the group is
        # empty: a process with it leads a group of somebody else.
        self._over = self._over or is_running(self._group) or _only_ended(self._group)
        return not self._over

    async def end(self) -> bool:
        for how, seconds in (
            (signal.SIGTERM, _GRACE_SECONDS),
            (getattr(signal, "SIGKILL", signal.SIGTERM), _KILL_SECONDS),
        ):
            if not self.runs():
                return True
            try:
                os.killpg(self._group, how)
            except ProcessLookupError:
                return True
            except PermissionError:
                return False
            if await _gone(self, seconds):
                return True
        return False


def _only_ended(group: int) -> bool:
    """Linux: whether nobody collected the processes of ``group``, which have all ended.

    That is so where KT is the first program of a container.
    """
    if not sys.platform.startswith("linux"):
        return False
    states = []
    for stat in Path("/proc").glob("[0-9]*/stat"):
        try:
            # The name of the program, in brackets, may hold spaces and brackets.
            state, _, its_group = stat.read_bytes().rpartition(b")")[2].split()[:3]
        except (OSError, ValueError):
            continue
        if int(its_group) == group:
            states.append(state)
    return bool(states) and all(state in (b"Z", b"X") for state in states)


async def _gone(left: LeftBehind, seconds: float) -> bool:
    loop = asyncio.get_running_loop()
    until = loop.time() + seconds
    while left.runs():
        if loop.time() >= until:
            return False
        await asyncio.sleep(_LOOK_SECONDS)
    return True


def left_in(job: ProcessJob | None, command: int) -> LeftBehind | None:
    """What the ended command with the process id ``command`` left; None for nothing.

    ``job`` is its job on Windows, where nothing is known without one.
    """
    if sys.platform == "win32":
        left = LeftInJob(job) if job is not None else None
    else:
        left = LeftInGroup(command)
    return left if left is not None and left.runs() else None


__all__ = ["LeftBehind", "left_in"]
