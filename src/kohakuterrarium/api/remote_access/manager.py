"""The switch: opens ways to the entrance, for devices, for agents and for machines."""

import asyncio
from collections.abc import Callable, Coroutine, Iterable
from functools import cached_property
from typing import TYPE_CHECKING, Any

from starlette.datastructures import State as AppState
from starlette.types import ASGIApp

from kohakuterrarium.api._io_executor import run_in_io_executor
from kohakuterrarium.api.auth.config import AuthConfig
from kohakuterrarium.api.auth.gates.let_in_names import name_in
from kohakuterrarium.api.auth.gates.public_requests import PublicRequests
from kohakuterrarium.api.remote_access.agents.agents import Agents
from kohakuterrarium.api.remote_access.audience import Audience, Devices
from kohakuterrarium.api.remote_access.entrance.connections import Connections
from kohakuterrarium.api.remote_access.entrance.gate import EntranceGate
from kohakuterrarium.api.remote_access.machines.machines import Machines
from kohakuterrarium.api.remote_access.opening import (
    PASSING,
    Entrance,
    Opening,
    Timing,
)
from kohakuterrarium.api.remote_access.pages.pages import ForeignPages, website_of
from kohakuterrarium.api.remote_access.pairing.desk import PairingDesk
from kohakuterrarium.api.remote_access.pairing.desks import PairingDesks
from kohakuterrarium.api.remote_access.pairing.devices import DeviceStore
from kohakuterrarium.api.remote_access.pairing.qr import shown_code
from kohakuterrarium.api.remote_access.ways.base import Way, WayError
from kohakuterrarium.utils.config_dir import config_path, with_home
from kohakuterrarium.utils.deferred import deferred

if TYPE_CHECKING:
    from kohakuterrarium.api.managers.keeper import Keeper
    from kohakuterrarium.api.remote_access.ways.setup.base import WaySetup

all_ways = deferred("kohakuterrarium.api.remote_access.ways.all:all_ways")
runs_at = deferred("kohakuterrarium.mcp_server.service:runs_at")


def _no_keeper() -> "Keeper":
    raise WayError("cannot_manage", "this server has no managers")


