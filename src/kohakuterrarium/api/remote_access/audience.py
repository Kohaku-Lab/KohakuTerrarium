"""Who an address was opened for: the user's own devices, agents, or machines."""

from pathlib import Path
from typing import TYPE_CHECKING, Literal

from kohakuterrarium.api._io_executor import run_in_io_executor
from kohakuterrarium.api.remote_access.entrance.connections import (
    ENTRANCE_CLOSED,
    Connections,
)
from kohakuterrarium.api.remote_access.pairing.desks import PairingDesks
from kohakuterrarium.api.remote_access.pairing.devices import DeviceStore
from kohakuterrarium.api.remote_access.remembered import RememberedWay

if TYPE_CHECKING:
    from kohakuterrarium.api.remote_access.opening import Opening

# "waiting": the address was open, is not now, and KT tries again by itself.
State = Literal["closed", "opening", "open", "waiting"]


class Audience:
    """One side of the switch: the way it uses and how that goes."""

    #: Whether they are let through to KT itself.
    wants_kt = False
    #: Whether a machine that lends its hands may come in at their address.
    lends_hands = True
    #: What a way calls them in ``serves``.
    kind: str

    def __init__(self, remembered: Path) -> None:
        self.remembered = RememberedWay(remembered)
        self.way: str | None = None
        self.opening: "Opening | None" = None
        # Somebody pressed Open, and the address does not lead here yet.
        self.asked = False
        self._missing: str | None = None

    @property
    def state(self) -> State:
        return self.opening.state if self.opening else "closed"

    @property
    def origin(self) -> str | None:
        return self.opening.origin if self.opening else None

    @property
    def reason(self) -> str | None:
        """Why it is closed or waits, when nobody asked for that."""
        return self.opening.reason if self.opening else self._missing

    @property
    def detail(self) -> str:
        return self.opening.detail if self.opening else ""

    @property
    def is_open(self) -> bool:
        """Whether somebody comes in here, or may again without anybody's help."""
        return self.state != "closed" and self.reason != "open_elsewhere"

    def use(self, opening: "Opening | None") -> None:
        """Come in through ``opening`` from now on; through none when it is closed."""
        self.opening, self._missing = opening, None
        if opening is not None:
            self.way = opening.way.id

    def lacks(self, way_id: str, reason: str) -> None:
        """Note why the remembered way could not be opened."""
        self.way, self.opening, self._missing = way_id, None, reason

    async def welcome(self, asked: bool) -> None:
        """The address leads here: let them in."""

    async def say_goodbye(self, code: int) -> bool:
        """Tell those who are in that it closes; whether anybody was."""
        return False

    async def gone(self, place: str | None) -> None:
        """Nobody comes in any more; ``place`` is an address that never returns."""

    async def closed(self) -> None:
        """It does not open again by itself, or the server ends: nothing has to go on."""


class Devices(Audience):
    """Phones and computers of the user, which get all of KT."""

    wants_kt = True
    kind = "devices"

    def __init__(
        self,
        remembered: Path,
        desks: PairingDesks,
        devices: DeviceStore,
        connections: Connections,
    ) -> None:
        super().__init__(remembered)
        self._desks = desks
        self._devices = devices
        self._connections = connections

    async def welcome(self, asked: bool) -> None:
        if asked:
            self._desks.new_code()

    async def say_goodbye(self, code: int) -> bool:
        return await self._connections.end_all(code)

    async def gone(self, place: str | None) -> None:
        await self._connections.end_all(ENTRANCE_CLOSED)
        self._desks.clear()
        if place is not None:
            await run_in_io_executor(self._devices.remove_place, place)


__all__ = ["Audience", "Devices", "State"]
