"""Work beside the user: wait while they are busy in the window a step is for."""

import asyncio
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from kohakuterrarium.computer.errors import UserWorksHereError
from kohakuterrarium.computer.places.protocol import AtWork, Screen, SharedScreen
from kohakuterrarium.utils.timing.work_clock import waiting_for_person

ASK_EVERY_S = 0.3


@dataclass(frozen=True)
class Tell:
    """Who hears what a call does while it runs.

    ``waits`` gets what the call waits for, with the title of the window when the user
    works in one, and an empty text when it goes on.
    ``works_in`` gets the window it works in, each time that is another one.
    """

    waits: Callable[[str, str], None] = lambda about, window: None
    works_in: Callable[[AtWork], None] = lambda window: None


NOBODY = Tell()


class Doer:
    """Does steps on a screen, also on one that is on the user's own desktop."""

    def __init__(self, screen: Screen, tell: Tell, gate: Callable[[], None]) -> None:
        self._screen = screen
        self._shared = screen if isinstance(screen, SharedScreen) else None
        self._tell = tell
        self._gate = gate
        self._told: AtWork | None = None
        # what was waited for, to be told with the result
        self.waited: dict[str, float] = {}

    async def perform(self, step: dict[str, Any]) -> dict[str, Any] | None:
        if self._shared is None:
            return await self._screen.perform(step)
        try:
            result = await self._shared.perform(step)
        except UserWorksHereError as exc:
            result = await self._after_the_user(step, exc.title)
        if self._shared.at_work not in (None, self._told):
            self._told = self._shared.at_work
            self._tell.works_in(self._told)
        return result

    async def _after_the_user(
        self, step: dict[str, Any], title: str
    ) -> dict[str, Any] | None:
        """Do ``step`` once the user has stopped; the turn's clock stands still."""
        started = time.monotonic()
        self._tell.waits(f"you are working in {title}", title)
        try:
            while True:
                with waiting_for_person():
                    await asyncio.sleep(ASK_EVERY_S)
                self._gate()
                try:
                    return await self._shared.perform(step)
                except UserWorksHereError:
                    continue
        finally:
            passed = time.monotonic() - started
            self.waited[title] = self.waited.get(title, 0.0) + passed
            self._tell.waits("", "")
