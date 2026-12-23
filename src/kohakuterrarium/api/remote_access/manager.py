"""The switch: opens one way to the entrance, watches it, and closes it."""

import asyncio
from collections.abc import Awaitable, Callable, Coroutine, Iterable
from contextlib import suppress
from dataclasses import dataclass
from functools import cached_property
from typing import TYPE_CHECKING, Any, Literal

from starlette.datastructures import State as AppState
from starlette.types import ASGIApp

from kohakuterrarium.api._io_executor import run_in_io_executor
from kohakuterrarium.api.auth.config import AuthConfig
from kohakuterrarium.api.auth.public_requests import PublicRequests
from kohakuterrarium.api.remote_access.check.outside import Outcome, try_to_get_in
from kohakuterrarium.api.remote_access.entrance.address import Address
from kohakuterrarium.api.remote_access.entrance.connections import (
    ADDRESS_CLOSED,
    ENTRANCE_CLOSED,
    Connections,
)
from kohakuterrarium.api.remote_access.entrance.gate import EntranceGate
from kohakuterrarium.api.remote_access.entrance.listener import Listener
from kohakuterrarium.api.remote_access.pages.pages import ForeignPages, website_of
from kohakuterrarium.api.remote_access.pairing.desk import PairingDesk
from kohakuterrarium.api.remote_access.pairing.devices import DeviceStore
from kohakuterrarium.api.remote_access.pairing.qr import qr_path
from kohakuterrarium.api.remote_access.remembered import RememberedWay
from kohakuterrarium.api.remote_access.ways.base import Line, Way, WayError
from kohakuterrarium.utils.config_dir import config_path
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.file.lock import FileLock, FileLockBusy
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.api.remote_access.ways.setup.base import WaySetup

all_ways = deferred("kohakuterrarium.api.remote_access.ways.all:all_ways")

logger = get_logger(__name__)

# "waiting": the address was open, is not now, and KT tries again by itself.
State = Literal["closed", "opening", "checking", "open", "waiting"]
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


# What may be over soon: the network comes back, or another server lets go.
_PASSING = frozenset(
    {
        "entrance_stopped",
        "ngrok_refused",
        "open_elsewhere",
        "tunnel_ended",
        "tunnel_failed",
        "unreachable",
    }
)


