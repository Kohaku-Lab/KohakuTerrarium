"""The place ``linux.wsl``: desks in one WSL distribution of KohakuTerrarium's own."""

import asyncio
import json
import subprocess
import sys
from pathlib import PureWindowsPath

from kohakuterrarium.computer.errors import PlaceUnavailableError, ScreenLostError
from kohakuterrarium.computer.linux.names import desk_name, time_zone
from kohakuterrarium.computer.linux.screen import OWN_LINUX, LinuxScreen
from kohakuterrarium.computer.linux.wsl.command import (
    WslError,
    inside,
    run_inside,
    wsl,
    wsl_environment,
    wsl_program,
    wsl_text,
)
from kohakuterrarium.computer.linux.wsl.distribution import Distribution
from kohakuterrarium.computer.places.protocol import (
    CAN_SET_UP,
    NOT_HERE,
    READY,
    SETTING_UP,
    Desk,
    DeskInfo,
    PlaceState,
    Report,
)
from kohakuterrarium.utils.policies import FolderLimits

DESK_SCRIPT = ("sh", "/opt/kt-system/desk.sh")
SYSTEM_MB = 2900
SIZE_S = 120.0
STOP_S = 30.0
SAID_CHARS = 400
SAID_BYTES = 4096
RESTART = (
    "WSL is installed, but does not run yet. Restart Windows, then set this place up "
    "again"
)
NOT_INSTALLED = (
    "WSL is not installed yet. Open a terminal as administrator, run wsl --install, "
    "restart Windows, then set this place up again"
)
# Stands in what Windows says of a missing WSL, in every language.
INSTALL_IT = "wsl.exe --install"