class RemoteAccess:
    """Everything about one server's use from other devices."""

    def __init__(
        self,
        app: ASGIApp,
        *,
        ways: Iterable[Way] | None = None,
        timing: Timing = Timing(),
        public: PublicRequests | None = None,
        keeper: "Callable[[], Keeper]" = _no_keeper,
        state: Any = None,
        machines_may_come: Callable[[bool], None] = lambda _may: None,
    ) -> None:
        folder = config_path() / "remote-access"
        self.folder = folder
        self.desks = PairingDesks(self._note_change)
        self.desk = self.desks.main
        self.devices = DeviceStore(folder / "devices.json")
        self.connections = Connections(self._note_change, self.devices.ids)
        self._app = app
        self._given_ways = ways
        self.public = public or PublicRequests(AppState({"auth_config": AuthConfig()}))
        self.public.on_change = self._note_change
        # What is open under each name that the desktop app was let to answer under.
        self.let_in = Connections(self._note_change)
        self.pages = ForeignPages(self.devices, self.public, self._note_change)
        self.agents = Agents(folder, self._note_change, keeper)
        state = AppState() if state is None else state
        self.machines = Machines(folder, self._note_change, state, machines_may_come)
        self._phones = Devices(
            folder / "reopen.json", self.desks, self.devices, self.connections
        )
        self._timing = timing
        self._lock = asyncio.Lock()
        self._works: set[asyncio.Task[None]] = set()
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
    def _audiences(self) -> tuple[Audience, ...]:
        return self._phones, self.agents, self.machines

    @property
    def is_open(self) -> bool:
        """Whether somebody comes in here, or may again without anybody's help."""
        return any(audience.is_open for audience in self._audiences)

    @property
    def open_at(self) -> str | None:
        """The address to give to a device now, the one opened last."""
        return next((one.origin for one in self.open_for_devices()), None)

    @property
    def open_for_an_agent(self) -> str | None:
        """The address to give to an agent on another computer: one with encryption before
        one without, then one that stays before one that changes."""

        def worth(one: Opening) -> tuple[bool, bool]:
            return one.origin.startswith("https:"), not one.way.temporary

        best = max(self.open_for_devices(), key=worth, default=None)
        return best and best.origin

    def open_for_devices(self) -> list[Opening]:
        """Every address where devices come in now, the one opened last first."""
        return self._phones.open_now()

    def elsewhere(self, address: str) -> list[dict[str, Any]]:
        """The open addresses besides ``address``, for a device that came in there;
        ``stays`` is unset for one that is another one each time."""
        return [
            {
                "address": one.origin,
                "way": one.way.id,
                "stays": not one.way.temporary,
            }
            for one in self.open_for_devices()
            if one.origin != address
        ]

    def ticket_for(self, device_id: str, address: str) -> str:
        """What a paired device brings to another open address to be let in there."""
        if all(one.origin != address for one in self.open_for_devices()):
            raise WayError("not_open")
        return self.desks.tickets.new(device_id, address)

    async def open(self, way_id: str, audience: Audience | None = None) -> None:
        """Open a way for the user's devices, or for ``audience``, beside its others; the
        state tells how it goes. One that is open is opened anew."""
        way = self._find_way(way_id)
        audience = audience or self._phones
        missing = way.missing() if audience.kind in way.serves else "unknown_way"
        if missing:
            raise WayError(missing)
        await self._to_its_end(self._open(way, audience))

    async def _open(self, way: Way, audience: Audience) -> None:
        async with self._lock:
            await self._leave(audience, way.id, comes_back=True)
            await self._enter(audience, way, asked=True)

    def _opening_of(self, way_id: str) -> Opening | None:
        """The running opening of a way, whoever it was opened for."""
        found = (audience.openings.get(way_id) for audience in self._audiences)
        return next((one for one in found if one and one.is_running), None)

    async def _enter(self, audience: Audience, way: Way, asked: bool) -> None:
        """Bring an audience in, through an address another one has open if it can."""
        opening = self._opening_of(way.id)
        if opening is not None:
            audience.enter(opening)
            await opening.join(audience, asked)
        else:
            opening = Opening(
                way,
                entrance=self._entrance,
                folder=self.folder,
                timing=self._timing,
                changed=self._note_change,
                shared=lambda: self._is_shared(way),
            )
            opening.admit(audience, asked)
            audience.enter(opening)
            opening.start()
        self._note_change()

    async def _leave(
        self, audience: Audience, way_id: str, comes_back: bool = False
    ) -> None:
        """Take an audience out of a way; the address ends with the last one."""
        opening = audience.openings.get(way_id)
        if opening is None:
            audience.leave(way_id)
            return
        if len(opening.audiences) > 1:
            await opening.part(audience)
        else:
            await opening.stop(comes_back=comes_back)
        audience.leave(way_id)
        await audience.closed(opening)

    def _is_shared(self, way: Way) -> bool:
        """Whether ``kt mcp-serve`` has the fixed address of a way open."""
        address = way.setup.address() if way.setup else None
        return address is not None and runs_at(self.folder.parent, address)

    def _other_program(self, way: Way) -> str | None:
        """The command that stops the other program at the address of a way in use."""
        openings = (audience.openings.get(way.id) for audience in self._audiences)
        in_use = (
            one
            for one in openings
            if one is not None
            and (one.state != "closed" or one.reason == "ngrok_refused")
        )
        opening = next(in_use, None)
        shared = opening is not None and opening.is_shared()
        return with_home("kt mcp-serve stop") if shared else None

    def _entrance(self, opening: Opening) -> Entrance:
        gate = EntranceGate(self._app, self.desks, self.devices, self.connections)
        door = self.agents.door(
            gate, opening.way.id, lambda: self.agents in opening.audiences
        )
        door = self.machines.door(
            door, gate, lambda: self.machines in opening.audiences
        )
        return Entrance(gate, door)

    async def reopen(self) -> None:
        """After a start of the server: open what was opened and not closed."""
        for audience in self._audiences:
            for way_id in audience.remembered.all():
                way = self._ways.get(way_id)
                if way is not None and way.reopens:
                    await self._reopen(audience, way)

    async def _reopen(self, audience: Audience, way: Way) -> None:
        async with self._lock:
            opening = audience.openings.get(way.id)
            if opening is not None and opening.is_running:
                return
            missing = way.missing()
            if missing is None or missing in PASSING:
                await self._enter(audience, way, asked=False)
            else:
                audience.lacks(way.id, missing)
                self._note_change()

    async def close(
        self, audience: Audience | None = None, way_id: str | None = None
    ) -> None:
        """Close a way, or every one, for the user's devices or for ``audience``; it
        stays closed."""
        if way_id is not None:
            self._find_way(way_id)
        await self._to_its_end(self._close(audience or self._phones, way_id))

    async def _close(self, audience: Audience, way_id: str | None) -> None:
        async with self._lock:
            audience.remembered.forget(way_id)
            ways = [way_id] if way_id else [row["way"] for row in audience.rows()]
            leaving = (self._leave(audience, way) for way in ways)
            await asyncio.gather(*leaving)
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
            for audience in self._audiences:
                audience.remembered.forget(way_id)
                await self._leave(audience, way_id)
            await setup.stop()
            address = setup.address()
            setup.forget()
        if address:
            await run_in_io_executor(self.devices.remove_place, address)
            await self.agents.remove_place(address)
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
            sides = [(a, one) for a in self._audiences for one in a.openings.values()]
            openings = {opening for _, opening in sides}
            await asyncio.gather(*(one.stop(comes_back=True) for one in openings))
            for audience, opening in sides:
                await audience.closed(opening)
        await self.machines.stop()
        for way in self.__dict__.get("_ways", {}).values():
            if way.setup is not None:
                await way.setup.stop()

    def new_code(self, desk: PairingDesk | None = None) -> None:
        """Show a code for one more device, at ``desk`` or at the one of this KT."""
        if not self.open_for_devices():
            raise WayError("not_open")
        (desk or self.desk).new_code()

    async def set_public(self, allow: bool, name: str = "") -> None:
        """Let requests through the user's own proxy in, or refuse them again.

        The desktop app needs the ``name`` they come under; without one it takes all away.
        """
        if not self.public.is_app:
            await run_in_io_executor(self.public.allow, allow)
            return
        known = name_in(name)
        if not known and (allow or name):
            raise WayError("name_invalid" if name else "name_needed")
        before = self.public.names
        change = self.public.let_in if allow else self.public.take_away
        await run_in_io_executor(change, known)
        for gone in set(before).difference(self.public.names):
            await self.let_in.end(gone)

    async def remove_device(self, device_id: str) -> bool:
        """Forget a device and end what it has open."""
        known = await run_in_io_executor(self.devices.remove, device_id)
        await self.connections.end(device_id)
        await self.pages.connections.end(device_id)
        self._note_change()
        return known

    async def remove_agent(self, agent_id: str) -> None:
        """Shut one agent out; an address that was for this one alone is closed."""
        agent = self.agents.store.get(agent_id)
        openings = list(self.agents.openings.values())
        await self.agents.remove(agent_id)
        for opening in openings:
            if agent and opening.way.guest() and agent.place == opening.place:
                await self.close(self.agents, opening.way.id)

    def answer(self, request_id: str, allow: bool, by: int | None = None) -> bool:
        """Allow or refuse the device, page or machine that waits; False when it does
        not. ``by`` is the account of who answers."""
        desks = (self.desk, self.pages.desk)
        return any(
            desk.answer(request_id, allow) for desk in desks
        ) or self.machines.answer(request_id, allow, by)

    def _waiting(self) -> dict[str, Any] | None:
        """The device, page or machine to ask about now, a device first."""
        for desk in (self.desk, self.pages.desk, self.machines.desk):
            request = desk.request
            if request is not None and request.answer == "waiting":
                return {
                    "id": request.id,
                    "number": request.number,
                    "device": request.device,
                    "page": request.page or None,
                    "machine": desk is self.machines.desk,
                    "seconds_left": desk.seconds_left(),
                }
        return None

    def overview(self) -> dict[str, Any]:
        """What is open now and who may come in; it looks for no program."""
        connected = self.connections.connected | self.pages.connections.connected
        return {
            "state": self._phones.state,
            "way": self._phones.way,
            "address": self._phones.origin,
            "openings": self._phones.rows(),
            "devices": [
                {
                    "id": device.id,
                    "name": device.name,
                    "place": device.place,
                    "places": device.places,
                    "owner": device.owner,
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
            "agents": self.agents.status(),
            "machines": self.machines.status(),
        }

    def status(self) -> dict[str, Any]:
        """What the page at the computer shows, with what each way still needs."""
        return {
            **self.overview(),
            "reason": self._phones.reason,
            "reason_detail": self._phones.detail,
            "code": shown_code(self.desk, self.open_for_devices()),
            "code_voided": self.desk.voided,
            "request": self._waiting(),
            "ways": [
                {
                    "id": way.id,
                    "serves": list(way.serves),
                    "experimental": way.experimental,
                    "missing": way.missing(),
                    "download": way.download.status() if way.download else None,
                    "fixed": way.setup is not None,
                    "setup": way.setup.status() if way.setup else None,
                    "address": way.setup.address() if way.setup else None,
                    "stop_other": self._other_program(way),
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

    def _note_change(self) -> None:
        self.version += 1


__all__ = ["RemoteAccess", "Timing"]
