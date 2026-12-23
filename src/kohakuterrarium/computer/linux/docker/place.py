"""The place ``linux.docker``: one container for the desk of each creature."""

import asyncio
import hashlib
import json
import os
import time
from typing import Any

from kohakuterrarium.computer.errors import PlaceUnavailableError
from kohakuterrarium.computer.linux.bundle import hand_files, packed
from kohakuterrarium.computer.linux.docker.command import (
    DockerError,
    DockerMissingError,
    docker,
)
from kohakuterrarium.computer.linux.docker.image import DesktopImage
from kohakuterrarium.computer.linux.screen import LINUX_FEATURES, LinuxScreen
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
from kohakuterrarium.utils.config_dir import config_path

LABEL = "kohakuterrarium.desk"
WORK_FOLDER = "/work"
SHARED_MEMORY = "1g"
START_S = 60.0
STOP_S = 30.0
SIZE_S = 120.0
IMAGE_MB = 1900
HAND_COMMAND = ("sh", "/opt/kt-system/hand.sh")


class DockerPlace:
    """Linux desktops in containers, reached through ``docker exec`` alone."""

    id = "linux.docker"
    features = LINUX_FEATURES

    def __init__(self, image: DesktopImage | None = None, prefix: str = "kt-desk"):
        self.image = image or DesktopImage()
        self._prefix = prefix
        self._starting: dict[str, asyncio.Lock] = {}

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
        if self.image.building:
            return PlaceState(SETTING_UP, "building", self.image.stage)
        if not await self.image.exists():
            return PlaceState(CAN_SET_UP, "image_missing", "", IMAGE_MB)
        return PlaceState(READY)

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
        if await self._status(name) == "running":
            await docker("stop", "--time", "3", name, timeout=STOP_S)

    async def remove(self, desk_id: str) -> None:
        known = {info.id for info in await self.desks(sizes=False)}
        if desk_id in known:
            await docker("rm", "--force", "--volumes", desk_id, timeout=STOP_S)

    async def desks(self, sizes: bool = True) -> list[DeskInfo]:
        """The desktops of this KohakuTerrarium; measuring their size takes a while."""
        names = await docker(
            *("ps", "--all", "--quiet", "--filter", f"label={LABEL}={_home()}")
        )
        if not names.split():
            return []
        asked = ["inspect", *(["--size"] if sizes else []), *names.split()]
        found = json.loads(await docker(*asked, timeout=SIZE_S))
        return [self._info(row) for row in found]

    def desk_id(self, desk: Desk) -> str:
        """The container of ``desk``: one per creature, session and KohakuTerrarium."""
        whole = "\0".join((_home(), desk.session, desk.creature))
        return f"{self._prefix}-{hashlib.sha256(whole.encode()).hexdigest()[:16]}"

    async def _status(self, name: str) -> str:
        found = await docker(
            *("ps", "--all", "--filter", f"name=^{name}$", "--format", "{{.State}}")
        )
        return found.strip()

    async def _start(self, name: str, desk: Desk) -> None:
        status = await self._status(name)
        if status == "running":
            return
        if not status:
            if not await self.image.exists():
                raise PlaceUnavailableError("the desktop is not set up yet")
            await docker(*self._create(name, desk), timeout=START_S)
        await docker(
            *("cp", "-", f"{name}:/opt"),
            input=packed({f"kt/{n}": data for n, data in hand_files().items()}),
        )
        await docker("start", name, timeout=START_S)

    def _create(self, name: str, desk: Desk) -> list[str]:
        command = ["create", "--name", name, "--hostname", "desktop", "--init"]
        command += ["--label", f"{LABEL}={_home()}"]
        command += ["--label", f"{LABEL}.session={desk.session}"]
        command += ["--label", f"{LABEL}.creature={desk.creature}"]
        command += ["--shm-size", SHARED_MEMORY]
        command += ["--network", "bridge" if desk.network else "none"]
        if desk.folder is not None:
            mount = f"type=bind,source={desk.folder},target={WORK_FOLDER}"
            command += ["--mount", mount]
        command += ["--env", f"TZ={_time_zone()}"]
        if hasattr(os, "getuid"):
            command += ["--env", f"KT_UID={os.getuid()}"]
            command += ["--env", f"KT_GID={os.getgid()}"]
        for option, flag in (("memory", "--memory"), ("cpus", "--cpus")):
            if value := desk.options.get(option):
                command += [flag, str(value)]
        return [*command, self.image.name]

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


def _time_zone() -> str:
    """The present offset of this computer's clock, as ``TZ`` writes it: ``<+08>-8``."""
    minutes = time.localtime().tm_gmtoff // 60
    hours, rest = divmod(abs(minutes), 60)
    ahead, behind = ("+", "-") if minutes >= 0 else ("-", "+")
    return f"<{ahead}{hours:02}{rest:02}>{behind}{hours}:{rest:02}"


def _home() -> str:
    """A short name of this KohakuTerrarium's config folder; two never share desks."""
    return hashlib.sha256(str(config_path().resolve()).encode()).hexdigest()[:12]


__all__ = ["DockerPlace"]
