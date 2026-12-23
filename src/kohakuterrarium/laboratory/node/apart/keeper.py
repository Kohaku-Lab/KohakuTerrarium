"""Keeps the node process of an account running and tells what it is doing."""

import asyncio
import time
from collections import Counter, deque
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

from kohakuterrarium.errors import KTError
from kohakuterrarium.laboratory._internal.host import HostEngine
from kohakuterrarium.laboratory.node.apart.order import (
    AFTER_CRASH,
    AGAIN,
    FRESH,
    NodeOrder,
)
from kohakuterrarium.laboratory.node.apart.process import NodeProcess
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

STARTING = "starting"
READY = "ready"
BUSY = "busy"
RESTARTING = "restarting"
STOPPED = "stopped"
ASLEEP = "asleep"

# A node that sent nothing for this long is at work on one thing.
BUSY_AFTER_SECONDS = 3.0
# Of how many processes the log is shown: the one that crashed says why.
KEPT_LOGS = 3
CONNECT_SECONDS = 120.0
_LOOK_SECONDS = 0.02
STOP_SECONDS = 20.0
# This many crashes in this time are one trouble.
MOST_CRASHES = 3
CRASH_WINDOW_SECONDS = 600.0


# From the boot id of a process, the session files with a turn it had not ended.
AtWork = Callable[[str], set[str]]


def nobody_at_work(_boot_id: str) -> set[str]:
    return set()


class NodeStoppedError(KTError, RuntimeError):
    """The node of this computer ended again and again and waits to be started."""


@dataclass(frozen=True)
class NodeStatus:
    """What the page shows of the node; ``since`` is a time of day."""

    state: str = ASLEEP
    since: float = field(default_factory=time.time)
    pid: int | None = None
    crashes: int = 0
    exit_code: int | None = None
    # The sessions that were not brought back last, because the node ended in them.
    left_out: tuple[str, ...] = ()


@dataclass
class _Crashes:
    """The crashes of the last minutes, and who was at work in them."""

    times: deque[float] = field(default_factory=deque)
    # Per session file, how often in a row the node ended while it worked.
    suspects: Counter = field(default_factory=Counter)

    def add(self, at_work: set[str]) -> tuple[str, ...]:
        """Count a crash; gives the files that are not to be brought back after it."""
        now = time.monotonic()
        self.times.append(now)
        while now - self.times[0] > CRASH_WINDOW_SECONDS:
            self.times.popleft()
        self.suspects = Counter({one: self.suspects[one] + 1 for one in at_work})
        found = {one for one, n in self.suspects.items() if n >= MOST_CRASHES}
        if found:
            # Without them the node gets its chances back, and so do they once opened.
            self.times.clear()
            self.suspects -= Counter(dict.fromkeys(found, MOST_CRASHES))
        return tuple(sorted(found))

    @property
    def too_many(self) -> bool:
        return len(self.times) >= MOST_CRASHES


def _runs(task: asyncio.Task | None) -> bool:
    return task is not None and not task.done()