class RemoteAccess:
    """Everything about one server's use from other devices."""

    def __init__(
        self,
        app: ASGIApp,
        *,
        ways: Iterable[Way] | None = None,
        timing: Timing = Timing(),
        check: Check = try_to_get_in,
        public: PublicRequests | None = None,
    ) -> None:
        folder = config_path() / "remote-access"
        self.folder = folder
        self.desk = PairingDesk(self._note_change)
        self.devices = DeviceStore(folder / "devices.json")
        self.connections = Connections(self._note_change)
        self._app = app
        self._given_ways = ways
        self.public = public or PublicRequests(AppState({"auth_config": AuthConfig()}))
        self.public.on_change = self._note_change
        self.pages = ForeignPages(self.devices, self.public, self._note_change)
        self._remembered = RememberedWay(folder / "reopen.json")
        self._timing = timing
        self._check = check
        self._lock = asyncio.Lock()
        self._running: asyncio.Task[None] | None = None
        self._works: set[asyncio.Task[None]] = set()
        self._state: State = "closed"
        self._way: str | None = None
        self._origin: str | None = None
        # Why it is closed, when nobody asked for that.
        self._reason: str | None = None
        self._reason_detail = ""
        # How often an address was verified since the start of the server.
        self._opened = 0
        self._qr: tuple[str, dict[str, Any]] | None = None
        # Counts what a page shows, so that it can tell when to ask again.
        self.version = 0

    @cached_property
    def _ways(self) -> dict[str, Way]:
        """The ways by id, made when one is first asked for."""
        ways = {way.id: way for way in self._given_ways or all_ways(self.folder)}
        for way in ways.values():
            for part in filter(None, (way.download, way.setup)):
                part.on_change = self._note_change
        return ways

    @property
    def is_open(self) -> bool:
        """Whether other devices come in here, or may again without anybody's help."""
        return self._state != "closed" and self._reason != "open_elsewhere"

    async def open(self, way_id: str) -> None:
        """Open a way, closing another one first; the state tells how it goes."""
        way = self._find_way(way_id)
        missing = way.missing()
        if missing:
            raise WayError(missing)
        await self._to_its_end(self._switch_to(way))

    async def _switch_to(self, way: Way) -> None:
        async with self._lock:
            if self._remembered.get() != way.id:
                self._remembered.forget()
            await self._stop()
            self._start(way, asked=True)

    async def reopen(self) -> None:
        """After a start of the server: open the fixed address that was open before."""
        remembered = self._remembered.get()
        way = self._ways.get(remembered) if remembered else None
        if way is None or not way.reopens:
            return
        async with self._lock:
            if self._running is not None:
                return
            missing = way.missing()
            if missing is None:
                self._start(way, asked=False)
            else:
                self._way, self._reason = way.id, missing
                self._note_change()

    def _start(self, way: Way, *, asked: bool) -> None:
        self._way, self._reason, self._reason_detail = way.id, None, ""
        self._set_state("opening")
        self._running = asyncio.create_task(self._hold(way, asked))

    async def close(self) -> None:
        """Close the tunnel and the entrance; nothing opens by itself any more."""
        await self._to_its_end(self._close())

    async def _close(self) -> None:
        async with self._lock:
            self._remembered.forget()
            await self._stop()
            self._reason = None
            self._note_change()

    def download(self, way_id: str) -> None:
        """Start getting the program a way needs; the status tells how it goes."""
        way = self._find_way(way_id)
        if way.download is None:
            raise WayError("nothing_to_download", way_id)
        way.download.start()

    def log_in(self, way_id: str) -> None:
        """Start the login a fixed address needs."""
        self._setup_of(way_id).log_in()

    def set_up(self, way_id: str, values: dict[str, str]) -> None:
        """Hand what the user typed to the setup of a fixed address."""
        self._setup_of(way_id).submit(values)
        self._note_change()

    async def forget_setup(self, way_id: str) -> None:
        """Start the setup over; the address is closed and its devices are forgotten."""
        await self._to_its_end(self._forget_setup(way_id, self._setup_of(way_id)))

    async def _forget_setup(self, way_id: str, setup: "WaySetup") -> None:
        async with self._lock:
            if self._way == way_id:
                self._remembered.forget()
                await self._stop()
                self._reason, self._reason_detail = None, ""
            await setup.stop()
            address = setup.address()
            setup.forget()
        if address:
            await run_in_io_executor(self.devices.remove_place, address)
        self._note_change()

    async def _to_its_end(self, work: Coroutine[Any, Any, None]) -> None:
        """Do work that may cut off the very device that asked for it."""
        task = asyncio.create_task(work)
        self._works.add(task)
        task.add_done_callback(self._works.discard)
        await asyncio.shield(task)

    async def shut_down(self) -> None:
        """End everything; the server stops, and may open the same address again."""
        async with self._lock:
            await self._stop()
        for way in self.__dict__.get("_ways", {}).values():
            if way.setup is not None:
                await way.setup.stop()

    def new_code(self) -> None:
        """Show a code for one more device."""
        if self._state != "open":
            raise WayError("not_open")
        self.desk.new_code()

    async def remove_device(self, device_id: str) -> bool:
        """Forget a device and end what it has open."""
        known = await run_in_io_executor(self.devices.remove, device_id)
        await self.connections.end(device_id)
        await self.pages.connections.end(device_id)
        self._note_change()
        return known

    def answer(self, request_id: str, allow: bool) -> bool:
        """Allow or refuse the device or page that waits; False when it does not."""
        desks = (self.desk, self.pages.desk)
        return any(desk.answer(request_id, allow) for desk in desks)

    def _waiting(self) -> dict[str, Any] | None:
        """The device or page to ask about now, a device first."""
        for desk in (self.desk, self.pages.desk):
            request = desk.request
            if request is not None and request.answer == "waiting":
                return {
                    "id": request.id,
                    "number": request.number,
                    "device": request.device,
                    "page": request.page or None,
                    "seconds_left": desk.seconds_left(),
                }
        return None

    def overview(self) -> dict[str, Any]:
        """What is open now and who may come in; it looks for no program."""
        connected = self.connections.connected | self.pages.connections.connected
        return {
            "state": self._state,
            "way": self._way,
            "address": self._origin,
            "devices": [
                {
                    "id": device.id,
                    "name": device.name,
                    "place": device.place,
                    "page": website_of(device),
                    "added_at": device.added_at,
                    "used_at": device.used_at,
                    "connected": device.id in connected,
                    "unused": self.devices.is_unused(device),
                }
                for device in self.devices.all()
            ],
            "public": self.public.status(),
            "pages": self.pages.status(),
        }

    def status(self) -> dict[str, Any]:
        """What the page at the computer shows, with what each way still needs."""
        return {
            **self.overview(),
            "reason": self._reason,
            "reason_detail": self._reason_detail,
            "code": self._shown_code(),
            "code_voided": self.desk.voided,
            "request": self._waiting(),
            "ways": [
                {
                    "id": way.id,
                    "experimental": way.experimental,
                    "missing": way.missing(),
                    "download": way.download.status() if way.download else None,
                    "fixed": way.setup is not None,
                    "setup": way.setup.status() if way.setup else None,
                    "address": way.setup.address() if way.setup else None,
                }
                for way in self._ways.values()
            ],
        }

    def _find_way(self, way_id: str) -> Way:
        way = self._ways.get(way_id)
        if way is None:
            raise WayError("unknown_way", way_id)
        return way

    def _setup_of(self, way_id: str) -> "WaySetup":
        setup = self._find_way(way_id).setup
        if setup is None:
            raise WayError("wrong_step", way_id)
        return setup

    def _shown_code(self) -> dict[str, Any] | None:
        code = self.desk.code
        if code is None or self._state != "open":
            return None
        link = f"{self._origin}/#pair={code}"
        if self._qr is None or self._qr[0] != link:
            self._qr = (link, qr_path(link))
        return {
            "link": link,
            "qr": self._qr[1],
            "seconds_left": self.desk.seconds_left(),
        }

    # ── one opening, from start to end ────────────────────────────────

    async def _hold(self, way: Way, asked: bool) -> None:
        """Keep a way open; a remembered one is opened again when it was lost."""
        # Two servers with one fixed address would share out its visitors.
        lock = FileLock(self.folder / f"{way.id}.lock") if way.reopens else None
        pause = self._timing.again
        try:
            while True:
                reason, opened = await self._run(way, asked, lock)
                logger.info("Use from outside closed", way=way.id, reason=reason)
                self._reason = reason
                if reason not in _PASSING or self._remembered.get() != way.id:
                    return
                pause = self._timing.again if opened else pause
                self._set_state("waiting")
                await asyncio.sleep(pause)
                pause = min(pause * 2, self._timing.longest_again)
                self._reason, self._reason_detail, asked = None, "", False
                self._set_state("opening")
        finally:
            if lock is not None:
                lock.release()
            self._set_state("closed")

    async def _run(
        self, way: Way, asked: bool, lock: FileLock | None
    ) -> tuple[str, bool]:
        """Open a way once; returns why it closed, and whether it was open before."""
        listener: Listener | None = None
        line: Line | None = None
        reason, before = "failed", self._opened
        gate = EntranceGate(self._app, self.desk, self.devices, self.connections)
        try:
            if lock is not None:
                lock.acquire()
            listener = Listener(gate, *way.listen_at())
            await listener.start()
            line = await way.connect(listener)
            reason = await self._watch(gate, listener, line, way, asked)
        except FileLockBusy:
            reason = "open_elsewhere"
        except WayError as exc:
            logger.warning("Way not opened", way=way.id, error=str(exc))
            reason, self._reason_detail = exc.reason, exc.shown
        except Exception:
            logger.exception("Use from outside failed", way=way.id)
        finally:
            gate.pairing_open, gate.closing = False, True
            try:
                await self._say_goodbye(way)
            finally:
                await self._shut(way, listener, line)
                self._origin = None
        return reason, self._opened > before

    async def _say_goodbye(self, way: Way) -> None:
        """Tell the open pages, while the tunnel still leads to them, whether to wait."""
        back = way.reopens and self._remembered.get() == way.id
        code = ENTRANCE_CLOSED if back else ADDRESS_CLOSED
        # A device that takes nothing more does not hold up the closing.
        with suppress(asyncio.TimeoutError):
            pause = self._timing.goodbye
            if await asyncio.wait_for(self.connections.end_all(code), pause * 2):
                await asyncio.sleep(pause)

    async def _shut(
        self, way: Way, listener: Listener | None, line: Line | None
    ) -> None:
        """Close the tunnel, then the entrance: a tunnel never leads to a free port."""
        try:
            if line is not None:
                await line.close()
        finally:
            await self.connections.end_all()
            if listener is not None:
                await listener.stop()
        self.desk.clear()
        if line is not None and way.temporary:
            await run_in_io_executor(self.devices.remove_place, line.place)

    async def _watch(
        self,
        gate: EntranceGate,
        listener: Listener,
        line: Line,
        way: Way,
        asked: bool,
    ) -> str:
        """Check the address again and again; returns why the way has to close."""
        loop = asyncio.get_running_loop()
        gate.address = Address(line.origin, line.place)
        self._origin = line.origin
        self._set_state("checking")
        ended = asyncio.create_task(_first_end(listener, line))
        deadline = loop.time() + self._timing.first_answer
        retry = self._timing.retry
        verified = False
        try:
            while True:
                outcome = await _unless(ended, self._check(line.origin, gate.proof))
                if ended.done():
                    return ended.result()
                if outcome == "open":
                    logger.error("KT got in unpaired; closing", address=line.origin)
                    self._remembered.forget()
                    return "not_protected"
                if outcome == "blocked":
                    pause, retry = self._timing.recheck, self._timing.retry
                    if not verified:
                        self._opened += 1
                        if way.reopens:
                            self._remembered.keep(way.id)
                        if asked:
                            self.desk.new_code()
                    verified = True
                    gate.pairing_open = True
                    self._set_state("open")
                else:
                    if not verified and loop.time() > deadline:
                        return "unreachable"
                    gate.pairing_open = False
                    self._set_state("checking")
                    pause, retry = retry, min(retry * 2, self._timing.longest_retry)
                await _unless(ended, line.changed.wait(), timeout=pause)
                if ended.done():
                    return ended.result()
                if line.changed.is_set():
                    line.changed.clear()
                    gate.pairing_open = False
                    self._set_state("checking")
        finally:
            ended.cancel()

    async def _stop(self) -> None:
        if self._running is not None:
            self._running.cancel()
            await asyncio.gather(self._running, return_exceptions=True)
            self._running = None
            # A run that is stopped before its first step never says so itself.
            self._set_state("closed")

    def _set_state(self, state: State) -> None:
        if state != self._state:
            self._state = state
            self._note_change()

    def _note_change(self) -> None:
        self.version += 1


async def _first_end(listener: Listener, line: Line) -> str:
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


__all__ = ["RemoteAccess", "State", "Timing"]
