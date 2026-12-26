"""The place ``android``: a phone of its own for each creature, without a window."""

import asyncio
import shutil
from collections.abc import Callable, Collection
from datetime import datetime, timezone
from pathlib import Path

from kohakuterrarium.computer.android.acceleration import missing_acceleration
from kohakuterrarium.computer.android.hand.program import put_program
from kohakuterrarium.computer.android.phone.adb import AdbServer
from kohakuterrarium.computer.android.phone.files import (
    BASE,
    HEIGHT,
    WIDTH,
    About,
    PhoneFiles,
)
from kohakuterrarium.computer.android.phone.network import set_network
from kohakuterrarium.computer.android.phone.programs import kept_environment
from kohakuterrarium.computer.android.phone.running import RunningPhone, Starter
from kohakuterrarium.computer.android.screen import PhoneScreen
from kohakuterrarium.computer.android.sdk.sdk import Sdk
from kohakuterrarium.computer.errors import PlaceUnavailableError
from kohakuterrarium.computer.linux.names import desk_name
from kohakuterrarium.computer.places.protocol import (
    CAN_SET_UP,
    NOT_HERE,
    READY,
    SETTING_UP,
    Desk,
    DeskInfo,
    Features,
    Licence,
    PlaceState,
    Report,
)
from kohakuterrarium.computer.steps.kinds import OF_A_DESKTOP
from kohakuterrarium.utils.config_dir import config_path
from kohakuterrarium.utils.fetching.once import SetUp

WHOLE_MB, PHONE_MB = 6900, 3300
# Ways to draw, the graphics card first; a computer without one has the second.
DRAWINGS = ("host", "swiftshader_indirect")
PREPARED = " && ".join(
    (
        *(
            f"settings put global {name}_animation_scale 0"
            for name in ("window", "transition")
        ),
        "settings put global animator_duration_scale 0",
        "settings put system screen_off_timeout 2147483647",
        "settings put secure clipboard_show_access_notifications 0",
        "svc power stayon true",
        "locksettings set-disabled true",
        "input keyevent WAKEUP",
        "input keyevent HOME",
    )
)
SETTLE_S = 5.0
ABOUT = (
    f"an Android phone of your own, {WIDTH}x{HEIGHT}. A click is a tap, a right click "
    "a long press; `key` also takes `back`, `home` and `recents`; `run` runs in the "
    "shell of the phone, `listen` records what the apps play. The project folder is not in it: `computer_look` names the "
    "`adb` command that installs apps and copies files"
)


