"""A ktui as its user has it: the keys go in, the screen is read."""

import asyncio
import re
from collections.abc import Callable

from kohakutui import App

from kohakuterrarium.terminal.ktui.asked import interactions
from tests.helpers.waiting import wait_until


class Terminal:
    """The screen and the keys of an ``App``."""

    def __init__(self, app: App) -> None:
        self._app = app

    @property
    def screen(self) -> str:
        return "\n".join(self._app.screen())

    def keys(self, *names: str) -> None:
        self._app.inject(*({"key": name} for name in names))

    def text(self, text: str) -> None:
        self._app.inject({"text": text})

    async def line(self, text: str) -> None:
        self.text(text)
        await asyncio.sleep(0.2)
        self.keys("enter")

    async def _once(self, seen: Callable[[], bool], what: str) -> None:
        try:
            await wait_until(seen, timeout=20, what=what)
        except AssertionError as late:
            raise AssertionError(f"{late}\n{self.screen}") from None

    async def shows(self, *texts: str) -> None:
        for text in texts:
            await self._once(lambda: text in self.screen, text)

    async def hides(self, text: str) -> None:
        await self._once(lambda: text not in self.screen, f"no {text}")

    async def answers(self, label: str) -> None:
        """Opens what waits and presses the number of ``label``."""
        await asyncio.sleep(interactions.SETTLE_SECONDS + 0.05)
        self.keys("f2")
        await self.presses(label)

    async def presses(self, label: str) -> None:
        offered = re.compile(rf"(\d) {re.escape(label)}")
        await self._once(lambda: bool(offered.search(self.screen)), label)
        self.text(offered.search(self.screen)[1])

    async def says(self, words: str) -> None:
        """Answers what waits, a question with nothing to choose, in words."""
        await asyncio.sleep(interactions.SETTLE_SECONDS + 0.05)
        self.keys("f2")
        await self.shows("answer below")
        if "In my own words" in self.screen:
            await self.presses("In my own words")
            await self.hides("In my own words")
        await self.line(words)
