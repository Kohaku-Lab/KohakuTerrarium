"""One address from its opening to its end: started, checked, watched, closed."""

import asyncio
from collections.abc import Awaitable, Callable
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

from starlette.types import ASGIApp

from kohakuterrarium.api._io_executor import run_in_io_executor
from kohakuterrarium.api.remote_access.audience import Audience, State
from kohakuterrarium.api.remote_access.check.outside import Outcome
from kohakuterrarium.api.remote_access.entrance.address import Address
from kohakuterrarium.api.remote_access.entrance.connections import (
    ADDRESS_CLOSED,
    ENTRANCE_CLOSED,
)
from kohakuterrarium.api.remote_access.entrance.gate import EntranceGate
from kohakuterrarium.api.remote_access.ways.base import Line, Way, WayError
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.file.lock import FileLock, FileLockBusy
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.api.remote_access.entrance.listener import Listener

new_listener = deferred("kohakuterrarium.api.remote_access.entrance.listener:Listener")

logger = get_logger(__name__)

Check = Callable[[str, Callable[[str], str]], Awaitable[Outcome]]


@dataclass(frozen=True)
class Timing:
    """How long the switch waits for what, in seconds."""

    recheck: float = 30 * 60
    first_answer: float = 60
    retry: float = 1
    longest_retry: float = 30
    again: float = 15
    longest_again: float = 300
    goodbye: float = 0.3
    look: float = 3


# What may be over soon: the network comes back, or another server lets go.
_PASSING = frozenset(
    {
        "entrance_stopped",
        "ngrok_refused",
        "open_elsewhere",
        "openai_unreachable",
        "tunnel_client_silent",
        "tunnel_ended",
        "tunnel_failed",
        "unreachable",
    }
)


def way_lock(folder: Path, way: Way) -> FileLock | None:
    """Held while a way that opens again by itself is open; None for the others."""
    return FileLock(folder / f"{way.id}.lock") if way.reopens else None


@dataclass(frozen=True)
class Entrance:
    """The gate of one opening, and the app its socket serves."""

    gate: EntranceGate
    app: ASGIApp


