"""The image of the Linux desktop: whether it is there, and building it."""

import asyncio
import re

from kohakuterrarium.computer.errors import PlaceUnavailableError
from kohakuterrarium.computer.linux.bundle import image_files, image_version, packed
from kohakuterrarium.computer.linux.docker.command import DockerError, docker
from kohakuterrarium.computer.places.protocol import Report

REPOSITORY = "kohakuterrarium-desktop"
_STAGE = re.compile(r"^#\d+ \[(\d+)/(\d+)\]")


class DesktopImage:
    """The image of this version of KohakuTerrarium; one build at a time."""

    def __init__(self, repository: str = REPOSITORY) -> None:
        self.name = f"{repository}:{image_version()}"
        self._building: asyncio.Task | None = None
        self.stage = ""

    @property
    def building(self) -> bool:
        return self._building is not None and not self._building.done()

    async def exists(self) -> bool:
        listed = await docker("image", "ls", "--quiet", self.name)
        return bool(listed.strip())

    async def build(self, report: Report) -> None:
        """Build the image, or wait for the build that runs; it survives the caller."""
        if not self.building:
            self._building = asyncio.create_task(self._build(report))
            # a failure nobody waits for any more is in ``state`` as "can be set up"
            self._building.add_done_callback(
                lambda done: done.cancelled() or done.exception()
            )
        await asyncio.shield(self._building)

    async def _build(self, report: Report) -> None:
        def note(line: str) -> None:
            if found := _STAGE.match(line):
                self.stage = f"step {found[1]} of {found[2]}"
                report(self.stage)

        try:
            await docker(
                "build",
                *("--tag", self.name),
                *("--label", "kohakuterrarium.desktop=1"),
                "--progress=plain",
                "-",
                input=packed(image_files()),
                timeout=None,
                on_line=note,
            )
        except DockerError as exc:
            raise PlaceUnavailableError(
                f"the desktop could not be built: {exc}"
            ) from exc
        finally:
            self.stage = ""
