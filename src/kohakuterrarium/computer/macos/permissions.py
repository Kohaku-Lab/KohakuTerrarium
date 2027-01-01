"""The two switches of macOS that a creature's work in the programs of a Mac needs."""

import asyncio
import json
import subprocess
import sys
import time
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass

from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.process.interpreter import own_module

logger = get_logger(__name__)

ACCESSIBILITY, SCREEN = "accessibility", "screen"
_PANE = "x-apple.systempreferences:com.apple.preference.security?Privacy_"
PANES = {ACCESSIBILITY: f"{_PANE}Accessibility", SCREEN: f"{_PANE}ScreenCapture"}
# As System Settings has them in English.
TITLES = {
    ACCESSIBILITY: "Accessibility",
    SCREEN: "Screen & System Audio Recording",
}
KNOWN_FOR_S, ANSWER_S = 1.5, 15.0


@dataclass(frozen=True)
class Rights:
    """What is switched on, and the ``app`` whose name stands beside the switches."""

    app: str = ""
    accessibility: bool = False
    screen: bool = False
    # false where nobody is signed in at the screen, as over SSH
    desktop: bool = True

    @property
    def missing(self) -> list[str]:
        there = {ACCESSIBILITY: self.accessibility, SCREEN: self.screen}
        return [name for name, on in there.items() if not on]


Run = Callable[[list[str], Mapping[str, str]], Awaitable[bytes]]


async def _run(command: list[str], environment: Mapping[str, str]) -> bytes:
    process = await asyncio.create_subprocess_exec(
        *command,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        env=environment,
    )
    try:
        said, _ = await asyncio.wait_for(process.communicate(), ANSWER_S)
    except asyncio.TimeoutError:
        process.kill()
        await process.wait()
        return b""
    return said


class Permissions:
    """Asks in a process of its own each time, as macOS tells a running one nothing."""

    def __init__(
        self, environment: Callable[[], Mapping[str, str]], run: Run = _run
    ) -> None:
        self._environment = environment
        self._run = run
        self._known = Rights()
        self._asked = float("-inf")
        self._asking = asyncio.Lock()

    async def now(self) -> Rights:
        async with self._asking:
            if time.monotonic() - self._asked >= KNOWN_FOR_S:
                await self._ask()
            return self._known

    async def ask_user(self, names: list[str]) -> None:
        """Have macOS ask for them, and open the page of System Settings for the first."""
        async with self._asking:
            await self._ask(*names)
        for name in self._known.missing:
            if name in names:
                await self._run(["/usr/bin/open", PANES[name]], self._environment())
                return

    async def _ask(self, *names: str) -> None:
        module = "kohakuterrarium.computer.macos.hand.asking"
        command = [sys.executable, *own_module(module, *names)]
        said = await self._run(command, self._environment())
        try:
            self._known = Rights(**json.loads(said))
        except ValueError:
            logger.warning("macOS did not say what is allowed")
            self._known = Rights()
        self._asked = time.monotonic()
