"""The place ``linux.direct``: virtual screens on the Linux computer KT itself runs on."""

import asyncio
import importlib.util
import json
import os
import shutil
import signal
import subprocess
import sys
from dataclasses import asdict, replace
from datetime import datetime, timezone
from pathlib import Path

from kohakuterrarium.computer.errors import PlaceUnavailableError, ScreenLostError
from kohakuterrarium.computer.linux.bundle import SYSTEM
from kohakuterrarium.computer.linux.direct.sound import DeskOutput, output_here
from kohakuterrarium.computer.linux.direct.xlib import XlibPackage
from kohakuterrarium.computer.linux.names import desk_name, time_zone
from kohakuterrarium.computer.linux.screen import (
    USERS_LINUX,
    USERS_LINUX_HEARD,
    LinuxScreen,
)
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
from kohakuterrarium.computer.shared.reader_package import (
    ReaderPackage,
    runtime_for_here,
)
from kohakuterrarium.utils.config_dir import config_path

# Programs a desk needs, and the Debian and Ubuntu packages they come in.
PROGRAMS = {
    "Xvfb": "xvfb",
    "xdpyinfo": "x11-utils",
    "xset": "x11-xserver-utils",
    "openbox": "openbox",
    "tint2": "tint2",
    "dbus-launch": "dbus-x11",
}
# Kept from the environment of KohakuTerrarium; the rest may hold keys.
KEPT = ("PATH", "LANG", "LC_ALL", "USER", "LOGNAME", "SHELL")
SIZE_MB = 110
FIRST_DISPLAY = 70
END_S = 5.0
SAID_CHARS = 400
# A desk may use every processor and gives way to the programs of the user.
GIVING_WAY = ("nice", "-n", "10")
# Where a screen puts its socket and its lock.
SOCKETS = "/tmp"
# How the running desk plays, in its folder.
OUTPUT = "output.json"


class DirectPlace:
    """Each desk is a screen with a home folder of its own; nothing keeps its programs
    from the user's files. Set up is only what the hand
    needs to work and to read words; the programs come from the system."""

    id = "linux.direct"

    def __init__(self, folder: Path | None = None) -> None:
        self._folder = folder
        self._starting = asyncio.Lock()
        self._work = SetUp()

    @property
    def folder(self) -> Path:
        return self._folder or config_path() / "computer" / "desks"

    @property
    def hand_folder(self) -> Path:
        """Where all that is set up lies."""
        return self.folder / "hand"

    @property
    def xlib(self) -> XlibPackage:
        return XlibPackage(self.hand_folder)

    @property
    def reader(self) -> ReaderPackage:
        return ReaderPackage(self.hand_folder)

    @property
    def features(self) -> Features:
        deaf, installs = output_here().missing, self.xlib.there or self.reader.there
        known = USERS_LINUX if deaf else USERS_LINUX_HEARD
        return replace(known, installs=installs, deaf=deaf)

    async def state(self) -> PlaceState:
        if not sys.platform.startswith("linux"):
            return PlaceState(NOT_HERE, "not_linux", "this computer does not run Linux")
        missing = [name for name in PROGRAMS if shutil.which(name) is None]
        if missing:
            packages = " ".join(dict.fromkeys(PROGRAMS[name] for name in missing))
            detail = (
                f"{', '.join(missing)}. Debian, Ubuntu: "
                f"sudo apt-get install -y {packages}"
            )
            return PlaceState(NOT_HERE, "programs_missing", detail)
        works = self._has_xlib()
        if self._work.running:
            stage = self._work.stage
            return PlaceState(SETTING_UP, "installing", stage, usable=works)
        if not works:
            return PlaceState(CAN_SET_UP, "hand_missing", self._work.fault, SIZE_MB)
        if self.reader.there or runtime_for_here() is None:
            return PlaceState(READY)
        return PlaceState(READY, "reader_missing", self._work.fault, SIZE_MB)

    def _has_xlib(self) -> bool:
        return self.xlib.there or importlib.util.find_spec("Xlib") is not None

    async def set_up(self, report: Report) -> None:
        state = await self.state()
        if state.status == NOT_HERE:
            raise PlaceUnavailableError(state.detail)
        await self._work.run(self._set_up, report)

    async def _set_up(self, report: Report) -> None:
        if not self._has_xlib():
            await self.xlib.get(report)
        if (runtime := runtime_for_here()) is not None and not self.reader.there:
            await self.reader.get(runtime, report)

    async def open(self, desk: Desk) -> LinuxScreen:
        if not desk.online:
            raise PlaceUnavailableError(
                f"{self.id} cannot keep a desktop from the network; another place can"
            )
        home = self.folder / self.desk_id(desk)
        async with self._starting:
            if not _is_running(home):
                await asyncio.to_thread(_prepare, home, desk)
                await self._start(home, desk)
        variables = _assigned(self._environment(home))
        hand = [*GIVING_WAY, "env", "-i", *variables, "sh", str(SYSTEM / "hand.sh")]
        try:
            return await LinuxScreen.connect(desk.held(hand, str(home), SOCKETS))
        except ScreenLostError as exc:
            if _is_running(home):
                raise
            said = _said(home)
            raise PlaceUnavailableError(f"the desktop did not start: {said}") from exc

    async def stop(self, desk: Desk) -> None:
        await _end(self.folder / self.desk_id(desk))

    def desk_id(self, desk: Desk) -> str:
        return f"desk-{desk_name(desk)}"

    async def remove(self, desk_id: str) -> None:
        for home in _homes(self.folder):
            if home.name == desk_id:
                await _end(home)
                await asyncio.to_thread(shutil.rmtree, home)

    async def clear(self) -> None:
        self._work.forget()
        for home in _homes(self.folder):
            await self.remove(home.name)
        await asyncio.to_thread(shutil.rmtree, self.hand_folder, True)

    async def desks(self, sizes: bool = True) -> list[DeskInfo]:
        return await asyncio.to_thread(
            lambda: [self._info(home, sizes) for home in _homes(self.folder)]
        )

    async def _start(self, home: Path, desk: Desk) -> None:
        run = home / "run"
        screen = [*GIVING_WAY, "sh", str(SYSTEM / "desktop.sh")]
        argv = desk.held(screen, str(home), SOCKETS)
        (run / "display").write_text(str(_free_display()), encoding="utf-8")
        about = json.dumps(asdict(output_here()))
        (run / OUTPUT).write_text(about, encoding="utf-8")
        with open(run / "log", "wb") as log:
            process = await asyncio.create_subprocess_exec(
                *argv,
                env=self._environment(home),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=log,
                start_new_session=True,
            )
        (run / "pid").write_text(str(process.pid), encoding="utf-8")

    def _environment(self, home: Path) -> dict[str, str]:
        kept = {name: os.environ[name] for name in KEPT if name in os.environ}
        run, code = home / "run", [SYSTEM.parents[3]]
        if self.xlib.there:
            code.append(self.xlib.path)
        if (reader := self.reader).there:
            code.append(reader.path)
            kept["KT_READER"] = str(reader.networks)
        return {
            **kept,
            **_output_of(run).environment(run, f"kt-{home.name}"),
            "HOME": str(home / "home"),
            "XDG_RUNTIME_DIR": str(run),
            "DISPLAY": f":{(run / 'display').read_text('utf-8')}",
            "TZ": time_zone(),
            "KT_RUN": str(run),
            "KT_PYTHON": sys.executable,
            "KT_CODE": os.pathsep.join(map(str, code)),
        }

    def _info(self, home: Path, sizes: bool) -> DeskInfo:
        about = home / "desk.json"
        said = json.loads(about.read_text("utf-8"))
        made = datetime.fromtimestamp(about.stat().st_mtime, timezone.utc)
        return DeskInfo(
            place=self.id,
            id=home.name,
            session=said["session"],
            creature=said["creature"],
            running=_is_running(home),
            size_bytes=_size(home) if sizes else None,
            created=made.isoformat(),
        )


