"""When the work on a task is over although something still runs in the background."""

import asyncio
import contextlib
import time
from collections.abc import Callable, Iterable, Mapping
from typing import TYPE_CHECKING

from kohakuterrarium.builtins.tools.subprocess.serving import only_waits

if TYPE_CHECKING:
    from kohakuterrarium.core.agent import Agent
    from kohakuterrarium.terrarium.creature.host import Creature

# So long a program has listened, with nobody connected, and written nothing before it
# counts as a server only.
QUIET_SECONDS = 60.0
# Two looks with more time than this between them do not belong together.
_APART_SECONDS = 30.0
# How long a message between two creatures may be on its way.
_DELIVERY_SECONDS = 0.1
# How long to wait before looking again whether a creature may read what waits for it.
_LATER_LOOK_SECONDS = 1.0
# How often work that waits for background jobs says so.
WAIT_NOTICE_SECONDS = 3600.0

# Is given a description of each job.
TellJobs = Callable[[list[str]], None]


class OnlyServers:
    """Tells an agent that waits when all its background jobs are servers without work.

    A server started for the task never reports back. Everything else, a build or a
    test run, is waited for, but the jobs ``earlier``, which ran before the task.
    ``tell`` hears which servers are left running.
    """

    def __init__(
        self, agent: "Agent", tell: TellJobs, earlier: frozenset[str] = frozenset()
    ) -> None:
        self._agent = agent
        self._tell = tell
        self._earlier = earlier
        self._since = self._last = 0.0
        self._written: dict[str, int] = {}
        self._servers: frozenset[str] = frozenset()

    @property
    def jobs(self) -> frozenset[str]:
        """The jobs that nobody waits for."""
        return self._servers | self._earlier

    def is_of(self, agent: "Agent") -> bool:
        """Whether these are the jobs of ``agent``."""
        return self._agent is agent

    async def only_earlier(self) -> bool:
        """Whether all that still runs was there before the task."""
        return self._agent.awaited_background <= self._earlier

    async def __call__(self) -> bool:
        """Whether the wait is over."""
        jobs = self._agent.awaited_background - self._earlier
        if jobs <= self._servers:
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
        self._servers = jobs
        self._tell(self._agent.describe_jobs(jobs))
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


class TeamAtRest:
    """Waits until none of ``members``, who may change, has anything left to do.

    What :class:`OnlyServers` leaves out is not waited for; ``tell`` is given to it, and
    of ``earlier`` the jobs that a member had before the task, by its id.
    """

    def __init__(
        self,
        members: "Callable[[], Iterable[Creature]]",
        tell: TellJobs,
        earlier: Mapping[str, frozenset[str]],
    ) -> None:
        self._members = members
        self._tell = tell
        self._earlier = earlier
        self._servers: dict[str, OnlyServers] = {}

    async def wait(self, on_wait: TellJobs) -> None:
        """Wait out the turns, messages and background jobs of every member."""
        while True:
            for member in list(self._members()):
                who = member.creature_id
                earlier = self._earlier.get(who, frozenset())
                enough = self._servers.setdefault(
                    who, OnlyServers(member.agent, self._tell, earlier)
                )
                await member.agent.wait_until_settled(
                    on_wait=on_wait,
                    wait_notice_every=WAIT_NOTICE_SECONDS,
                    enough=enough,
                )
            await asyncio.sleep(_DELIVERY_SECONDS)
            if all(map(self._has_settled, self._members())):
                # What waits in a channel is read now: nobody writes there any more.
                readers = [m.agent.reads_later.finish() for m in self._members()]
                left = [seconds for seconds in readers if seconds is not None]
                if not left:
                    return
                await asyncio.sleep(min([*left, _LATER_LOOK_SECONDS]))

    def _has_settled(self, member: "Creature") -> bool:
        """Whether ``member`` was waited for and has nothing left to do; one that joined
        meanwhile was not."""
        servers = self._servers.get(member.creature_id)
        return servers is not None and member.agent.settled_but_for(servers.jobs)


__all__ = ["WAIT_NOTICE_SECONDS", "OnlyServers", "TeamAtRest", "TellJobs"]
