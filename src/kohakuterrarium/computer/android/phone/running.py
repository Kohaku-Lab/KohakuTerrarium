"""Start a virtual phone without a window, and put it to sleep with its programs open."""

import asyncio
import os
from collections.abc import Callable
from contextlib import suppress
from pathlib import Path

from kohakuterrarium.computer.android.phone.adb import (
    AdbServer,
    Phone,
    is_heard,
    usable,
)
from kohakuterrarium.computer.android.phone.programs import Program
from kohakuterrarium.computer.errors import (
    PlaceUnavailableError,
    ScreenError,
    ScreenLostError,
)
from kohakuterrarium.utils.network.local_port import open_local

# The ports an emulator may have, beyond those where others look for one.
PORTS = range(5586, 5682, 2)
# Its pictures are asked for at a port of their own, this much above its console.
PICTURES = 3000
START_S = 300.0
SLEEP_S = 90.0
FIND_S = 20.0
CONSOLE_S = 5.0
ASK_EVERY_S = 0.25
SAID_CHARS = 400
QUIET = (
    *("-no-window", "-no-audio", "-no-boot-anim", "-no-metrics"),
    "-no-location-ui",
)
# The storage of the user appears some seconds after Android says it is up.
BOOTED = "[ -d /sdcard/ ] && getprop sys.boot_completed"
# A phone that is saved while something moves on its screen may never draw again.
SCREEN_OFF = (
    "input keyevent SLEEP; for i in 1 2 3 4 5 6 7 8 9 10; do "
    "dumpsys power | grep -q mWakefulness=Asleep && break; sleep 0.1; done; sleep 0.5"
)
SCREEN_ON = "input keyevent WAKEUP"
SCREEN_S = 10.0


class RunningPhone:
    """A phone that runs, whether this KohakuTerrarium started it or an earlier one."""

    def __init__(
        self,
        name: str,
        folder: Path,
        console: int,
        phone: Phone,
        program: Program | None,
    ) -> None:
        self.name = name
        self.folder = folder
        self.console = console
        self.phone = phone
        self._program = program

    async def alive(self) -> bool:
        if self._program is not None and not self._program.alive:
            return False
        return await _name_at(self.console, self.folder) == self.name

    async def sleep(self) -> None:
        """Save everything as it is and end; what hangs is ended without saving."""
        with suppress(ScreenError):
            await self.phone.shell(SCREEN_OFF, timeout=SCREEN_S)
        with suppress(OSError, asyncio.TimeoutError):
            await asyncio.wait_for(_console(self.console, "kill"), SLEEP_S)
        now = asyncio.get_running_loop().time
        until = now() + SLEEP_S
        while is_heard(self.console) or is_heard(self.console + 1):
            if now() > until:
                break
            await asyncio.sleep(ASK_EVERY_S)
        # It may still save after nobody can talk to it any more.
        if self._program is not None:
            if not await self._program.ended(max(10, until - now())):
                await self._program.kill()


