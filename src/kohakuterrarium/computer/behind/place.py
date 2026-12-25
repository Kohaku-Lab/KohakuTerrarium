"""What the places have in common where a desk is one process beside the user's work."""

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from kohakuterrarium.computer.behind.browser import DeskBrowser
from kohakuterrarium.computer.behind.package import DriverPackage, wheel_for_here
from kohakuterrarium.computer.behind.screen import DeskScreen
from kohakuterrarium.computer.errors import PlaceUnavailableError, ScreenError
from kohakuterrarium.computer.linux.names import desk_name
from kohakuterrarium.computer.places.protocol import Desk, DeskInfo, Report
from kohakuterrarium.computer.shared.connection import HandConnection
from kohakuterrarium.computer.shared.reader_package import (
    ReaderPackage,
    runtime_for_here,
)
from kohakuterrarium.utils.config_dir import config_path
from kohakuterrarium.utils.fetching.once import SetUp
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

FINISH_S = 16.0
STEPS = frozenset(
    {"click", "drag", "scroll", "key", "type", "wait", "check", "repeat", "picture"}
    | {"menu", "open", "run"}
)
SILENT = {
    "CUA_DRIVER_RS_TELEMETRY_ENABLED": "false",
    "CUA_TELEMETRY_ENABLED": "false",
    "CUA_DRIVER_RS_UPDATE_CHECK": "false",
}
HOMES = (
    *("CUA_HOME", "CUA_DRIVER_HOME", "CUA_DRIVER_RS_HOME", "CUA_DRIVER_LOCAL_HOME"),
    "CUA_DRIVER_TELEMETRY_HOME",
)
CODE = Path(__file__).parents[3]

# Starts the hand of a desk in a folder with an environment.
StartHand = Callable[[Path, dict[str, str]], Awaitable[HandConnection]]


@dataclass(frozen=True)
class Running:
    """A desk with its hand; there is nothing of it on the disk."""

    desk: Desk
    hand: HandConnection
    since: str
    browser: DeskBrowser


class PlaceBehind:
    """Desks that exist while their programs run; the files are the user's.

    A place of one system adds its ``state``, its ``features`` and the environment.
    """

    id = ""
    # the system as the names of packages have it, and the folder of what is fetched
    system = ""
    folder_name = ""

    def __init__(self, folder: Path | None, start_hand: StartHand) -> None:
        self._given = folder
        self._start_hand = start_hand
        self._work = SetUp()
        self._running: dict[str, Running] = {}
        self._changing = asyncio.Lock()

    @property
    def folder(self) -> Path:
        return self._given or config_path() / "computer" / self.folder_name

    @property
    def package(self) -> DriverPackage:
        return DriverPackage(self.folder)

    @property
    def reader(self) -> ReaderPackage:
        return ReaderPackage(self.folder)

    async def set_up(self, report: Report) -> None:
        await self._work.run(self._set_up, report)

    async def _set_up(self, report: Report) -> None:
        if (wheel := wheel_for_here(self.system)) is None:
            raise PlaceUnavailableError("there is no driver for this computer")
        if not self.package.there:
            await self.package.get(wheel, report)
        if (runtime := runtime_for_here()) is not None and not self.reader.there:
            await self.reader.get(runtime, report)

    async def open(self, desk: Desk) -> DeskScreen:
        if not desk.online:
            raise PlaceUnavailableError(
                f"{self.id} cannot keep programs from the network; another place can"
            )
        if desk.limits.confined:
            raise PlaceUnavailableError(
                f"{self.id} cannot hold what programs write, which the sandbox requires; "
                "another place can"
            )
        name = self.desk_id(desk)
        async with self._changing:
            running = self._running.get(name)
            if running is None or not running.hand.alive:
                folder = desk.folder or Path.home()
                environment = self._environment() | self._rules(desk)
                hand = await self._start_hand(folder, environment)
                since = datetime.now(timezone.utc).isoformat()
                browser = DeskBrowser(hand, folder)
                running = Running(desk, hand, since, browser)
                self._running[name] = running
            running.browser.asks = desk.browser
        return await DeskScreen.connect(running.hand, running.browser)

    async def stop(self, desk: Desk) -> None:
        """Close the programs of the desk; their files stay where they are."""
        await self.remove(self.desk_id(desk))

    def desk_id(self, desk: Desk) -> str:
        return f"{self.folder_name}-{desk_name(desk)}"

    async def remove(self, desk_id: str) -> None:
        async with self._changing:
            running = self._running.pop(desk_id, None)
            if running is not None:
                await running.browser.close()
                await self._finish(running.hand)

    async def _finish(self, hand: HandConnection) -> None:
        """End the programs; one with unsaved work stays and asks the user."""
        try:
            if hand.alive:
                said = await asyncio.wait_for(hand.ask("finish"), FINISH_S)
                if left := said["left"]:
                    logger.info("Windows stay open for unsaved work", count=len(left))
        except (ScreenError, asyncio.TimeoutError) as exc:
            logger.warning("The programs of a desk were not closed", error=str(exc))
        finally:
            await hand.close()

    async def clear(self) -> None:
        self._work.forget()
        for name in list(self._running):
            await self.remove(name)
        await asyncio.to_thread(self.package.delete)

    async def desks(self, sizes: bool = True) -> list[DeskInfo]:
        return [
            DeskInfo(
                place=self.id,
                id=name,
                session=running.desk.session,
                creature=running.desk.creature,
                running=True,
                created=running.since,
            )
            for name, running in self._running.items()
            if running.hand.alive
        ]

    def _environment(self) -> dict[str, str]:
        raise NotImplementedError

    def _rules(self, desk: Desk) -> dict[str, str]:
        """What tells the hand how the sandbox holds the scripts it starts."""
        return {}


__all__ = ["CODE", "HOMES", "SILENT", "STEPS", "PlaceBehind", "StartHand"]
