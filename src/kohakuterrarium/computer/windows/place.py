"""The place ``windows.background``: programs of this Windows, behind the user's own."""

import asyncio
import os
import sys
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from kohakuterrarium.computer.errors import PlaceUnavailableError, ScreenError
from kohakuterrarium.computer.linux.names import desk_name
from kohakuterrarium.computer.places.protocol import (
    CAN_SET_UP,
    NOT_HERE,
    READY,
    SETTING_UP,
    Desk,
    DeskInfo,
    Features,
    PlaceState,
    Report,
)
from kohakuterrarium.utils.fetching.once import SetUp
from kohakuterrarium.computer.shared.connection import HandConnection
from kohakuterrarium.computer.shared.reader_package import (
    ReaderPackage,
    runtime_for_here,
)
from kohakuterrarium.computer.windows.browser import DeskBrowser
from kohakuterrarium.computer.windows.environment import of_a_shell_undone
from kohakuterrarium.computer.windows.package import DriverPackage, wheel_for_here
from kohakuterrarium.computer.windows.runtime import runtime_link, runtime_there
from kohakuterrarium.computer.windows.screen import WindowsScreen
from kohakuterrarium.utils.config_dir import config_path
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

FINISH_S = 16.0
SIZE_MB, READER_MB = 170, 90
STEPS = frozenset(
    {"click", "drag", "scroll", "key", "type", "wait", "check", "repeat", "picture"}
    | {"menu", "open", "run"}
)
ABOUT = (
    "the user's own Windows. Your programs are the place to work: an `open` step "
    "opens them behind the user's windows, by name such as notepad, or a file or "
    "address; websites open in KohakuTerrarium's own browser where you may use one. A "
    "window the user has open is there when they ask for it: computer_look with "
    "`window` and its title lays it on your screen. `run` is PowerShell in the "
    "project folder and reaches the user's files. Clicks, straight drags, typing, "
    "shortcuts and the wheel work in most programs; where one does not, the step says "
    "what to use instead. Shortcuts of Windows itself do not. A `menu` step with text "
    "such as File > Save chooses from a menu bar that closes when you click it. A "
    "program may open with documents the user had open in it; work only in your own"
)
NO_WORDS = ". Words cannot be read out"
NO_RUNTIME = (
    " or clicked by their text before the user has installed Microsoft's Visual C++ "
    "runtime from {link} and started the session again; work from the picture until then"
)
# Kept from the environment of KohakuTerrarium; the rest may hold keys.
KEPT = (
    *("PATH", "PATHEXT", "SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "COMSPEC", "OS"),
    *("USERPROFILE", "USERNAME", "USERDOMAIN", "HOMEDRIVE", "HOMEPATH", "PUBLIC"),
    *("APPDATA", "LOCALAPPDATA", "PROGRAMDATA", "ALLUSERSPROFILE", "TEMP", "TMP"),
    *("PROGRAMFILES", "PROGRAMFILES(X86)", "PROGRAMW6432", "COMMONPROGRAMFILES"),
    *("COMMONPROGRAMFILES(X86)", "COMMONPROGRAMW6432", "PSMODULEPATH"),
    *("COMPUTERNAME", "NUMBER_OF_PROCESSORS", "PROCESSOR_ARCHITECTURE"),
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
# The python.exe of a virtual environment ends all that was started below it when it
# ends itself; the real one, told for whom it runs, does not.
PYTHON = getattr(sys, "_base_executable", sys.executable)
FOR_WHOM = "__PYVENV_LAUNCHER__"
HAND = [PYTHON, "-m", "kohakuterrarium.computer.windows.hand"]

# Starts the hand of a desk in a folder with an environment.
StartHand = Callable[[Path, dict[str, str]], "asyncio.Future[HandConnection]"]


@dataclass(frozen=True)
class Running:
    """A desk with its hand; there is nothing of it on the disk."""

    desk: Desk
    hand: HandConnection
    since: str
    browser: DeskBrowser


async def _start_hand(folder: Path, environment: dict[str, str]) -> HandConnection:
    return await HandConnection.start(HAND, cwd=folder, env=environment)


class WindowsPlace:
    """Desks that exist while their programs run; the files are the user's."""

    id = "windows.background"

    def __init__(
        self, folder: Path | None = None, start_hand: StartHand = _start_hand
    ) -> None:
        self._given = folder
        self._start_hand = start_hand
        self._work = SetUp()
        self._running: dict[str, Running] = {}
        self._changing = asyncio.Lock()

    @property
    def folder(self) -> Path:
        return self._given or config_path() / "computer" / "windows"

    @property
    def package(self) -> DriverPackage:
        return DriverPackage(self.folder)

    @property
    def reader(self) -> ReaderPackage:
        return ReaderPackage(self.folder)

    @property
    def features(self) -> Features:
        about = ABOUT
        if not self._reads:
            about += NO_WORDS
        if self.reader.there and not self._reads:
            about += NO_RUNTIME.format(link=runtime_link())
        return Features(
            steps=STEPS,
            words=self._reads,
            about=about,
            walled=False,
            keeps=False,
            with_user=True,
        )

    @property
    def _reads(self) -> bool:
        return self.reader.there and runtime_there(PYTHON)

    async def state(self) -> PlaceState:
        if sys.platform != "win32":
            detail = "this computer does not run Windows"
            return PlaceState(NOT_HERE, "not_windows", detail)
        if wheel_for_here() is None:
            detail = "there is no driver for the processor of this computer"
            return PlaceState(NOT_HERE, "no_driver", detail)
        if self._work.running:
            stage, usable = self._work.stage, self.package.there
            return PlaceState(SETTING_UP, "installing", stage, usable=usable)
        if not self.package.there:
            return PlaceState(CAN_SET_UP, "driver_missing", self._work.fault, SIZE_MB)
        if self.reader.there and not runtime_there(PYTHON):
            return PlaceState(READY, "runtime_missing", runtime_link())
        if self.reader.there or runtime_for_here() is None:
            return PlaceState(READY)
        return PlaceState(READY, "words_missing", self._work.fault, READER_MB)

    async def set_up(self, report: Report) -> None:
        await self._work.run(self._set_up, report)

    async def _set_up(self, report: Report) -> None:
        if (wheel := wheel_for_here()) is None:
            raise PlaceUnavailableError("there is no driver for this computer")
        if not self.package.there:
            await self.package.get(wheel, report)
        if (runtime := runtime_for_here()) is not None and not self.reader.there:
            await self.reader.get(runtime, report)

    async def open(self, desk: Desk) -> WindowsScreen:
        if not desk.network:
            raise PlaceUnavailableError(
                f"{self.id} cannot keep programs from the network; another place can"
            )
        name = self.desk_id(desk)
        async with self._changing:
            running = self._running.get(name)
            if running is None or not running.hand.alive:
                folder = desk.folder or Path.home()
                hand = await self._start_hand(folder, self._environment())
                since = datetime.now(timezone.utc).isoformat()
                browser = DeskBrowser(hand, folder)
                running = Running(desk, hand, since, browser)
                self._running[name] = running
            running.browser.asks = desk.browser
        return await WindowsScreen.connect(running.hand, running.browser)

    async def stop(self, desk: Desk) -> None:
        """Close the programs of the desk; their files stay where they are."""
        await self.remove(self.desk_id(desk))

    def desk_id(self, desk: Desk) -> str:
        return f"windows-{desk_name(desk)}"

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
        kept = {name: os.environ[name] for name in KEPT if name in os.environ}
        home = str(self.folder / "home")
        return {
            **of_a_shell_undone(kept),
            **SILENT,
            **dict.fromkeys(HOMES, home),
            FOR_WHOM: sys.executable,
            "PYTHONPATH": os.pathsep.join(
                str(path) for path in (CODE, self.package.path, self.reader.path)
            ),
            "KT_READER": str(self.reader.networks),
        }


__all__ = ["WindowsPlace"]
