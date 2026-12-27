"""What a command that has ended by itself left running, such as a server it started."""

import asyncio
import contextlib
import os
import signal
import subprocess
import sys
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from kohakuterrarium.utils.process.identity import Match, identity, is_running, match
from kohakuterrarium.utils.process.job import ProcessJob
from kohakuterrarium.utils.process.mark import end_marked, marked

_GRACE_SECONDS = 3.0
_KILL_SECONDS = 5.0
_LOOK_SECONDS = 0.05


class LeftBehind(Protocol):
    """The programs that go on; holding it ends nothing."""

    def runs(self) -> bool: ...

    async def end(self) -> bool:
        """End all of it; whether nothing runs any more."""
        ...

    def traces(self) -> "Traces":
        """What finds the programs again when this process is gone. Blocking."""
        ...


@dataclass(frozen=True)
class Traces:
    """Each process id with its identity, and the mark all of them have, if any."""

    processes: dict[int, str]
    mark: str = ""


def _known(pids: Iterable[int]) -> dict[int, str]:
    return {pid: who for pid in pids if (who := identity(pid)) is not None}


def _still(processes: dict[int, str]) -> list[int]:
    return [
        pid for pid, who in processes.items() if match(pid, who, None) is Match.SAME
    ]


class LeftInJob:
    """Windows: what still runs of the job of a command."""

    def __init__(self, job: ProcessJob) -> None:
        self._job = job

    def runs(self) -> bool:
        return self._job.running() > 0

    async def end(self) -> bool:
        self._job.terminate()
        return await _gone(self.runs, _KILL_SECONDS)

    def traces(self) -> Traces:
        return Traces(_known(self._job.processes()))


class LeftInGroup:
    """Elsewhere: what still runs of a command, by its process group and its mark.

    With the mark come the programs that made a session of their own. Blocking.
    """

    def __init__(self, group: int, mark: str = "") -> None:
        self._group = group
        self._mark = mark
        self._over = False
        self._marked = _known(marked(mark)) if mark else {}

    def runs(self) -> bool:
        return self._group_runs() or bool(_still(self._marked))

    def traces(self) -> Traces:
        found = _known(marked(self._mark)) if self._mark else {}
        return Traces({**self._marked, **found}, self._mark)

    def _group_runs(self) -> bool:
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
        ended = await self._end_group()
        if self._mark:
            ended = await asyncio.to_thread(end_marked, self._mark) and ended
        return ended

    async def _end_group(self) -> bool:
        for how, seconds in (
            (signal.SIGTERM, _GRACE_SECONDS),
            (getattr(signal, "SIGKILL", signal.SIGTERM), _KILL_SECONDS),
        ):
            if not self._group_runs():
                return True
            try:
                os.killpg(self._group, how)
            except ProcessLookupError:
                return True
            except PermissionError:
                return False
            if await _gone(self._group_runs, seconds):
                return True
        return False


class LeftEarlier:
    """What a KT that has ended knew of: only processes proven to be the same ones."""

    def __init__(self, traces: Traces) -> None:
        """Look what still runs, also of what they started since. Blocking."""
        self._mark = traces.mark
        there = marked(traces.mark) if traces.mark else set()
        still = {pid: traces.processes[pid] for pid in _still(traces.processes)}
        self._processes = {**_known(there), **still}
        if {os.getpid(), os.getppid()} & self._processes.keys():
            # The command started this KT itself, which nobody may end from here.
            self._processes = {}

    def runs(self) -> bool:
        return bool(_still(self._processes))

    def traces(self) -> Traces:
        return Traces(self._processes, self._mark)

    async def end(self) -> bool:
        await asyncio.to_thread(self._end)
        return await _gone(self.runs, _KILL_SECONDS)

    def _end(self) -> None:
        if self._mark:
            end_marked(self._mark)
        for pid in _still(self._processes):
            if sys.platform == "win32":
                subprocess.run(
                    ["taskkill", "/PID", str(pid), "/T", "/F"],
                    stdin=subprocess.DEVNULL,
                    capture_output=True,
                    creationflags=subprocess.CREATE_NO_WINDOW,
                )
            else:
                with contextlib.suppress(ProcessLookupError, PermissionError):
                    os.kill(pid, signal.SIGKILL)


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


async def _gone(runs: Callable[[], bool], seconds: float) -> bool:
    loop = asyncio.get_running_loop()
    until = loop.time() + seconds
    while runs():
        if loop.time() >= until:
            return False
        await asyncio.sleep(_LOOK_SECONDS)
    return True


def left_in(
    job: ProcessJob | None, command: int, mark: str | None
) -> LeftBehind | None:
    """What the ended command with the process id ``command`` left; None for nothing.

    ``job`` is its job on Windows, where nothing is known without one, ``mark`` its mark
    elsewhere. Blocking.
    """
    if sys.platform == "win32":
        left = LeftInJob(job) if job is not None else None
    else:
        left = LeftInGroup(command, mark or "")
    return left if left is not None and left.runs() else None


__all__ = ["LeftBehind", "LeftEarlier", "Traces", "left_in"]
