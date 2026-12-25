"""The sign-in of a program in KT's app: the program asks, its page answers.

KT shows the address that the program prints and hands over what the user typed, as a
terminal does. The program keeps its login itself; KT neither reads nor stores it.
"""

import asyncio
import re
import shutil
from asyncio.subprocess import PIPE, STDOUT, Process
from collections.abc import Callable
from typing import Any

from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

MINUTES = 20
_ADDRESS = re.compile(r"https://[^\s\"'<>]+")
# A question before the place where the user types.
_ASKED = re.compile(r"^.*> ")


class SignIn:
    """One run of the command ``line`` that signs a program in; ``done`` is called when
    the program has its login.

    ``state`` is ``starting``, ``waiting`` for the user, ``checking`` a code, ``done`` or
    ``failed``.
    """

    def __init__(self, line: str, done: Callable[[], None]) -> None:
        self._line = line.split()
        self._done = done
        self._process: Process | None = None
        self._task: asyncio.Task | None = None
        self._text = ""
        self.state = "starting"
        self.fault = ""

    @property
    def running(self) -> bool:
        return self._task is not None and not self._task.done()

    @property
    def address(self) -> str:
        """The page to sign in on, or empty."""
        # A line that is not complete may hold half an address.
        found = _ADDRESS.search(self._text.rpartition("\n")[0])
        return found[0] if found else ""

    def view(self) -> dict[str, Any]:
        return {"state": self.state, "url": self.address, "fault": self.fault}

    def begin(self) -> None:
        self._task = asyncio.create_task(self._run())

    async def send(self, code: str) -> None:
        """Type ``code`` for the program."""
        stdin = self._process.stdin if self._process else None
        if stdin is None or self.state != "waiting":
            return
        self.state = "checking"
        try:
            stdin.write(code.strip().encode() + b"\n")
            await stdin.drain()
        except OSError:
            logger.debug("the sign-in had ended before the code came")

    async def stop(self) -> None:
        """End the program that waits."""
        if self.running:
            self._task.cancel()
            await asyncio.gather(self._task, return_exceptions=True)

    async def _run(self) -> None:
        try:
            await asyncio.wait_for(self._follow(), MINUTES * 60)
        except asyncio.TimeoutError:
            self._failed("nobody signed in")
        except OSError as error:
            self._failed(str(error))
        finally:
            if self._process and self._process.returncode is None:
                self._process.kill()
                await self._process.wait()

    async def _follow(self) -> None:
        program = shutil.which(self._line[0])
        if program is None:
            return self._failed(f"{self._line[0]} is not installed")
        self._process = process = await asyncio.create_subprocess_exec(
            program, *self._line[1:], stdin=PIPE, stdout=PIPE, stderr=STDOUT
        )
        while piece := await process.stdout.read(4096):
            self._text += piece.decode("utf-8", "replace")
            if self.state == "starting" and self.address:
                self.state = "waiting"
        if await process.wait() == 0:
            self.state = "done"
            self._done()
        else:
            lines = [one for one in self._text.splitlines() if one.strip()]
            self._failed(_ASKED.sub("", lines[-1]) if lines else "")

    def _failed(self, why: str) -> None:
        self.state, self.fault = "failed", why


__all__ = ["SignIn"]