class NodeKeeper:
    """Starts the process, starts it again when it ends, and stops it.

    ``order`` makes what the next process is told, from why it starts and the session
    files that stay closed; ``at_work`` runs in a thread.
    """

    def __init__(
        self,
        laboratory: HostEngine,
        order: Callable[[str, tuple[str, ...]], Awaitable[NodeOrder]],
        *,
        at_work: AtWork = nobody_at_work,
    ) -> None:
        self._laboratory = laboratory
        self._order = order
        self._at_work = at_work
        self._status = NodeStatus()
        self._crashes = _Crashes()
        self._process: NodeProcess | None = None
        self._keeping: asyncio.Task | None = None
        self._restarting: asyncio.Task | None = None
        # Held while a process is ended; nothing starts once it is closed.
        self._ending = asyncio.Lock()
        self._closed = False
        # Why the next process starts, unless the one before was ready.
        self._why = FRESH
        self._ready = asyncio.Event()
        # The log files of the last processes, the newest last.
        self.log_paths: deque[Path] = deque(maxlen=KEPT_LOGS)
        # Called with the status whenever it changes, except between ready and busy.
        self.on_change: list[Callable[[NodeStatus], Any]] = []

    @property
    def status(self) -> NodeStatus:
        """What the node does now; a node that is not heard is busy."""
        silent = self._laboratory.silence_of_own_node()
        if self._status.state == READY and silent > BUSY_AFTER_SECONDS:
            return replace(self._status, state=BUSY, since=time.time() - silent)
        return self._status

    def start(self) -> None:
        """Start the process, also after it was stopped for its crashes."""
        if self._closed or _runs(self._keeping) or _runs(self._restarting):
            return
        if self._status.state == ASLEEP:
            self._restarting = asyncio.create_task(self._start_after_sleep())
            return
        self._begin(STARTING)
        self._keeping = asyncio.create_task(self._keep(self._why))

    async def sleep(self) -> bool:
        """End the process in order until somebody needs it; False when it is not ready.

        The next one brings its sessions back.
        """
        async with self._ending:
            if self._closed or self._status.state != READY or _runs(self._restarting):
                return False
            self._why = AGAIN
            self._change(state=ASLEEP)
            await self._end()
            if not self._closed:
                self._change(pid=None)
            return True

    def wake(self) -> None:
        """Start the process again when it is asleep."""
        if self._status.state == ASLEEP:
            self.start()

    async def _start_after_sleep(self) -> None:
        async with self._ending:
            if not self._closed:
                self._begin(STARTING)
                self._keeping = asyncio.create_task(self._keep(self._why))

    def _begin(self, state: str) -> None:
        self._crashes = _Crashes()
        self._change(state=state, crashes=0, exit_code=None, left_out=())

    @property
    def closes(self) -> bool:
        """Whether a node that is connected takes nothing new any more."""
        return self._closed or self._status.state in (RESTARTING, ASLEEP)

    async def ready(self) -> None:
        """Wait for a node that answers; raises when it waits to be started.

        One that closes for a restart takes nothing new: the next one does. One that
        is asleep is started.
        """
        while self.closes or not self._laboratory.has_own_node:
            if self._closed:
                raise NodeStoppedError("KohakuTerrarium is closing.")
            if self._status.state == STOPPED:
                raise NodeStoppedError(
                    "The part of KohakuTerrarium that runs the creatures is stopped, "
                    "because it kept ending. Start it again from the page or restart KT."
                )
            self.wake()
            await self._ready.wait()
            await asyncio.sleep(_LOOK_SECONDS)

    async def restart(self) -> None:
        """End the process in order, and start another one.

        One that is asked for while another runs is that one.
        """
        if not _runs(self._restarting):
            self._restarting = asyncio.create_task(self._restart())
        await asyncio.shield(self._restarting)

    async def _restart(self) -> None:
        async with self._ending:
            if self._closed:
                return
            why = AGAIN if self._status.state == READY else self._why
            self._begin(RESTARTING)
            await self._end()
            if not self._closed:
                self._keeping = asyncio.create_task(self._keep(why))

    async def stop(self) -> None:
        """End the process for good, once its sessions are closed."""
        self._closed = True
        self._change(state=STOPPED, exit_code=None)
        async with self._ending:
            await self._end()

    async def _end(self) -> None:
        keeping, self._keeping = self._keeping, None
        if keeping is not None:
            keeping.cancel()
            await asyncio.gather(keeping, return_exceptions=True)
        process, self._process = self._process, None
        if process is not None:
            await process.stop(STOP_SECONDS)

    async def _keep(self, why: str) -> None:
        left_out: tuple[str, ...] = ()
        while True:
            self._why = why
            try:
                order = await self._order(why, left_out)
                process = NodeProcess(order)
            except Exception:
                logger.exception("the node process cannot be started")
                self._change(state=STOPPED, pid=None)
                return
            self._process = process
            self.log_paths.append(process.log_path)
            self._change(pid=process.pid)
            code = await self._watch(process)
            self._why = why = AFTER_CRASH
            self._change(state=RESTARTING)
            at_work = await asyncio.to_thread(self._at_work, order.boot_id)
            left_out = self._crashes.add(at_work)
            logger.error(
                "the node process ended",
                pid=process.pid,
                exit_code=code,
                at_work=len(at_work),
            )
            self._change(
                state=STOPPED if self._crashes.too_many else RESTARTING,
                pid=None,
                exit_code=code,
                crashes=self._status.crashes + 1,
                left_out=left_out or self._status.left_out,
            )
            if self._crashes.too_many:
                return

    async def _watch(self, process: NodeProcess) -> int:
        """Wait until a process ends; gives its exit code."""
        coming = asyncio.ensure_future(self._laboratory.own_node_joined())
        try:
            await asyncio.wait(
                {coming, process.ended},
                timeout=CONNECT_SECONDS,
                return_when=asyncio.FIRST_COMPLETED,
            )
            if coming.done():
                self._change(state=READY)
            elif not process.ended.done():
                logger.error("the node process does not connect", pid=process.pid)
                return await process.stop(0)
            return await asyncio.shield(process.ended)
        finally:
            coming.cancel()

    def _change(self, **now: Any) -> None:
        if now.get("state", self._status.state) != self._status.state:
            now["since"] = time.time()
        self._status = replace(self._status, **now)
        if self._status.state in (READY, STOPPED, ASLEEP):
            self._ready.set()
        else:
            self._ready.clear()
        for tell in self.on_change:
            try:
                tell(self._status)
            except Exception:
                logger.exception("the state of the node was not passed on")


__all__ = [
    "ASLEEP",
    "AtWork",
    "BUSY",
    "READY",
    "RESTARTING",
    "STARTING",
    "STOPPED",
    "NodeKeeper",
    "NodeStatus",
    "NodeStoppedError",
    "nobody_at_work",
]