def _homes(folder: Path) -> list[Path]:
    return sorted(path.parent for path in folder.glob("desk-*/desk.json"))


def _prepare(home: Path, desk: Desk) -> None:
    (home / "home").mkdir(parents=True, exist_ok=True)
    run = home / "run"
    run.mkdir(mode=0o700, exist_ok=True)
    (run / "ready").unlink(missing_ok=True)
    about = home / "desk.json"
    if not about.exists():
        said = {"session": desk.session, "creature": desk.creature}
        about.write_text(json.dumps(said), encoding="utf-8")


def _output_of(run: Path) -> DeskOutput:
    """How the desk plays that was started last; one of an older version does not."""
    said = run / OUTPUT
    return DeskOutput(**json.loads(said.read_text("utf-8")) if said.exists() else {})


def _assigned(values: dict[str, str]) -> list[str]:
    return [f"{name}={value}" for name, value in values.items()]


def _said(home: Path) -> str:
    text = (home / "run" / "log").read_text("utf-8", "replace")
    return text.strip()[-SAID_CHARS:]


def _free_display() -> int:
    number = FIRST_DISPLAY
    abstract = Path("/proc/net/unix").read_text("utf-8", "replace").split()
    while (
        os.path.exists(f"/tmp/.X{number}-lock")
        or os.path.exists(f"/tmp/.X11-unix/X{number}")
        or f"@/tmp/.X11-unix/X{number}" in abstract
    ):
        number += 1
    return number


def _is_running(home: Path) -> bool:
    try:
        pid = (home / "run" / "pid").read_text("utf-8")
        return b"desktop.sh" in Path("/proc", pid, "cmdline").read_bytes()
    except OSError:
        return False


def _programs_of(home: Path) -> list[int]:
    """Every process that was started in the desk, by the folder in its environment."""
    mark = f"KT_RUN={home / 'run'}".encode()
    found = []
    for path in Path("/proc").glob("[0-9]*/environ"):
        try:
            if mark in path.read_bytes().split(b"\0"):
                found.append(int(path.parent.name))
        except OSError:
            continue
    return found


async def _end(home: Path) -> None:
    for sign in (signal.SIGTERM, getattr(signal, "SIGKILL", signal.SIGTERM)):
        for pid in await asyncio.to_thread(_programs_of, home):
            try:
                os.kill(pid, sign)
            except ProcessLookupError:
                continue
        until = asyncio.get_running_loop().time() + END_S
        while asyncio.get_running_loop().time() < until:
            if not await asyncio.to_thread(_programs_of, home):
                return
            await asyncio.sleep(0.1)


def _size(home: Path) -> int:
    total = 0
    for folder, _, files in os.walk(home):
        for name in files:
            try:
                total += os.lstat(os.path.join(folder, name)).st_size
            except OSError:
                continue
    return total


__all__ = ["DirectPlace"]
