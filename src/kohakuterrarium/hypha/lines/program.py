"""A line through a program that runs here, such as ``ssh`` or ``docker exec``."""

import asyncio
import contextlib
import subprocess
from collections.abc import Callable, Mapping, Sequence

from kohakuterrarium.hypha.errors import LineError
from kohakuterrarium.hypha.lines.line import last_words

CLOSE_S = 3.0
_SAID = 16 * 1024


class ProgramLine:
    """The input and output of a program; its errors say why it ended."""

    def __init__(
        self, process: asyncio.subprocess.Process, explain: Callable[[str], LineError]
    ) -> None:
        self._process, self._explain = process, explain
        self._said = ""
        self._errors = asyncio.create_task(self._keep_errors())

    @classmethod
    async def start(
        cls,
        command: Sequence[str],
        explain: Callable[[str], LineError],
        env: Mapping[str, str] | None = None,
    ) -> "ProgramLine":
        """Start ``command``; ``explain`` makes an error of what it says."""
        process = await asyncio.create_subprocess_exec(
            *command,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=env,
            limit=1024 * 1024,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        return cls(process, explain)

    async def _keep_errors(self) -> None:
        with contextlib.suppress(OSError, ValueError):
            while data := await self._process.stderr.read(4096):
                self._said = (self._said + data.decode("utf-8", "replace"))[-_SAID:]

    async def read(self, size: int) -> bytes:
        try:
            return await self._process.stdout.readexactly(size)
        except (asyncio.IncompleteReadError, OSError):
            raise EOFError from None

    def write(self, data: bytes) -> None:
        self._process.stdin.write(data)

    async def drain(self) -> None:
        try:
            await self._process.stdin.drain()
        except (OSError, RuntimeError):
            # Reading tells the end of the line, with its reason.
            pass

    async def end_input(self) -> None:
        """Tell the program that nothing more comes."""
        with contextlib.suppress(OSError, RuntimeError):
            self._process.stdin.close()
            await self._process.stdin.wait_closed()

    async def close(self) -> None:
        with contextlib.suppress(OSError, RuntimeError):
            self._process.stdin.close()
        try:
            await asyncio.wait_for(self._process.wait(), CLOSE_S)
        except asyncio.TimeoutError:
            with contextlib.suppress(ProcessLookupError):
                self._process.kill()
            await self._process.wait()
        self._errors.cancel()

    async def why(self) -> LineError:
        with contextlib.suppress(asyncio.TimeoutError):
            await asyncio.wait_for(asyncio.shield(self._errors), CLOSE_S)
        return self._explain(self._said)


def plain_reason(said: str) -> LineError:
    """The reason of a program whose words KT does not know."""
    return LineError(last_words(said) or "The line was closed", "closed")


__all__ = ["ProgramLine", "plain_reason"]
