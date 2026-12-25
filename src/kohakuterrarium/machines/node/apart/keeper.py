"""Keeps the node process of an account running and tells what it is doing."""

import asyncio
import contextlib
import time
from collections import Counter, deque
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

from kohakuterrarium.hosting.loop_watchdog import END_SECONDS, WatchdogSettings
from kohakuterrarium.hosting.node_stopped import NodeStoppedError
from kohakuterrarium.hosting.stopped_words import STOPPED_UNTIL
from kohakuterrarium.laboratory._internal.host import HostEngine
from kohakuterrarium.machines.node.apart.order import (
    AFTER_CRASH,
    AGAIN,
    FRESH,
    NodeOrder,
)
from kohakuterrarium.machines.node.apart.process import NodeProcess
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.timing.clock import Clock

logger = get_logger(__name__)

STARTING = "starting"
READY = "ready"
BUSY = "busy"
RESTARTING = "restarting"
STOPPED = "stopped"
ASLEEP = "asleep"

# A node that sent nothing for this long is at work on one thing.
BUSY_AFTER_SECONDS = 3.0
# So long after the time at which code of a package is ended, it hangs.
HANGS_AFTER_SECONDS = 10.0
# Of how many processes the log is shown: the one that crashed says why.
KEPT_LOGS = 3
CONNECT_SECONDS = 120.0
_LOOK_SECONDS = 0.02
STOP_SECONDS = 20.0
# One that hangs hardly ends in order.
STOP_HANGING_SECONDS = 3.0
# This many crashes in this time are one trouble.
MOST_CRASHES = 3
CRASH_WINDOW_SECONDS = 600.0
# How long it then stays stopped before each new try; the last one holds from there on.
PAUSES = (600.0, 3600.0)


# Told once of the boot id of a process that crashed or hung; gives the session files with a turn
# it had not ended.
AtWork = Callable[[str], set[str]]
# From the boot id of a process that ended, what it was doing, for the log.
WasDoing = Callable[[str], list[str]]


def nobody_at_work(_boot_id: str) -> set[str]:
    return set()


def nothing_known(_boot_id: str) -> list[str]:
    return []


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
    # When a stopped one is started again, as a time of day.
    next_try: float | None = None
    # Whether a busy one took so long that it may never answer again.
    hangs: bool = False


@dataclass
class _Crashes:
    """The crashes of the last minutes, and who was at work in them."""

    times: deque[float] = field(default_factory=deque)
    # Per session file, how often in a row the node ended while it worked.
    suspects: Counter = field(default_factory=Counter)
    # How often it was stopped for a while since a process lived long.
    pauses: int = 0

    def add(self, now: float, lived: float, at_work: set[str]) -> tuple[str, ...]:
        """Count a crash; gives the files that are not to be brought back after it."""
        if lived >= CRASH_WINDOW_SECONDS:
            self.pauses = 0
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
        """Whether it stops for a while: after a pause one quick end is enough."""
        return len(self.times) >= (1 if self.pauses else MOST_CRASHES)

    def pause(self) -> float:
        """The seconds until the next try."""
        self.pauses += 1
        self.times.clear()
        return PAUSES[min(self.pauses, len(PAUSES)) - 1]


def _clock_time(at: float) -> str:
    return time.strftime("%H:%M", time.localtime(at))


def _runs(task: asyncio.Task | None) -> bool:
    return task is not None and not task.done()