class _Running:
    """The command that a desk lives in, and what it said last."""

    def __init__(self, process: asyncio.subprocess.Process) -> None:
        self._process = process
        self._written = b""
        self._reading = asyncio.create_task(self._read())

    @classmethod
    async def start(cls, argv: list[str]) -> "_Running":
        return cls(
            await asyncio.create_subprocess_exec(
                *argv,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                env=wsl_environment(),
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        )

    @property
    def alive(self) -> bool:
        return self._process.returncode is None

    @property
    def said(self) -> str:
        return wsl_text(self._written)[-SAID_CHARS:]

    async def _read(self) -> None:
        while raw := await self._process.stderr.read(4096):
            self._written = (self._written + raw)[-SAID_BYTES:]
        await self._process.wait()


class WslPlace:
    """Linux desktops without Docker; each is a layer over the same distribution."""

    id = "linux.wsl"
    features = OWN_LINUX

    def __init__(self, distribution: Distribution | None = None) -> None:
        self._given = distribution
        self._running: dict[str, _Running] = {}
        self._starting: dict[str, asyncio.Lock] = {}

    @property
    def distribution(self) -> Distribution:
        if self._given is None:
            self._given = Distribution()
        return self._given

    async def state(self) -> PlaceState:
        if sys.platform != "win32":
            return PlaceState(NOT_HERE, "not_windows", "WSL is a part of Windows")
        if wsl_program() is None:
            return PlaceState(NOT_HERE, "wsl_missing", "this Windows has no WSL")
        work = self.distribution.set_up
        if work.running:
            return PlaceState(SETTING_UP, "installing", work.stage)
        if await self.distribution.ready():
            return PlaceState(READY)
        if await self.distribution.usable():
            return PlaceState(READY, "system_older", work.fault)
        if not await _wsl_works():
            return PlaceState(CAN_SET_UP, "wsl_not_installed", work.fault, SYSTEM_MB)
        return PlaceState(CAN_SET_UP, "system_missing", work.fault, SYSTEM_MB)

    async def set_up(self, report: Report) -> None:
        await self.distribution.set_up.run(self._set_up, report)

    async def _set_up(self, report: Report) -> None:
        if await self.distribution.ready():
            return
        try:
            if not await _wsl_works():
                report("installing WSL")
                told = await wsl("--install", "--no-distribution", timeout=None)
                if INSTALL_IT in told:
                    raise WslError(told)
                if not await _wsl_works():
                    raise PlaceUnavailableError(RESTART)
            await self.distribution.make(report)
        except WslError as exc:
            if INSTALL_IT in str(exc):
                raise PlaceUnavailableError(NOT_INSTALLED) from exc
            if not await _wsl_works():
                raise PlaceUnavailableError(f"{NOT_INSTALLED} ({exc})") from exc
            raise

    async def open(self, desk: Desk) -> LinuxScreen:
        name = self.desk_id(desk)
        async with self._starting.setdefault(name, asyncio.Lock()):
            running = self._running.get(name)
            if running is None or not running.alive:
                if desk.folder is not None and not desk.folder.is_dir():
                    raise PlaceUnavailableError(
                        f"the project folder {desk.folder} does not exist"
                    )
                await self.distribution.update()
                if desk.limits != FolderLimits():
                    # one that still runs since an earlier start of KohakuTerrarium
                    await self._run("stop", name, timeout=STOP_S)
                running = await _Running.start(self._start_command(name, desk))
                self._running[name] = running
        try:
            return await LinuxScreen.connect(self._script("enter", name))
        except ScreenLostError as exc:
            if running.alive or not running.said:
                raise
            raise PlaceUnavailableError(
                f"the desktop did not start: {running.said.strip()}"
            ) from exc

    async def stop(self, desk: Desk) -> None:
        name = self.desk_id(desk)
        if self._running.pop(name, None) is not None:
            await self._run("stop", name, timeout=STOP_S)

    def desk_id(self, desk: Desk) -> str:
        return f"desk-{desk_name(desk)}"

    async def remove(self, desk_id: str) -> None:
        known = {info.id for info in await self.desks(sizes=False)}
        if desk_id in known:
            self._running.pop(desk_id, None)
            await self._run("remove", desk_id, timeout=SIZE_S)

    async def clear(self) -> None:
        self._running.clear()
        await self.distribution.delete()

    async def desks(self, sizes: bool = True) -> list[DeskInfo]:
        """The desks that are kept. Asking starts the distribution when it rests."""
        if wsl_program() is None or not await self.distribution.exists():
            return []
        listed = await run_inside(
            self.distribution.name,
            *(*DESK_SCRIPT, "list"),
            variables={"SIZES": "1"} if sizes else {},
            timeout=SIZE_S,
        )
        return [self._info(line) for line in listed.splitlines() if line.strip()]

    def _start_command(self, name: str, desk: Desk) -> list[str]:
        about = {"session": desk.session, "creature": desk.creature}
        limits = desk.limits
        folder = PureWindowsPath(desk.folder or "" if limits.reads else "")
        return self._script(
            "start",
            name,
            NAME=json.dumps(about),
            DRIVE=folder.drive,
            FOLDER=folder.relative_to(folder.anchor).as_posix(),
            NETWORK="yes" if desk.online else "no",
            WRITES="yes" if limits.writes else "no",
            HIDDEN="|".join(limits.hidden),
        )

    def _script(self, do: str, name: str, **variables: str) -> list[str]:
        return inside(
            self.distribution.name,
            *(*DESK_SCRIPT, do, name),
            **{"DISPLAY": ":7", "TZ": time_zone(), **variables},
        )

    async def _run(self, do: str, name: str, timeout: float) -> None:
        await run_inside(
            self.distribution.name, *DESK_SCRIPT, do, name, timeout=timeout
        )

    def _info(self, line: str) -> DeskInfo:
        name, running, size, created, about = line.split("\t", 4)
        said = json.loads(about)
        return DeskInfo(
            place=self.id,
            id=name,
            session=said["session"],
            creature=said["creature"],
            running=running == "yes",
            size_bytes=int(size) if size else None,
            created=created,
        )


async def _wsl_works() -> bool:
    try:
        await wsl("--status")
    except WslError:
        return False
    return True


__all__ = ["WslPlace"]
