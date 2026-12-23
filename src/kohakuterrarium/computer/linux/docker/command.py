"""Run the ``docker`` command without a console window."""

import asyncio
import shutil
import subprocess
from collections.abc import Callable

from kohakuterrarium.computer.errors import PlaceUnavailableError

ASK_S = 20.0
SHOWN_CHARS = 400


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
    """Run ``docker`` with ``arguments`` and return its output.

    ``on_line`` gets every line of its messages while it runs.
    """
    program = shutil.which("docker")
    if program is None:
        raise DockerMissingError("Docker is not installed on this computer")
    process = await asyncio.create_subprocess_exec(
        program,
        *arguments,
        stdin=subprocess.PIPE if input is not None else subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    said: list[str] = []

    async def read_messages() -> None:
        while raw := await process.stderr.readline():
            line = raw.decode("utf-8", "replace").strip()
            if line:
                said.append(line)
                del said[:-20]
                if on_line is not None:
                    on_line(line)

    async def write_input() -> None:
        if input is None:
            return
        try:
            process.stdin.write(input)
            await process.stdin.drain()
        except ConnectionError:
            pass
        finally:
            process.stdin.close()

    try:
        out, _, _, code = await asyncio.wait_for(
            asyncio.gather(
                process.stdout.read(), read_messages(), write_input(), process.wait()
            ),
            timeout,
        )
    except BaseException as exc:
        if process.returncode is None:
            process.kill()
            await asyncio.shield(process.wait())
        if isinstance(exc, asyncio.TimeoutError):
            raise DockerError(
                f"docker {arguments[0]} gave no answer within {timeout:g} s"
            ) from exc
        raise
    if code:
        raise DockerError(
            f"docker {arguments[0]}: {' '.join(said[-3:])[-SHOWN_CHARS:] or code}"
        )
    return out.decode("utf-8", "replace")