class Opening:
    """A way that is open, or was, for one audience or for both."""

    def __init__(
        self,
        way: Way,
        *,
        entrance: Callable[["Opening"], Entrance],
        folder: Path,
        timing: Timing,
        check: Check,
        changed: Callable[[], None],
        shared: Callable[[], bool] = lambda: False,
    ) -> None:
        self.way = way
        self.state: State = "closed"
        self.origin: str | None = None
        # Why it is closed, when nobody asked for that.
        self.reason: str | None = None
        self.detail = ""
        self.audiences: list[Audience] = []
        self._entrance = entrance
        self._folder = folder
        self._timing = timing
        self._check = check
        self._changed = changed
        self._shared = shared
        # Whether another program had the address open when somebody looked last.
        self._was_shared = False
        self._welcomed: list[Audience] = []
        self.gate: EntranceGate | None = None
        self._line: Line | None = None
        self._running: asyncio.Task[None] | None = None
        # Set to try a lost address again at once.
        self._now = asyncio.Event()

    @property
    def is_running(self) -> bool:
        return self._running is not None and not self._running.done()

    @property
    def place(self) -> str | None:
        """What the address is to those who were allowed there."""
        return self._line.place if self._line else None

    @property
    def _kept(self) -> bool:
        """Whether it opens again by itself, for any audience."""
        return any(a.remembered.get() == self.way.id for a in self.audiences)

    def start(self) -> None:
        self.reason, self.detail = None, ""
        self._set_state("opening")
        self._running = asyncio.create_task(self._hold())

    async def join(self, audience: Audience) -> None:
        """Let one more audience in; at once when the address is checked already."""
        self.audiences.append(audience)
        self._now.set()
        if self.state == "open":
            await self._welcome()
            self._let_in(True)

    async def part(self, audience: Audience) -> None:
        """Close for one audience while another one stays."""
        self.audiences.remove(audience)
        self._let_in(self.state == "open")
        if audience in self._welcomed:
            self._welcomed.remove(audience)
        await self._say_goodbye([audience], ADDRESS_CLOSED)
        await audience.gone(self._lost_place())

    async def stop(self) -> None:
        if self._running is not None:
            self._running.cancel()
            await asyncio.gather(self._running, return_exceptions=True)
            self._running = None
            # A run that is stopped before its first step never says so itself.
            self._set_state("closed")

    async def _hold(self) -> None:
        """Keep the way open; a remembered one is opened again when it was lost."""
        # Two servers with one fixed address would share out its visitors.
        way = self.way
        lock = way_lock(self._folder, way)
        looking = asyncio.create_task(self._look_for_another())
        pause = self._timing.again
        try:
            while True:
                self.reason = await self._run(lock)
                logger.info("Use from outside closed", way=way.id, reason=self.reason)
                if self.reason not in _PASSING or not self._kept:
                    ends = (audience.closed() for audience in self.audiences)
                    # Closing it meanwhile must not cut this off.
                    await asyncio.shield(asyncio.gather(*ends, return_exceptions=True))
                    return
                pause = self._timing.again if self._welcomed else pause
                self._welcomed = []
                for audience in self.audiences:
                    audience.asked = False
                self._now.clear()
                self._set_state("waiting")
                with suppress(asyncio.TimeoutError):
                    await asyncio.wait_for(self._now.wait(), pause)
                pause = min(pause * 2, self._timing.longest_again)
                self.reason, self.detail = None, ""
                self._set_state("opening")
        finally:
            looking.cancel()
            if lock is not None:
                lock.release()
            self._set_state("closed")

    async def _look_for_another(self) -> None:
        """Say so when another program starts or stops having the address open."""
        while True:
            self._note_shared(await run_in_io_executor(self._shared))
            await asyncio.sleep(self._timing.look)

    def is_shared(self) -> bool:
        """Whether another program has the address open now; who hears it also hears
        when that is over."""
        self._note_shared(now := self._shared())
        return now

    def _note_shared(self, now: bool) -> None:
        if now != self._was_shared:
            self._was_shared = now
            self._changed()

    async def _run(self, lock: FileLock | None) -> str:
        """Open the way once; returns why it closed."""
        way, reason = self.way, "failed"
        listener: Listener | None = None
        self._line = None
        entrance = self._entrance(self)
        gate = self.gate = entrance.gate
        self._let_in(False)
        try:
            if lock is not None:
                lock.acquire()
            listener = new_listener(entrance.app, *way.listen_at())
            await listener.start()
            self._line = await way.connect(listener)
            reason = await self._watch(gate, listener, self._line)
        except FileLockBusy:
            reason = "open_elsewhere"
        except WayError as exc:
            logger.warning("Way not opened", way=way.id, error=str(exc))
            reason, self.detail = exc.reason, exc.shown
        except Exception:
            logger.exception("Use from outside failed", way=way.id)
        finally:
            self._let_in(False)
            gate.closing = True
            try:
                code = ENTRANCE_CLOSED if way.reopens and self._kept else ADDRESS_CLOSED
                await self._say_goodbye(self.audiences, code)
            finally:
                await self._shut(listener)
                self.origin = None
        return reason

    async def _say_goodbye(self, audiences: list[Audience], code: int) -> None:
        """Tell the open pages, while the tunnel still leads to them, whether to wait."""
        pause = self._timing.goodbye
        for audience in audiences:
            # A device that takes nothing more does not hold up the closing.
            with suppress(asyncio.TimeoutError):
                if await asyncio.wait_for(audience.say_goodbye(code), pause * 2):
                    await asyncio.sleep(pause)

    async def _shut(self, listener: "Listener | None") -> None:
        """Close the tunnel, then the entrance: a tunnel never leads to a free port."""
        place = self._lost_place()
        try:
            if self._line is not None:
                await self._line.close()
        finally:
            self._line = None
            try:
                for audience in self.audiences:
                    await audience.gone(place)
            finally:
                if listener is not None:
                    await listener.stop()

    def _lost_place(self) -> str | None:
        """The address, when it is one that never comes back."""
        temporary = self._line is not None and self.way.temporary
        return self._line.place if temporary else None

    async def _watch(self, gate: EntranceGate, listener: "Listener", line: Line) -> str:
        """Check the address again and again; returns why the way has to close."""
        loop = asyncio.get_running_loop()
        gate.address = Address(line.origin, line.place)
        self.origin = line.origin
        self._set_state("checking")
        ended = asyncio.create_task(_first_end(listener, line))
        deadline = loop.time() + self._timing.first_answer
        retry = self._timing.retry
        verified = False
        try:
            while True:
                outcome = await _unless(ended, self._look(gate, line))
                if ended.done():
                    return ended.result()
                if outcome == "open":
                    logger.error("KT got in unpaired; closing", address=line.origin)
                    for audience in self.audiences:
                        audience.remembered.forget()
                    return "not_protected"
                if outcome == "blocked":
                    pause, retry = self._timing.recheck, self._timing.retry
                    await self._welcome()
                    verified = True
                    self._let_in(True)
                    self._set_state("open")
                else:
                    if not verified and loop.time() > deadline:
                        return "unreachable"
                    self._let_in(False)
                    self._set_state("checking")
                    pause, retry = retry, min(retry * 2, self._timing.longest_retry)
                await _unless(ended, line.changed.wait(), timeout=pause)
                if ended.done():
                    return ended.result()
                if line.changed.is_set():
                    line.changed.clear()
                    self._let_in(False)
                    self._set_state("checking")
        finally:
            ended.cancel()

    async def _look(self, gate: EntranceGate, line: Line) -> Outcome:
        """Whether the address leads here, and lets nobody in who was not allowed."""
        if not await line.is_reached():
            return "unreachable"
        return await self._check(line.origin, gate.proof)

    async def _welcome(self) -> None:
        """Tell every audience that did not hear it yet that the address works."""
        for audience in list(self.audiences):
            if audience in self._welcomed:
                continue
            self._welcomed.append(audience)
            if self.way.reopens:
                audience.remembered.keep(self.way.id)
            asked, audience.asked = audience.asked, False
            await audience.welcome(asked)

    def _let_in(self, pairing: bool) -> None:
        if self.gate is not None:
            self.gate.for_devices = any(a.wants_kt for a in self.audiences)
            self.gate.pairing_open = pairing and self.gate.for_devices

    def _set_state(self, state: State) -> None:
        if state != self.state:
            self.state = state
            self._changed()


async def _first_end(listener: "Listener", line: Line) -> str:
    """Why the entrance or the way to it ended, whichever comes first."""
    stopped = asyncio.create_task(listener.wait_stopped())
    ended = asyncio.create_task(line.wait_ended())
    try:
        await asyncio.wait({stopped, ended}, return_when=asyncio.FIRST_COMPLETED)
        return ended.result() if ended.done() else "entrance_stopped"
    finally:
        stopped.cancel()
        ended.cancel()


async def _unless(
    ended: asyncio.Task[str], work: Awaitable[Any], *, timeout: float | None = None
) -> Any:
    """The result of ``work``; None when the way ended or the time is over first."""
    task = asyncio.ensure_future(work)
    try:
        await asyncio.wait(
            {task, ended}, timeout=timeout, return_when=asyncio.FIRST_COMPLETED
        )
        return task.result() if task.done() else None
    finally:
        task.cancel()


__all__ = ["Check", "Entrance", "Opening", "Timing", "way_lock"]
