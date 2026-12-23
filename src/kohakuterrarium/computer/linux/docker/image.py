"""The image of the Linux desktop: whether it is there, building and deleting it."""

import re

from kohakuterrarium.computer.errors import PlaceUnavailableError
from kohakuterrarium.computer.linux.bundle import image_files, image_version, packed
from kohakuterrarium.computer.linux.docker.command import DockerError, docker
from kohakuterrarium.computer.places.protocol import Report
from kohakuterrarium.computer.places.setup import SetUp

REPOSITORY = "kohakuterrarium-desktop"
_STAGE = re.compile(r"^#\d+ \[(\d+)/(\d+)\]")


class DesktopImage:
    """The image of this version of KohakuTerrarium; one build at a time."""

    def __init__(self, repository: str = REPOSITORY) -> None:
        self.repository = repository
        self.name = f"{repository}:{image_version()}"
        self.set_up = SetUp()

    async def exists(self) -> bool:
        listed = await docker("image", "ls", "--quiet", self.name)
        return bool(listed.strip())

    async def build(self, report: Report) -> None:
        """Build the image, or wait for the build that runs; it survives the caller."""
        await self.set_up.run(self._build, report)

    async def delete(self) -> None:
        """Delete the image, and those of other versions that nothing uses."""
        listed = await docker(
            *("image", "ls", "--format", "{{.Repository}}:{{.Tag}}", self.repository)
        )
        for name in listed.split():
            try:
                await docker("image", "rm", name, timeout=None)
            except DockerError:
                if name == self.name:
                    raise

    async def _build(self, report: Report) -> None:
        def note(line: str) -> None:
            if found := _STAGE.match(line):
                report(f"step {found[1]} of {found[2]}")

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