class AndroidPlace:
    """Phones in Google's emulator; the first one is prepared, the others are copies."""

    id = "android"
    features = Features(steps=OF_A_DESKTOP | {"listen"}, about=ABOUT, sleeps=True)

    def __init__(
        self,
        folder: Path | None = None,
        sdk: Sdk | None = None,
        lacking: Callable[[], str] = missing_acceleration,
    ) -> None:
        self._given = folder
        self._given_sdk = sdk
        self._lacking = lacking
        self._work = SetUp()
        self._running: dict[str, RunningPhone] = {}
        self._changing: dict[str, asyncio.Lock] = {}
        self._parts: tuple[Sdk, PhoneFiles, AdbServer, Starter] | None = None

    @property
    def folder(self) -> Path:
        return self._given or config_path() / "computer" / "android"

    @property
    def sdk(self) -> Sdk:
        return self._made()[0]

    @property
    def files(self) -> PhoneFiles:
        return self._made()[1]

    async def state(self) -> PlaceState:
        if not self.sdk.host.supported:
            detail = "Google makes no Android emulator for this kind of computer"
            return PlaceState(NOT_HERE, "no_emulator", detail)
        if self._work.running:
            return PlaceState(SETTING_UP, "installing", self._work.stage)
        there, ready = await asyncio.to_thread(self._there)
        if ready:
            return PlaceState(READY)
        if there:
            return PlaceState(CAN_SET_UP, "phone_missing", self._work.fault, PHONE_MB)
        return PlaceState(CAN_SET_UP, "sdk_missing", self._work.fault, WHOLE_MB)

    async def open_licences(self) -> list[Licence]:
        """The terms the user has to accept before ``set_up``."""
        return await self.sdk.open_licences()

    async def accept(self, fingerprints: list[str]) -> None:
        await self.sdk.accept(fingerprints)

    async def set_up(self, report: Report) -> None:
        await self._work.run(self._set_up, report)

    async def _set_up(self, report: Report) -> None:
        if (await asyncio.to_thread(self._there))[1]:
            return
        if lacking := self._lacking():
            raise PlaceUnavailableError(lacking)
        await self.sdk.get(report)
        report("starting Android for the first time")
        await self._prepare()

    async def open(self, desk: Desk) -> PhoneScreen:
        name = self.desk_id(desk)
        async with self._lock(name):
            running = await self._run(name, desk)
        serial, port = running.phone.serial, running.phone.server.port
        note = (
            "From the user's computer this phone is reached with "
            f'"{self.sdk.adb}" -P {port} -s {serial}'
        )
        return await PhoneScreen.connect(running, note)

    async def stop(self, desk: Desk) -> None:
        """Put the phone to sleep; it wakes with its programs open."""
        await self._end(self.desk_id(desk))

    def desk_id(self, desk: Desk) -> str:
        return f"phone-{desk_name(desk)}"

    async def remove(self, desk_id: str) -> None:
        if desk_id not in await asyncio.to_thread(self.files.names):
            return
        await self._end(desk_id)
        await asyncio.to_thread(self.files.remove, desk_id)

    async def clear(self) -> None:
        self._work.forget()
        for name in await asyncio.to_thread(self.files.names):
            await self.remove(name)
        await self._end(BASE)
        await asyncio.to_thread(self.files.remove, BASE)
        await asyncio.to_thread(self.sdk.delete)

    async def desks(self, sizes: bool = True) -> list[DeskInfo]:
        if not self.files.folder.is_dir():
            return []
        running = await self._made()[3].names()
        return await asyncio.to_thread(self._desks, running, sizes)

    async def _prepare(self) -> None:
        """Make the phone the others are copied from; it falls asleep when it is ready."""
        _, files, server, starter = self._made()
        await self._end(BASE)
        await asyncio.to_thread(files.make_base, self.sdk.host)
        for drawing in DRAWINGS:
            try:
                running = await starter.start(BASE, drawing)
                break
            except PlaceUnavailableError:
                if drawing == DRAWINGS[-1]:
                    raise
        try:
            await put_program(running.phone, self.folder)
            said = await running.phone.shell(PREPARED)
            if said.code:
                raise PlaceUnavailableError(f"Android gave a fault: {said.text}")
            await asyncio.sleep(SETTLE_S)
        finally:
            await running.sleep()
            await server.rest()
        await asyncio.to_thread(files.write_about, BASE, About(drawing=drawing))

    async def _run(self, name: str, desk: Desk) -> RunningPhone:
        _, files, _, starter = self._made()
        running = self._running.get(name)
        if running is None or not await running.alive():
            running = await starter.find(name)
        if running is None:
            if not (await asyncio.to_thread(self._there))[1]:
                raise PlaceUnavailableError("the phone is not set up yet")
            if not files.exists(name):
                await self._copy(name, desk)
            running = await starter.start(name, files.about(name).drawing)
        self._running[name] = running
        await put_program(running.phone, self.folder)
        await set_network(running.phone, desk.online)
        return running

    async def _copy(self, name: str, desk: Desk) -> None:
        files = self.files
        free = (await asyncio.to_thread(shutil.disk_usage, self.folder)).free
        if free < PHONE_MB * 1_000_000:
            raise PlaceUnavailableError(
                f"a phone needs {PHONE_MB} MB on the disk, and {free // 1_000_000} MB "
                "are free"
            )
        drawing = files.about(BASE).drawing
        await asyncio.to_thread(files.copy_base, name)
        about = About(desk.session, desk.creature, drawing)
        await asyncio.to_thread(files.write_about, name, about)

    async def _end(self, name: str) -> None:
        _, _, server, starter = self._made()
        async with self._lock(name):
            running = self._running.pop(name, None)
            if running is None:
                running = await starter.find(name)
            if running is not None:
                await running.sleep()
                await server.rest()

    def _lock(self, name: str) -> asyncio.Lock:
        return self._changing.setdefault(name, asyncio.Lock())

    def _there(self) -> tuple[bool, bool]:
        """Whether Google's programs are there, and the prepared phone too (blocking)."""
        sdk, files, *_ = self._made()
        there = sdk.folder is not None
        return there, there and bool(files.about(BASE).drawing)

    def _desks(self, running: Collection[str], sizes: bool) -> list[DeskInfo]:
        files = self.files
        return [
            DeskInfo(
                place=self.id,
                id=name,
                session=files.about(name).session,
                creature=files.about(name).creature,
                running=name in running,
                size_bytes=files.size(name) if sizes else None,
                created=datetime.fromtimestamp(
                    files.made(name), timezone.utc
                ).isoformat(),
            )
            for name in files.names()
        ]

    def _made(self) -> tuple[Sdk, PhoneFiles, AdbServer, Starter]:
        """The parts, made at the first use, when the config folder is known."""
        if self._parts is None:
            sdk = self._given_sdk or Sdk(self.folder / "sdk")
            phones = self.folder / "phones"
            server = AdbServer(
                lambda: sdk.adb, self.folder / "adb.port", self._environment
            )
            starter = Starter(lambda: sdk.emulator, server, phones, self._environment)
            self._parts = sdk, PhoneFiles(phones), server, starter
        return self._parts

    def _environment(self) -> dict[str, str]:
        """What Google's programs get: folders of our own in place of the user's."""
        home = self.folder / "home"
        home.mkdir(parents=True, exist_ok=True)
        sdk = str(self.sdk.folder or self.sdk.own)
        return kept_environment() | {
            "ANDROID_USER_HOME": str(home),
            "ANDROID_EMULATOR_HOME": str(home),
            "ANDROID_AVD_HOME": str(self.folder / "phones"),
            "ANDROID_SDK_ROOT": sdk,
            "ANDROID_HOME": sdk,
        }


__all__ = ["AndroidPlace"]
