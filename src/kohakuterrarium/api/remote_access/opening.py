"""One address from its opening to its end: started, watched, closed."""

import asyncio
from collections.abc import Callable, Coroutine
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

from starlette.datastructures import Headers
from starlette.types import ASGIApp, Receive, Scope, Send

from kohakuterrarium.api._io_executor import run_in_io_executor
from kohakuterrarium.api.remote_access.audience import Audience, State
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
until_free = deferred("kohakuterrarium.api.remote_access.entrance.listener:until_free")

logger = get_logger(__name__)


@dataclass(frozen=True)
class Timing:
    """How long the switch waits for what, in seconds."""

    again: float = 15
    longest_again: float = 300
    goodbye: float = 0.3
    look: float = 3
    port: float = 3


# What may be over soon: the network comes back, or another server lets go.
PASSING = frozenset(
    {
        "entrance_stopped",
        "network_changed",
        "ngrok_refused",
        "no_network",
        "open_elsewhere",
        "openai_unreachable",
        "tunnel_client_silent",
        "tunnel_ended",
        "tunnel_failed",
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
    """A way that is open, or was, for one audience or for several."""

    def __init__(
        self,
        way: Way,
        *,
        entrance: Callable[["Opening"], Entrance],
        folder: Path,
        timing: Timing,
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
        # Those for whom somebody pressed Open, until the address leads here.
        self._asked: set[Audience] = set()
        self._entrance = entrance
        self._folder = folder
        self._timing = timing
        self._changed = changed
        self._shared = shared
        # Whether another program had the address open when somebody looked last.
        self._was_shared = False
        self._welcomed: list[Audience] = []
        self.gate: EntranceGate | None = None
        self._line: Line | None = None
        self._running: asyncio.Task[None] | None = None
        # Whether somebody pressed Open, and whether it opens again after its end.
        self._by_hand = False
        self._comes_back = True
        # Set to try a lost address again at once.
        self._now = asyncio.Event()

    @property
    def is_running(self) -> bool:
        return self._running is not None and not self._running.done()

    @property
    def is_open(self) -> bool:
        """Whether somebody comes in here, or may again without anybody's help."""
        return self.state != "closed" and self.reason != "open_elsewhere"

    @property
    def place(self) -> str | None:
        """What the address is to those who were allowed there."""
        return self._line.place if self._line else None

    @property
    def _kept(self) -> bool:
        """Whether it opens again by itself, for any audience."""
        return any(self._is_kept_for(audience) for audience in self.audiences)

    def _is_kept_for(self, audience: Audience) -> bool:
        return self.way.id in audience.remembered.all()

    def admit(self, audience: Audience, asked: bool) -> None:
        """Open for one more audience; ``asked`` says that somebody pressed Open."""
        self.audiences.append(audience)
        if asked:
            self._asked.add(audience)

    def start(self) -> None:
        self._by_hand = bool(self._asked)
        self.reason, self.detail = None, ""
        self._set_state("opening")
        self._running = asyncio.create_task(self._hold())

    async def join(self, audience: Audience, asked: bool) -> None:
        """Let one more audience in; at once when the address works already."""
        self.admit(audience, asked)
        self._now.set()
        self._let_in()
        if self.state == "open":
            await self._welcome()

    async def part(self, audience: Audience) -> None:
        """Close for one audience while another one stays."""
        self.audiences.remove(audience)
        self._let_in()
        self._asked.discard(audience)
        if audience in self._welcomed:
            self._welcomed.remove(audience)
        await self._say_goodbye([audience], ADDRESS_CLOSED)
        await audience.gone(self, self._lost_place())

    async def stop(self, *, comes_back: bool) -> None:
        """End it; the open pages wait for it when it ``comes_back`` by itself."""
        self._comes_back = comes_back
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
        pause, waited = self._timing.again, False
        try:
            while True:
                self.reason = await self._run(lock)
                logger.info("Use from outside closed", way=way.id, reason=self.reason)
                if self.reason not in PASSING or not self._kept:
                    if waited and self.reason == "open_elsewhere":
                        # Closed at the server that has it, before that let go.
                        self.reason = None
                    await self._end(self.audiences)
                    return
                pause = self._timing.again if self._welcomed else pause
                self._welcomed = []
                # It is not open yet for somebody who pressed Open: that still holds.
                self._asked = {a for a in self._asked if not self._is_kept_for(a)}
                self._now.clear()
                self._set_state("waiting")
                with suppress(asyncio.TimeoutError):
                    await asyncio.wait_for(self._now.wait(), pause)
                await self._leave_out_closed()
                if not self.audiences:
                    self.reason, self.detail = None, ""
                    return
                waited = True
                pause = min(pause * 2, self._timing.longest_again)
                self.reason, self.detail = None, ""
                self._set_state("opening")
        finally:
            looking.cancel()
            if lock is not None:
                lock.release()
            self._set_state("closed")

    async def _leave_out_closed(self) -> None:
        """Open no more for those for whom somebody closed it at another server of the
        folder meanwhile."""
        wanted = [a for a in self.audiences if a in self._asked or self._is_kept_for(a)]
        closed = [a for a in self.audiences if a not in wanted]
        # At once: the switch may let one of them in again while the others are told.
        self.audiences[:] = wanted
        for audience in closed:
            audience.leave(self.way.id)
        self._let_in()
        if closed:
            await self._end(closed)
            self._changed()

    async def _end(self, audiences: list[Audience]) -> None:
        """It does not open again by itself for them; closing it meanwhile must not cut
        this off."""
        ends = (audience.closed(self) for audience in audiences)
        await asyncio.shield(asyncio.gather(*ends, return_exceptions=True))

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
        way, reason, beside = self.way, "failed", False
        listener: Listener | None = None
        self._line = None
        entrance = self._entrance(self)
        gate = self.gate = entrance.gate
        self._let_in()
        try:
            if lock is not None:
                beside = not self._take(lock)
            host, *ports = way.listen_at()
            if not beside:
                await until_free(host, ports[0], self._timing.port)
            listener = new_listener(
                self._hearing(entrance), host, *ports, beside=beside
            )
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
            gate.closing = True
            try:
                again = self._comes_back and way.reopens and self._kept
                code = ENTRANCE_CLOSED if again else ADDRESS_CLOSED
                await self._say_goodbye(self.audiences, code)
            finally:
                await self._shut(listener)
                self.origin = None
        return reason

    def _take(self, lock: FileLock) -> bool:
        """Keep other servers from the address; False when one has it and this one opens
        beside it. That needs a port of its own, which an address without a setup has,
        and somebody who opens it by hand."""
        try:
            lock.acquire()
        except FileLockBusy:
            if self.way.setup is not None or not self._by_hand:
                raise
        return lock.held

    async def _say_goodbye(self, audiences: list[Audience], code: int) -> None:
        """Tell the open pages, while the tunnel still leads to them, whether to wait."""
        pause = self._timing.goodbye
        for audience in audiences:
            # A device that takes nothing more does not hold up the closing.
            with suppress(asyncio.TimeoutError):
                if await asyncio.wait_for(audience.say_goodbye(self, code), pause * 2):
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
                    await audience.gone(self, place)
            finally:
                if listener is not None:
                    await listener.stop()

    def _lost_place(self) -> str | None:
        """The address, when it is one that never comes back."""
        temporary = self._line is not None and self.way.temporary
        return self._line.place if temporary else None

    async def _watch(self, gate: EntranceGate, listener: "Listener", line: Line) -> str:
        """Follow what the way says of itself until it has to close; returns why."""
        gate.address = Address(line.origin, line.place, self.way.temporary)
        self.origin = line.origin
        ended = asyncio.create_task(_first_end(listener, line))
        try:
            while True:
                line.changed.clear()
                if line.is_connected:
                    await self._welcome()
                    self.reason = None
                    self._set_state("open")
                else:
                    self.reason = "not_connected"
                    self._set_state("waiting")
                await _either(ended, line.changed.wait())
                if ended.done():
                    return ended.result()
        finally:
            ended.cancel()

    async def _welcome(self) -> None:
        """Tell every audience that did not hear it yet that the address works."""
        for audience in list(self.audiences):
            if audience in self._welcomed:
                continue
            self._welcomed.append(audience)
            if self.way.reopens:
                audience.remembered.keep(self.way.id)
            asked = audience in self._asked
            self._asked.discard(audience)
            await audience.welcome(self, asked)

    def _let_in(self) -> None:
        if self.gate is not None:
            self.gate.for_devices = any(a.wants_kt for a in self.audiences)
            self.gate.for_hands = any(a.lends_hands for a in self.audiences)

    def _hearing(self, entrance: Entrance) -> ASGIApp:
        """The entrance's app; a request that names the address proves that it leads here."""

        async def app(scope: Scope, receive: Receive, send: Send) -> None:
            line = self._line
            if line is not None and entrance.gate.is_for_here(Headers(scope=scope)):
                line.heard()
            await entrance.app(scope, receive, send)

        return app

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


async def _either(ended: asyncio.Task[str], news: Coroutine[Any, Any, Any]) -> None:
    """Return when the way ended or there is news of it."""
    waiting = asyncio.create_task(news)
    try:
        await asyncio.wait({waiting, ended}, return_when=asyncio.FIRST_COMPLETED)
    finally:
        waiting.cancel()


__all__ = ["Entrance", "Opening", "PASSING", "Timing", "way_lock"]
