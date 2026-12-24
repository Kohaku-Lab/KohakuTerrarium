"""Run one program without a console window and return what it wrote."""

import asyncio
import subprocess
from collections.abc import Callable, Mapping, Sequence

from kohakuterrarium.computer.errors import PlaceUnavailableError

SHOWN_CHARS = 400


async def run_command(
    argv: Sequence[str],
    *,
    name: str,
    failure: type[PlaceUnavailableError] = PlaceUnavailableError,
    input: bytes | None = None,
    timeout: float | None = None,
    on_line: Callable[[str], None] | None = None,
    env: Mapping[str, str] | None = None,
) -> str:
    """The output of ``argv``; ``on_line`` gets each line of its messages at once.

    An error code or no end within ``timeout`` raises ``failure``, which begins
    with ``name`` and says what the program said last.
    """
    process = await asyncio.create_subprocess_exec(
        *argv,
        stdin=subprocess.PIPE if input is not None else subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=env,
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
            raise failure(f"{name} gave no answer within {timeout:g} s") from exc
        raise
    text = out.decode("utf-8", "replace")
    if code:
        last = " ".join((said or text.split("\n"))[-3:]).strip()
        raise failure(f"{name}: {last[-SHOWN_CHARS:] or code}")
    return text
