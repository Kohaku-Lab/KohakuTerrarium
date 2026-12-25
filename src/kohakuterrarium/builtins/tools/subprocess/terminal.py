"""Shell lines that share the terminal of KT: the ``!command`` of a user."""

import asyncio
import contextlib
import os
import signal
import subprocess
import sys
import uuid
from pathlib import Path
from typing import Any, NamedTuple

from kohakuterrarium.builtins.tools.subprocess.shell_utils import (
    finish_start,
    job_of,
    start_shell_in_job,
    terminate_process_tree,
)
from kohakuterrarium.builtins.tools.subprocess.with_window import with_window
from kohakuterrarium.computer.linux.hand.ending import readers_of
from kohakuterrarium.computer.windows.hand.programs.leaving import (
    with_their_launchers,
    with_what_they_started,
)
from kohakuterrarium.computer.windows.hand.programs.programs import Programs

# In the environment of everything one command starts (Linux, macOS).
_MARK = "KT_TERMINAL_COMMAND"
_POLL_SECONDS = 0.1


class TerminalCommand:
    """A shell line that stays in KT's own terminal, where ``sudo`` can ask.

    A process group of its own would freeze every program that reads the terminal,
    so what the line started is known by a mark in its environment. It has no other
    input than the terminal.
    """

    def __init__(self, process: asyncio.subprocess.Process, mark: str) -> None:
        self.process = process
        self._mark = mark
        # When each process of the command began, by its id.
        self._seen: dict[int, str] = {}

    @classmethod
    async def start(cls, line: str, **options: Any) -> "TerminalCommand":
        """Start ``line``; ``options`` are those of ``create_subprocess_shell``."""
        mark = f"{_MARK}={uuid.uuid4().hex}"
        options["stdin"] = subprocess.DEVNULL
        if sys.platform == "win32":
            starting = start_shell_in_job(line, options)
        else:
            name, _, value = mark.partition("=")
            options["env"] = {**(options.get("env") or os.environ), name: value}
            # The second line keeps the shell from becoming the only program it runs.
            starting = asyncio.create_subprocess_shell(f"{line}\nexit $?", **options)

        async def end(process: asyncio.subprocess.Process) -> None:
            await cls(process, mark).end()

        return cls(await finish_start(starting, end), mark)

    def runs(self) -> bool:
        """Whether anything the line started still runs."""
        if sys.platform == "win32":
            job = job_of(self.process)
            return job is not None and job.running() > 0
        return bool(self._running())

    async def end(self) -> list[str]:
        """End the line and what it started; a program with a window stays open, with
        all it started. The names of what goes on."""
        if sys.platform == "win32":
            return await self._end_in_job()
        running = self._running()
        shown = with_window(running.keys() - {self.process.pid})
        names = {running[pid].name for pid in shown}
        try:
            for wish, seconds in ((signal.SIGTERM, 3), (signal.SIGKILL, 2)):
                if not await self._ask(wish, seconds, shown):
                    return sorted(names)
        except asyncio.CancelledError:
            for pid in self._to_end(shown):
                _send(pid, signal.SIGKILL)
            raise
        return sorted(names | {one.name for one in self._to_end(shown).values()})

    async def _end_in_job(self) -> list[str]:
        job = job_of(self.process)
        shown = with_window(job.processes() - {self.process.pid}) if job else set()
        if not shown:
            await terminate_process_tree(self.process)
            return []
        programs = Programs()
        stay = with_their_launchers(programs, shown) - {self.process.pid}
        names = programs.names()
        for _ in range(int(5 / _POLL_SECONDS)):
            running = job.processes()
            stay = with_what_they_started(programs, stay) & running
            if running == stay:
                break
            for pid in running - stay:
                job.end(pid)
            await asyncio.sleep(_POLL_SECONDS)
        await self.process.wait()
        return sorted({names[pid] for pid in shown if pid in names})

    async def _ask(
        self, wish: signal.Signals, seconds: float, shown: set[int]
    ) -> dict[int, "_Process"]:
        """Send a signal to all but the programs in ``shown``, also to what starts
        meanwhile; what is left."""
        asked: set[int] = set()
        for _ in range(int(seconds / _POLL_SECONDS)):
            if not (running := self._to_end(shown)):
                break
            for pid in running.keys() - asked:
                _send(pid, wish)
            asked |= running.keys()
            await asyncio.sleep(_POLL_SECONDS)
        return self._to_end(shown)

    def _to_end(self, shown: set[int]) -> dict[int, "_Process"]:
        """What runs, without the programs in ``shown``, all they started, and what
        reads their output, as they would end without it."""
        running = self._running()
        stay = _with_children(running, shown & running.keys())
        stay |= readers_of(list(running.keys() - stay - {self.process.pid}), list(stay))
        return {pid: one for pid, one in running.items() if pid not in stay}

    def _running(self) -> dict[int, "_Process"]:
        """The processes of the command by id: marked, below one that is, or seen so
        before, as what ``sudo`` started is once ``sudo`` is gone."""
        known = _processes(self._mark)
        if not known and self.process.returncode is None:
            return {self.process.pid: _Process(os.getpid(), "sh", "", True)}
        ours = {pid for pid, one in known.items() if one.marked}
        ours |= {pid for pid, begun in self._seen.items() if _is(known.get(pid), begun)}
        if self.process.returncode is None:
            ours |= known.keys() & {self.process.pid}
        ours = _with_children(known, ours)
        self._seen |= {pid: known[pid].begun for pid in ours}
        return {pid: known[pid] for pid in ours}


class _Process(NamedTuple):
    parent: int
    name: str
    begun: str
    marked: bool


def _with_children(known: dict[int, _Process], found: set[int]) -> set[int]:
    """``found`` and everything below them."""
    while more := {pid for pid, one in known.items() if one.parent in found} - found:
        found = found | more
    return found


def _is(process: _Process | None, begun: str) -> bool:
    return process is not None and process.begun == begun


def _send(pid: int, wish: signal.Signals) -> None:
    with contextlib.suppress(ProcessLookupError, PermissionError):
        os.kill(pid, wish)


def _processes(mark: str) -> dict[int, _Process]:
    """Every process that runs, by id; ``mark`` is a line of its environment."""
    if not Path("/proc/self/environ").exists():
        return _listed_by_ps(mark)
    found = {}
    for folder in Path("/proc").iterdir():
        if not folder.name.isdigit():
            continue
        try:
            stat = (folder / "stat").read_text(errors="replace")
        except OSError:
            continue
        name = stat[stat.index("(") + 1 : stat.rindex(")")]
        state, parent, *more = stat[stat.rindex(")") + 1 :].split()
        try:
            marked = mark.encode() in (folder / "environ").read_bytes().split(b"\0")
        except OSError:
            marked = False
        if state not in "ZX":
            found[int(folder.name)] = _Process(int(parent), name, more[17], marked)
    return found


def _listed_by_ps(mark: str) -> dict[int, _Process]:
    """The same from the ``ps`` of macOS; nothing when it cannot tell."""
    columns = "pid=,ppid=,state=,lstart=,command="
    try:
        listed = subprocess.run(
            ["ps", "-A", "-E", "-ww", "-o", columns],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            env={**os.environ, "LC_ALL": "C"},
            check=False,
        )
    except OSError:
        return {}
    found = {}
    for line in listed.stdout.decode(errors="replace").splitlines():
        pid, parent, state, *more = line.split()
        begun, command = " ".join(more[:5]), more[5:]
        if not state.startswith("Z"):
            name = os.path.basename(command[0]) if command else pid
            found[int(pid)] = _Process(int(parent), name, begun, mark in command)
    return found
