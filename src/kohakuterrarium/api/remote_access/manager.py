"""The switch: opens one way to the entrance, watches it, and closes it."""

import asyncio
import time
from collections.abc import Awaitable, Callable, Iterable
from dataclasses import dataclass
from typing import Any, Literal

import segno
from starlette.types import ASGIApp

from kohakuterrarium.api._io_executor import run_in_io_executor
from kohakuterrarium.api.remote_access.check.outside import Outcome, try_to_get_in
from kohakuterrarium.api.remote_access.entrance.address import Address
from kohakuterrarium.api.remote_access.entrance.connections import Connections
from kohakuterrarium.api.remote_access.entrance.gate import EntranceGate
from kohakuterrarium.api.remote_access.entrance.listener import Listener
from kohakuterrarium.api.remote_access.pairing.desk import PairingDesk
from kohakuterrarium.api.remote_access.pairing.devices import DeviceStore
from kohakuterrarium.api.remote_access.ways.all import all_ways
from kohakuterrarium.api.remote_access.ways.base import Line, Way, WayError
from kohakuterrarium.api.remote_access.ways.setup.base import WaySetup
from kohakuterrarium.utils.config_dir import config_path
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

State = Literal["closed", "opening", "checking", "open"]
Check = Callable[[str, Callable[[str], str]], Awaitable[Outcome]]


@dataclass(frozen=True)
class Timing:
    """How long the switch waits for what, in seconds."""

    recheck: float = 30 * 60
    first_answer: float = 60
    retry: float = 1
    longest_retry: float = 30
    unused: float = 12 * 3600


