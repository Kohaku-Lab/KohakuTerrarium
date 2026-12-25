"""The place ``linux.docker``: one container for the desk of each creature."""

import asyncio
import contextlib
import csv
import io
import json
import os
from dataclasses import replace
from typing import Any

from kohakuterrarium.computer.errors import PlaceUnavailableError
from kohakuterrarium.computer.linux.bundle import hand_files, packed
from kohakuterrarium.computer.linux.docker.command import (
    DockerError,
    DockerMissingError,
    docker,
)
from kohakuterrarium.computer.linux.docker.image import DesktopImage
from kohakuterrarium.computer.linux.docker.limits import cover_folder, set_network
from kohakuterrarium.computer.linux.names import desk_name, home_name, time_zone
from kohakuterrarium.computer.linux.screen import OWN_LINUX, LinuxScreen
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
from kohakuterrarium.modules.sandbox.services import FolderLimits

LABEL = "kohakuterrarium.desk"
WORK_FOLDER = "/work"
SHARED_MEMORY = "1g"
# Against 1024 of any other container: a desk may use every processor and gives way.
CPU_SHARES = "128"
START_S = 60.0
STOP_S = 30.0
SIZE_S = 120.0
IMAGE_MB, READER_MB = 2200, 60
HAND_COMMAND = ("sh", "/opt/kt-system/hand.sh")


class DockerPlace:
    """Linux desktops in containers, reached through ``docker exec`` alone."""

    id = "linux.docker"
    features = OWN_LINUX

    def __init__(self, image: DesktopImage | None = None, prefix: str = "kt-desk"):
        self.image = image or DesktopImage()
        self._prefix = prefix
        self._starting: dict[str, asyncio.Lock] = {}
        # what the containers that were started here are held to
        self._held: dict[str, FolderLimits] = {}

    async def state(self) -> PlaceState:
        try:
            kind = await docker("info", "--format", "{{.OSType}}")
        except DockerMissingError as exc:
            return PlaceState(NOT_HERE, "docker_missing", str(exc))
        except DockerError as exc:
            return PlaceState(NOT_HERE, "docker_not_running", str(exc))
        if kind.strip() != "linux":
            detail = "Docker runs Windows containers here; the desktop needs Linux ones"
            return PlaceState(NOT_HERE, "docker_windows_containers", detail)
        work, there = self.image.set_up, await self.image.usable()
        if work.running:
            return PlaceState(SETTING_UP, "building", work.stage, usable=bool(there))
        if not there:
            return PlaceState(CAN_SET_UP, "image_missing", work.fault, IMAGE_MB)
        if there == self.image.name:
            return PlaceState(READY)
        size = READER_MB if there == self.image.plain else IMAGE_MB
        return PlaceState(READY, "image_older", work.fault, size)

    async def set_up(self, report: Report) -> None:
        if not await self.image.exists():
            await self.image.build(report)

    async def open(self, desk: Desk) -> LinuxScreen:
        name = self.desk_id(desk)
        async with self._starting.setdefault(name, asyncio.Lock()):
            await self._start(name, desk)
        command = ["docker", "exec", "--interactive", "--user", "kt", name]
        return await LinuxScreen.connect([*command, *HAND_COMMAND])

    async def stop(self, desk: Desk) -> None:
        name = self.desk_id(desk)
        self._held.pop(name, None)
        if await self._status(name) == "running":
            await docker("stop", "--time", "3", name, timeout=STOP_S)

    async def remove(self, desk_id: str) -> None:
        known = {info.id for info in await self.desks(sizes=False)}
        if desk_id in known:
            await docker("rm", "--force", "--volumes", desk_id, timeout=STOP_S)

    async def clear(self) -> None:
        for info in await self.desks(sizes=False):
            await self.remove(info.id)
        await self.image.delete()

    async def desks(self, sizes: bool = True) -> list[DeskInfo]:
        """The desktops of this KohakuTerrarium; measuring their size takes a while."""
        names = await docker(
            *("ps", "--all", "--quiet", "--filter", f"label={LABEL}={home_name()}")
        )
        if not names.split():
            return []
        asked = ["inspect", *(["--size"] if sizes else []), *names.split()]
        found = json.loads(await docker(*asked, timeout=SIZE_S))
        return [self._info(row) for row in found]

    def desk_id(self, desk: Desk) -> str:
        """The container of ``desk``: one per creature, session and KohakuTerrarium."""
        return f"{self._prefix}-{desk_name(desk)}"

    async def _status(self, name: str) -> str:
        found = await docker(
            *("ps", "--all", "--filter", f"name=^{name}$", "--format", "{{.State}}")
        )
        return found.strip()

    async def _start(self, name: str, desk: Desk) -> None:
        status = await self._status(name)
        limits = replace(desk.limits, confined=False, rules="")
        if status == "running" and self._held.get(name, FolderLimits()) == limits:
            return
        if status == "running":
            await docker("stop", "--time", "3", name, timeout=STOP_S)
        if not status:
            if not (image := await self.image.usable()):
                raise PlaceUnavailableError("the desktop is not set up yet")
            await docker(*self._create(name, desk, image), timeout=START_S)
        else:
            with contextlib.suppress(DockerError):
                await docker("update", "--cpu-shares", CPU_SHARES, name)
        await docker(
            *("cp", "-", f"{name}:/opt"),
            input=packed({f"kt/{n}": data for n, data in hand_files().items()}),
        )
        # before it runs, so that nothing in it is online for a moment
        await set_network(name, desk.online)
        await docker("start", name, timeout=START_S)
        self._held[name] = limits
        if desk.folder is not None:
            try:
                await cover_folder(name, WORK_FOLDER, limits)
            except DockerError:
                await self.stop(desk)
                raise

    def _create(self, name: str, desk: Desk, image: str) -> list[str]:
        command = ["create", "--name", name, "--hostname", "desktop", "--init"]
        command += ["--label", f"{LABEL}={home_name()}"]
        command += ["--label", f"{LABEL}.session={desk.session}"]
        command += ["--label", f"{LABEL}.creature={desk.creature}"]
        command += ["--shm-size", SHARED_MEMORY, "--cpu-shares", CPU_SHARES]
        command += ["--network", "bridge" if desk.network else "none"]
        if desk.folder is not None:
            command += ["--mount", _mount(str(desk.folder))]
        command += ["--env", f"TZ={time_zone()}"]
        if hasattr(os, "getuid"):
            command += ["--env", f"KT_UID={os.getuid()}"]
            command += ["--env", f"KT_GID={os.getgid()}"]
        for option, flag in (("memory", "--memory"), ("cpus", "--cpus")):
            if value := desk.options.get(option):
                command += [flag, str(value)]
        return [*command, image]

    def _info(self, row: dict[str, Any]) -> DeskInfo:
        labels = row["Config"]["Labels"]
        return DeskInfo(
            place=self.id,
            id=row["Name"].lstrip("/"),
            session=labels.get(f"{LABEL}.session", ""),
            creature=labels.get(f"{LABEL}.creature", ""),
            running=row["State"]["Running"],
            size_bytes=row.get("SizeRw"),
            created=row["Created"],
        )


def _mount(folder: str) -> str:
    """The value of ``--mount``, which Docker reads as one line of CSV."""
    line = io.StringIO()
    fields = ["type=bind", f"source={folder}", f"target={WORK_FOLDER}"]
    csv.writer(line, lineterminator="").writerow(fields)
    return line.getvalue()


__all__ = ["DockerPlace"]
