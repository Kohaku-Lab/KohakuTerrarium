"""The image of the Linux desktop: whether it is there, building and deleting it."""

import re
from collections.abc import Callable

from kohakuterrarium.computer.errors import PlaceUnavailableError
from kohakuterrarium.computer.linux.bundle import image_files, image_version, packed
from kohakuterrarium.computer.linux.docker.command import DockerError, docker
from kohakuterrarium.computer.places.protocol import Report
from kohakuterrarium.computer.places.setup import SetUp

REPOSITORY = "kohakuterrarium-desktop"
_STAGE = re.compile(r"^#\d+ \[(?:[\w-]+ +)?(\d+)/(\d+)\]")
# The step after which only the good reader of words is missing.
_READER = re.compile(r"^#\d+ \[.+\] RUN .*reader\.sh")
# What a step wrote, after the seconds since it began.
_SAID = re.compile(r"^#\d+ \d+\.\d+ (.+)")


class DesktopImage:
    """The image of this version of KohakuTerrarium; one build at a time."""

    def __init__(self, repository: str = REPOSITORY) -> None:
        self.repository = repository
        self.name = f"{repository}:{image_version()}"
        # the same desktop without the good reader of words
        self.plain = f"{self.name}-plain"
        self.set_up = SetUp()

    async def exists(self) -> bool:
        return self.name in await self._listed()

    async def usable(self) -> str:
        """The image new desks are made of: this version's, or else the newest there is."""
        listed = await self._listed()
        best = (name for name in (self.name, self.plain) if name in listed)
        return next(best, listed[0] if listed else "")

    async def build(self, report: Report) -> None:
        """Build the image, or wait for the build that runs; it survives the caller."""
        await self.set_up.run(self._build, report)

    async def delete(self) -> None:
        """Delete the image in use, and those of other versions that nothing uses."""
        self.set_up.forget()
        used = await self.usable()
        for name in await self._listed():
            try:
                await docker("image", "rm", name, timeout=None)
            except DockerError:
                if name == used:
                    raise

    async def _listed(self) -> list[str]:
        """The images of the desktop of any version, the newest first."""
        listed = await docker(
            *("image", "ls", "--format", "{{.Repository}}:{{.Tag}}", self.repository)
        )
        return [name for name in listed.split() if not name.endswith(":<none>")]

    async def _build(self, report: Report) -> None:
        only_the_reader, said = False, ""

        def note(line: str) -> None:
            nonlocal only_the_reader, said
            if line.startswith("#") and " ERROR: " not in line:
                wrote = _SAID.match(line)
                said = wrote[1] if wrote else ""
            only_the_reader = only_the_reader or bool(_READER.match(line))
            if found := _STAGE.match(line):
                report(f"step {found[1]} of {found[2]}")

        try:
            await self._make(self.name, "reading", note)
        except DockerError as exc:
            # docker itself only says that the step failed
            cause = said or exc
            if not only_the_reader:
                raise PlaceUnavailableError(
                    f"the desktop could not be built: {cause}"
                ) from exc
            if self.plain not in await self._listed():
                await self._make(self.plain, "desktop", note)
            raise PlaceUnavailableError(
                f"the desktop works, but its good reader of words is missing: {cause}"
            ) from exc

    async def _make(self, name: str, stage: str, note: Callable[[str], None]) -> None:
        await docker(
            *("build", "--tag", name, "--target", stage),
            *("--label", "kohakuterrarium.desktop=1"),
            "--progress=plain",
            "-",
            input=packed(image_files()),
            timeout=None,
            on_line=note,
        )
