"""When a run without a person is over although something still runs in the background."""

import asyncio
import contextlib
import sys
import time
from typing import TYPE_CHECKING

from kohakuterrarium.builtins.tools.subprocess.serving import only_waits
from kohakuterrarium.cli.words import say

if TYPE_CHECKING:
    from kohakuterrarium.core.agent import Agent

# So long a program has listened, with nobody connected, and written nothing before it
# counts as a server only.
QUIET_SECONDS = 60.0
# Two looks with more time than this between them do not belong together.
_APART_SECONDS = 30.0


class OnlyServers:
    """Tells an agent that waits when all its background jobs are servers without work.

    A server started for the task never reports back. Everything else, a build or a
    test run, is waited for. ``can_be_told``: the command has the option to wait.
    """

    def __init__(self, agent: "Agent", *, can_be_told: bool = False) -> None:
        self._agent = agent
        self._can_be_told = can_be_told
        self._since = self._last = 0.0
        self._written: dict[str, int] = {}
        self.jobs: frozenset[str] = frozenset()

    async def __call__(self) -> bool:
        """Whether the wait is over; says on stderr which jobs end with it."""
        jobs = self._agent.awaited_background
        if jobs and jobs == self.jobs:
            return True
        now = time.monotonic()
        if now - self._last > _APART_SECONDS:
            self._since = now
        self._last = now
        before = self._written
        self._written = await asyncio.to_thread(self._output_of_servers, jobs)
        if not jobs or self._written != before or self._written.keys() != jobs:
            self._since = now
            return False
        if now - self._since < QUIET_SECONDS:
            return False
        self.jobs = jobs
        text = (
            "Still running, but only waiting for requests: {jobs}. The run does not "
            "wait for it and ends it."
        )
        names = ", ".join(self._agent.describe_jobs(jobs))
        print(say(text, jobs=names), file=sys.stderr)
        if self._can_be_told:
            print(say("To wait for it: --task-background-wait inf"), file=sys.stderr)
        return True

    def _output_of_servers(self, jobs: frozenset[str]) -> dict[str, int]:
        """How much each of the ``jobs`` that only waits has written."""
        executor = self._agent.executor
        found: dict[str, int] = {}
        for job in jobs:
            process, status = executor.process_of(job), executor.get_status(job)
            file = status.output_file if status is not None else None
            if process is None or file is None or not only_waits(process):
                continue
            with contextlib.suppress(OSError):
                found[job] = file.stat().st_size
        return found


__all__ = ["OnlyServers"]
