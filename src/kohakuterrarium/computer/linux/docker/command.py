"""Run the ``docker`` command."""

import shutil
from collections.abc import Callable

from kohakuterrarium.computer.commands import run_command
from kohakuterrarium.computer.errors import PlaceUnavailableError

ASK_S = 20.0


class DockerError(PlaceUnavailableError):
    """A docker command failed; the text is what docker said last."""


class DockerMissingError(DockerError):
    """There is no docker command on this computer."""


async def docker(
    *arguments: str,
    input: bytes | None = None,
    timeout: float | None = ASK_S,
    on_line: Callable[[str], None] | None = None,
) -> str:
    """Run ``docker`` with ``arguments`` and return its output."""
    program = shutil.which("docker")
    if program is None:
        raise DockerMissingError("Docker is not installed on this computer")
    return await run_command(
        [program, *arguments],
        name=f"docker {arguments[0]}",
        failure=DockerError,
        input=input,
        timeout=timeout,
        on_line=on_line,
    )
