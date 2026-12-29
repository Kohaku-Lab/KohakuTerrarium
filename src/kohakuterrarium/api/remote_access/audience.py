"""Who an address was opened for: the user's own devices, agents, or machines."""

from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal

from kohakuterrarium.api._io_executor import run_in_io_executor
from kohakuterrarium.api.remote_access.entrance.connections import (
    ENTRANCE_CLOSED,
    Connections,
)
from kohakuterrarium.api.remote_access.pairing.desks import PairingDesks
from kohakuterrarium.api.remote_access.pairing.devices import DeviceStore
from kohakuterrarium.api.remote_access.remembered import RememberedWays

if TYPE_CHECKING:
    from kohakuterrarium.api.remote_access.opening import Opening

# "waiting": the address was open, is not now, and KT tries again by itself.
State = Literal["closed", "opening", "open", "waiting"]

# Which opening tells most, the last one most.
_TELLING: tuple[State, ...] = ("closed", "waiting", "opening", "open")


class Audience:
    """One side of the switch: the ways it uses, each opened and closed by itself."""

    #: Whether they are let through to KT itself.
    wants_kt = False
    #: Whether a machine that lends its hands may come in at their address.
    lends_hands = True
    #: What a way calls them in ``serves``.
    kind: str

    def __init__(self, remembered: Path) -> None:
        self.remembered = RememberedWays(remembered)
        # By way, the one opened last at the end.
        self.openings: "dict[str, Opening]" = {}
        # Why a remembered way could not be opened, by way.
        self._missing: dict[str, str] = {}
        self._last_way: str | None = None

    @property
    def main(self) -> "Opening | None":
        """The opening to name where only one can be: an open one, the last of these."""
        return max(
            reversed(self.openings.values()),
            key=lambda opening: _TELLING.index(opening.state),
            default=None,
        )

    @property
    def way(self) -> str | None:
        return self.main.way.id if self.main else self._last_way

    @property
    def state(self) -> State:
        return self.main.state if self.main else "closed"

    @property
    def origin(self) -> str | None:
        return self.main.origin if self.main else None

    @property
    def reason(self) -> str | None:
        """Why it is closed or waits, when nobody asked for that."""
        return self.main.reason if self.main else self._missing.get(self._last_way)

    @property
    def detail(self) -> str:
        return self.main.detail if self.main else ""

    @property
    def is_open(self) -> bool:
        """Whether somebody comes in here, or may again without anybody's help."""
        return any(opening.is_open for opening in self.openings.values())

    def open_now(self) -> "list[Opening]":
        """The openings whose address works, the one opened last first."""
        found = reversed(self.openings.values())
        return [opening for opening in found if opening.state == "open"]

    def enter(self, opening: "Opening") -> None:
        """Come in through ``opening`` too from now on."""
        way = self._last_way = opening.way.id
        self.leave(way)
        self.openings[way] = opening

    def leave(self, way_id: str) -> None:
        """Come in through a way no more."""
        self.openings.pop(way_id, None)
        self._missing.pop(way_id, None)

    def lacks(self, way_id: str, reason: str) -> None:
        """Note why the remembered way could not be opened."""
        self.leave(way_id)
        self._last_way, self._missing[way_id] = way_id, reason

    def rows(self) -> list[dict[str, Any]]:
        """Every way with something to tell, the one opened last first."""
        openings = [
            {
                "way": opening.way.id,
                "state": opening.state,
                "address": opening.origin,
                "reason": opening.reason,
                "reason_detail": opening.detail,
            }
            for opening in reversed(self.openings.values())
        ]
        nothing = {"state": "closed", "address": None, "reason_detail": ""}
        lacking = self._missing.items()
        return openings + [{**nothing, "way": w, "reason": r} for w, r in lacking]

    def has_others(self, opening: "Opening") -> bool:
        """Whether somebody comes in by another way than ``opening``."""
        return any(o.is_running for o in self.openings.values() if o is not opening)

    async def welcome(self, opening: "Opening", asked: bool) -> None:
        """The address leads here: let them in. ``asked``: somebody has just opened it."""

    async def say_goodbye(self, opening: "Opening", code: int) -> bool:
        """Tell those who are in by it that it closes; whether anybody was."""
        return False

    async def gone(self, opening: "Opening", place: str | None) -> None:
        """Nobody comes in by it any more; ``place`` is an address that never returns."""

    async def closed(self, opening: "Opening") -> None:
        """It does not open again by itself, or the server ends."""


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

    async def welcome(self, opening: "Opening", asked: bool) -> None:
        # A device that waits for its answer came by another address.
        if asked and self._desks.main.request is None:
            self._desks.new_code()

    async def say_goodbye(self, opening: "Opening", code: int) -> bool:
        return await self._connections.end_all(code, opening.origin)

    async def gone(self, opening: "Opening", place: str | None) -> None:
        await self._connections.end_all(ENTRANCE_CLOSED, opening.origin)
        self._desks.leave(opening.origin, last=not self.has_others(opening))
        if place is not None:
            await run_in_io_executor(self._devices.remove_place, place)

    async def closed(self, opening: "Opening") -> None:
        if not self.has_others(opening):
            self._desks.leave(None, last=True)


__all__ = ["Audience", "Devices", "State"]