class NodeKeeper:
    """Starts the process, starts it again when it ends, and stops it.

    One that ends too often stays stopped for a while (:data:`PAUSES`) between tries.
    ``order`` makes what the next process is told, from why it starts and the session
    files that stay closed; ``at_work`` and ``was_doing`` run in a thread.
    """

    def __init__(
        self,
        laboratory: HostEngine,
        order: Callable[[str, tuple[str, ...]], Awaitable[NodeOrder]],
        *,
        at_work: AtWork = nobody_at_work,
        was_doing: WasDoing = nothing_known,
        clock: Clock | None = None,
    ) -> None:
        self._laboratory = laboratory
        self._order = order
        self._at_work = at_work
        self._was_doing = was_doing
        self._clock = clock or Clock()
        ends_after = WatchdogSettings.from_env().end_after or END_SECONDS
        self._hangs_after = ends_after + HANGS_AFTER_SECONDS
        self._status = NodeStatus()
        self._crashes = _Crashes()
        # Set when somebody starts a stopped one before its time.
        self._at_once = asyncio.Event()
        self._process: NodeProcess | None = None
        self._boot_id = ""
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
            return replace(
                self._status,
                state=BUSY,
                since=time.time() - silent,
                hangs=silent > self._hangs_after,
            )
        return self._status

    def start(self) -> None:
        """Start the process, also after it was stopped for its crashes."""
        if self._closed or _runs(self._restarting):
            return
        if _runs(self._keeping):
            if self._status.state == STOPPED:
                self._begin(STARTING)
                self._at_once.set()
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
        self._change(state=state, crashes=0, exit_code=None, left_out=(), next_try=None)

    @property
    def closes(self) -> bool:
        """Whether a node that is connected takes nothing new any more."""
        return self._closed or self._status.state in (RESTARTING, ASLEEP)

    async def ready(self) -> None:
        """Wait for a node that answers; raises while it is stopped.

        One that closes for a restart takes nothing new: the next one does. One that
        is asleep is started.
        """
        while self.closes or not self._laboratory.has_own_node:
            if self._closed:
                raise NodeStoppedError("KohakuTerrarium is closing.")
            if self._status.state == STOPPED:
                at = _clock_time(self._status.next_try)
                raise NodeStoppedError(STOPPED_UNTIL.format(time=at), time=at)
            self.wake()
            await self._ready.wait()
            await asyncio.sleep(_LOOK_SECONDS)

    async def restart(self) -> None:
        """End the process in order, and start another one.

        One that hangs is ended as it is: its turns wait for the user, as after a
        crash. A restart that is asked for while another runs is that one.
        """
        if not _runs(self._restarting):
            self._restarting = asyncio.create_task(self._restart())
        await asyncio.shield(self._restarting)

    async def _restart(self) -> None:
        async with self._ending:
            if self._closed:
                return
            hangs = self.status.hangs
            why = AGAIN if self._status.state == READY else self._why
            self._begin(RESTARTING)
            if hangs:
                why = AFTER_CRASH
                code = await self._end(STOP_HANGING_SECONDS)
                await asyncio.to_thread(self._at_work, self._boot_id)
                self._change(pid=None, exit_code=code)
            else:
                await self._end()
            if not self._closed:
                self._keeping = asyncio.create_task(self._keep(why))

    async def stop(self) -> None:
        """End the process for good, once its sessions are closed."""
        self._closed = True
        self._change(state=STOPPED, exit_code=None, next_try=None)
        async with self._ending:
            await self._end()

    async def _end(self, patience: float = STOP_SECONDS) -> int | None:
        """End the process; gives its exit code."""
        keeping, self._keeping = self._keeping, None
        if keeping is not None:
            keeping.cancel()
            await asyncio.gather(keeping, return_exceptions=True)
        process, self._process = self._process, None
        return None if process is None else await process.stop(patience)

    async def _keep(self, why: str) -> None:
        left_out: tuple[str, ...] = ()
        while True:
            self._why, begun = why, self._clock.now()
            try:
                order = await self._order(why, left_out)
                process = NodeProcess(order)
            except Exception:
                logger.warning("the node process cannot be started", exc_info=True)
                await self._stay_stopped(pid=None)
                continue
            self._process, self._boot_id = process, order.boot_id
            self.log_paths.append(process.log_path)
            self._change(pid=process.pid)
            code = await self._watch(process)
            self._why = why = AFTER_CRASH
            self._change(state=RESTARTING)
            at_work = await asyncio.to_thread(self._at_work, order.boot_id)
            now = self._clock.now()
            left_out = self._crashes.add(now, now - begun, at_work)
            # Whoever shows the state says it to the user: the page, or the terminal.
            logger.warning(
                "the node process ended",
                pid=process.pid,
                exit_code=code,
                was_doing=await self._doing(order.boot_id),
            )
            told = {
                "pid": None,
                "exit_code": code,
                "crashes": self._status.crashes + 1,
                "left_out": left_out or self._status.left_out,
            }
            if self._crashes.too_many:
                await self._stay_stopped(**told)
            else:
                self._change(state=RESTARTING, **told)

    async def _doing(self, boot_id: str) -> str:
        try:
            doing = await asyncio.to_thread(self._was_doing, boot_id)
            return ", ".join(doing) or "nothing known"
        except Exception as exc:  # noqa: BLE001 - the next process matters more
            return f"unknown ({exc})"

    async def _stay_stopped(self, **told: Any) -> None:
        """Hold the next start back until its time, or until somebody asks for it."""
        pause = self._crashes.pause()
        next_try = self._clock.now() + pause
        logger.warning("the node process is stopped", next_try=_clock_time(next_try))
        self._at_once.clear()
        self._change(state=STOPPED, next_try=next_try, **told)
        waiting = self._clock.wait_until(next_try, self._at_once)
        # A clock that is set back does not make it wait longer.
        with contextlib.suppress(asyncio.TimeoutError):
            await asyncio.wait_for(waiting, pause)
        if not self._at_once.is_set():
            self._change(state=STARTING, next_try=None, exit_code=None)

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
                logger.warning("the node process does not connect", pid=process.pid)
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
    "WasDoing",
    "nobody_at_work",
    "nothing_known",
]