class RemoteAccess:
    """Everything about one server's use from other devices."""

    def __init__(
        self,
        app: ASGIApp,
        *,
        ways: Iterable[Way] | None = None,
        timing: Timing = Timing(),
        check: Check = try_to_get_in,
    ) -> None:
        folder = config_path() / "remote-access"
        self.folder = folder
        self.desk = PairingDesk(self._note_change)
        self.devices = DeviceStore(folder / "devices.json")
        self.connections = Connections(self._note_change)
        self._app = app
        self._ways = {way.id: way for way in ways or all_ways(folder)}
        for way in self._ways.values():
            for part in filter(None, (way.download, way.setup)):
                part.on_change = self._note_change
        self._timing = timing
        self._check = check
        self._lock = asyncio.Lock()
        self._running: asyncio.Task[None] | None = None
        self._state: State = "closed"
        self._way: str | None = None
        self._origin: str | None = None
        # Why it is closed, when nobody asked for that.
        self._reason: str | None = None
        self._reason_detail = ""
        self._last_use = 0.0
        self._qr: tuple[str, dict[str, Any]] | None = None
        # Counts what a page shows, so that it can tell when to ask again.
        self.version = 0

    @property
    def is_open(self) -> bool:
        return self._state != "closed"

    async def open(self, way_id: str) -> None:
        """Open a way, closing another one first; the state tells how it goes."""
        way = self._find_way(way_id)
        missing = way.missing()
        if missing:
            raise WayError(missing)
        async with self._lock:
            await self._stop()
            self._way, self._reason, self._reason_detail = way.id, None, ""
            self._set_state("opening")
            self._running = asyncio.create_task(self._run(way))

    async def close(self) -> None:
        """Close the tunnel and the entrance."""
        async with self._lock:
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
        setup = self._setup_of(way_id)
        async with self._lock:
            if self._way == way_id:
                await self._stop()
                self._reason, self._reason_detail = None, ""
            await setup.stop()
            address = setup.address()
            setup.forget()
        if address:
            await run_in_io_executor(self.devices.remove_place, address)
        self._note_change()

    async def shut_down(self) -> None:
        """End everything; the server stops."""
        await self.close()
        for way in self._ways.values():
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
        self._note_change()
        return known

    def status(self) -> dict[str, Any]:
        """What the page at the computer shows."""
        request = self.desk.request
        connected = self.connections.connected
        return {
            "state": self._state,
            "way": self._way,
            "address": self._origin,
            "reason": self._reason,
            "reason_detail": self._reason_detail,
            "code": self._shown_code(),
            "code_voided": self.desk.voided,
            "request": (
                {
                    "id": request.id,
                    "number": request.number,
                    "device": request.agent,
                    "seconds_left": self.desk.seconds_left(),
                }
                if request is not None and request.answer == "waiting"
                else None
            ),
            "devices": [
                {
                    "id": device.id,
                    "name": device.name,
                    "place": device.place,
                    "added_at": device.added_at,
                    "used_at": device.used_at,
                    "connected": device.id in connected,
                }
                for device in self.devices.all()
            ],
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

    def _setup_of(self, way_id: str) -> WaySetup:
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
            self._qr = (link, _qr_path(link))
        return {
            "link": link,
            "qr": self._qr[1],
            "seconds_left": self.desk.seconds_left(),
        }

    # ── one opening, from start to end ────────────────────────────────

    async def _run(self, way: Way) -> None:
        listener: Listener | None = None
        line: Line | None = None
        reason: str | None = None
        gate = EntranceGate(
            self._app, self.desk, self.devices, self.connections, self._note_use
        )
        self._note_use()
        try:
            listener = Listener(gate, *way.listen_at())
            await listener.start()
            line = await way.connect(listener)
            reason = await self._watch(gate, listener, line, way)
        except WayError as exc:
            logger.warning("Way not opened", way=way.id, error=str(exc))
            reason, self._reason_detail = exc.reason, exc.shown
        except Exception:
            logger.exception("Use from outside failed", way=way.id)
            reason = "failed"
        finally:
            gate.pairing_open = False
            await self._shut(way, listener, line)
            self._origin, self._reason = None, reason
            self._set_state("closed")
            logger.info("Use from outside closed", way=way.id, reason=reason or "asked")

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
        self, gate: EntranceGate, listener: Listener, line: Line, way: Way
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
                    return "not_protected"
                if outcome == "blocked":
                    pause, retry = self._timing.recheck, self._timing.retry
                    self._let_pair(gate, first=not verified)
                    verified = True
                else:
                    if not verified and loop.time() > deadline:
                        return "unreachable"
                    gate.pairing_open = False
                    self._set_state("checking")
                    pause, retry = retry, min(retry * 2, self._timing.longest_retry)
                if way.temporary:
                    pause = min(pause, max(self._unused_in(), 0.05))
                await _unless(ended, line.changed.wait(), timeout=pause)
                if ended.done():
                    return ended.result()
                if way.temporary and self._unused_in() <= 0:
                    return "unused"
                if line.changed.is_set():
                    line.changed.clear()
                    gate.pairing_open = False
                    self._set_state("checking")
        finally:
            ended.cancel()

    def _let_pair(self, gate: EntranceGate, *, first: bool) -> None:
        gate.pairing_open = True
        if first:
            self.desk.new_code()
        self._set_state("open")

    def _unused_in(self) -> float:
        """Seconds until a way that nobody uses is closed."""
        if self.connections.connected:
            self._note_use()
        return self._last_use + self._timing.unused - time.monotonic()

    async def _stop(self) -> None:
        if self._running is not None:
            self._running.cancel()
            await asyncio.gather(self._running, return_exceptions=True)
            self._running = None
            # A run that is stopped before its first step never says so itself.
            self._set_state("closed")

    def _note_use(self) -> None:
        self._last_use = time.monotonic()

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


def _qr_path(link: str) -> dict[str, Any]:
    """The code as one SVG path on a square of ``size`` modules, quiet zone included."""
    rows = [list(row) for row in segno.make(link, error="m").matrix_iter(border=2)]
    parts = [
        f"M{x} {y}h1v1h-1z"
        for y, row in enumerate(rows)
        for x, dark in enumerate(row)
        if dark
    ]
    return {"size": len(rows), "path": "".join(parts)}


__all__ = ["RemoteAccess", "State", "Timing"]
