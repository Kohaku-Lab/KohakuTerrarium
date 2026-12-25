"""The recordings of one list of steps, which go on while the other steps are done."""

import asyncio
from collections.abc import Callable
from contextlib import suppress

from kohakuterrarium.computer.errors import ScreenError
from kohakuterrarium.computer.places.protocol import Screen
from kohakuterrarium.computer.sound.recording import (
    HearingScreen,
    Heard,
    Recording,
)

# How soon a list that only waits for its recordings notices that it has to end.
LOOK_EVERY_S = 0.2
ASK_EVERY_S = 0.05


class Listening:
    """Begins recordings and collects them at the end of the list."""

    def __init__(self, screen: Screen) -> None:
        self._screen = screen
        self._running: list[tuple[str, float, Recording]] = []

    async def begin(self, where: str, seconds: float) -> None:
        if not isinstance(self._screen, HearingScreen):
            raise ScreenError("the sound of this computer cannot be recorded")
        recording = await self._screen.listen(seconds)
        self._running.append((where, seconds, recording))

    async def wait(self, gate: Callable[[], None]) -> None:
        """Until all are over; ``gate`` raises when the list has to end."""
        for _, _, recording in self._running:
            while left := await recording.left():
                now = asyncio.get_running_loop().time()
                until = now + max(left, ASK_EVERY_S)
                while (rest := until - asyncio.get_running_loop().time()) > 0:
                    gate()
                    await asyncio.sleep(min(rest, LOOK_EVERY_S))

    async def end(self) -> list[tuple[str, float, Heard]]:
        """Each with its step and the seconds asked for; those that run end now."""
        running, self._running = self._running, []
        return [
            (where, seconds, await recording.end())
            for where, seconds, recording in running
        ]

    async def drop(self) -> None:
        """End those that run; one whose screen is lost ends by itself."""
        running, self._running = self._running, []
        for _, _, recording in running:
            with suppress(ScreenError):
                await recording.drop()