class Starter:
    """Starts phones with one emulator, and finds those that still run."""

    def __init__(
        self,
        emulator: Callable[[], Path],
        server: AdbServer,
        folder: Path,
        environment: Callable[[], dict[str, str]],
    ) -> None:
        self._emulator = emulator
        self._server = server
        self._folder = folder
        self._environment = environment
        self._choosing = asyncio.Lock()
        self._taken: set[int] = set()

    async def names(self) -> dict[str, int]:
        """Every phone of this folder that runs now, with its console port."""
        consoles = [console for console in PORTS if not usable(console)]
        names = await asyncio.gather(
            *(_name_at(console, self._folder) for console in consoles)
        )
        return {name: console for name, console in zip(names, consoles) if name}

    async def find(self, name: str) -> RunningPhone | None:
        """The phone ``name``, if an earlier KohakuTerrarium left it running."""
        console = (await self.names()).get(name)
        if console is None:
            return None
        await self._server.start()
        await self._server.tell_of(console)
        found = self._running(name, console, None)
        until = asyncio.get_running_loop().time() + FIND_S
        while asyncio.get_running_loop().time() < until:
            with suppress(ScreenError):
                if (await found.phone.shell(BOOTED, timeout=5)).text == "1":
                    return found
            await asyncio.sleep(ASK_EVERY_S)
        raise ScreenLostError("the phone runs, but gives no answer")

    async def start(self, name: str, drawing: str, *options: str) -> RunningPhone:
        """Start ``name`` and wait until Android is up."""
        await self._server.start()
        console = await self._choose_port()
        log = self._folder / f"{name}.log"
        environment = self._environment()
        environment["ANDROID_ADB_SERVER_PORT"] = str(self._server.port)
        try:
            command = [str(self._emulator()), "-avd", name]
            command += ["-ports", f"{console},{console + 1}", "-gpu", drawing]
            command += ["-grpc", str(console + PICTURES), "-grpc-use-token"]
            program = await Program.start(
                [*command, *QUIET, *options], environment, log
            )
            running = self._running(name, console, program)
            try:
                await self._wait(running, program, log)
                await running.phone.shell(SCREEN_ON, timeout=SCREEN_S)
            except BaseException:
                await asyncio.shield(running.sleep())
                raise
            return running
        finally:
            self._taken.discard(console)

    async def _wait(self, running: RunningPhone, program: Program, log: Path) -> None:
        until = asyncio.get_running_loop().time() + START_S
        while asyncio.get_running_loop().time() < until:
            if not program.alive:
                said = await asyncio.to_thread(_last_words, log)
                raise PlaceUnavailableError(f"the phone did not start: {said}")
            with suppress(ScreenError):
                if (await running.phone.shell(BOOTED, timeout=5)).text == "1":
                    return
            await asyncio.sleep(ASK_EVERY_S)
        raise PlaceUnavailableError(f"the phone did not start within {START_S:g} s")

    async def _choose_port(self) -> int:
        async with self._choosing:
            for console in PORTS:
                ports = (console, console + 1, console + PICTURES)
                free = all(usable(port) for port in ports)
                if console not in self._taken and free:
                    self._taken.add(console)
                    return console
        raise PlaceUnavailableError("too many phones run already")

    def _running(
        self, name: str, console: int, program: Program | None
    ) -> RunningPhone:
        phone = Phone(self._server, f"emulator-{console}")
        return RunningPhone(name, self._folder, console, phone, program)


async def _name_at(console: int, folder: Path) -> str:
    """The phone of ``folder`` that the emulator with this console port runs."""
    try:
        said = await asyncio.wait_for(_console(console, "avd path", "quit"), CONSOLE_S)
    except (OSError, asyncio.TimeoutError):
        return ""
    path = Path(said.partition("\r\n")[0])
    try:
        return path.stem if path.parent.samefile(folder) else ""
    except OSError:
        return ""


async def _console(port: int, *commands: str) -> str:
    """Give the emulator orders; its console asks for a word from the home folder."""
    reader, writer = await open_local(port)
    try:
        greeting = (await reader.readuntil(b"OK\r\n")).decode("utf-8", "replace")
        if "auth" in greeting:
            word = await asyncio.to_thread(_console_word)
            writer.write(f"auth {word}\n".encode())
            await reader.readuntil(b"OK\r\n")
        writer.write("".join(f"{command}\n" for command in commands).encode())
        await writer.drain()
        return (await reader.read()).decode("utf-8", "replace")
    except (EOFError, asyncio.LimitOverrunError):
        return ""
    finally:
        writer.close()


def _console_word() -> str:
    path = Path(os.path.expanduser("~")) / ".emulator_console_auth_token"
    return path.read_text("utf-8").strip()


def _last_words(log: Path) -> str:
    lines = log.read_text("utf-8", "replace").splitlines()
    faults = [line for line in lines if "ERROR" in line or "FATAL" in line]
    return " ".join((faults or lines)[-3:])[-SAID_CHARS:] or "it said nothing"
