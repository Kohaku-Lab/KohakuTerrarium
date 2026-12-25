"""Put text into the field a program has in use, also while an input method is on."""

import asyncio
import threading
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Protocol

from kohakuterrarium.computer.behind.hand.driver import Answer, Driver
from kohakuterrarium.computer.behind.hand.serving import UserWorksError
from kohakuterrarium.computer.macos.hand.sight import DeskWindow

# The keyboard is not switched so long after the user typed or clicked anywhere.
QUIET_S = 1.0
# A program hears of another layout, and of its keys, later than they are sent.
TAKEN_S = 0.15
LONGEST_PAUSE_MS = 200
# Their field says that it takes text, and only hears keys.
TERMINALS = frozenset(
    {"terminal", "iterm", "iterm2", "ghostty", "wezterm", "warp", "hyper"}
    | {"alacritty", "kitty"}
)
INCOMPLETE = "type_text_incomplete"
TOO_MUCH = "type_text_synthesis_budget_exceeded"


class Letters(Protocol):
    """The input method of the user."""

    def composes(self) -> bool: ...

    def use_plain(self) -> str: ...

    def use(self, name: str) -> bool: ...

    def keys_of(self, sign: str) -> tuple[list[str], str] | None: ...


class Writer:
    """Text goes into a field as a whole where the program allows it, else as keys.

    An input method takes such keys and makes other words of them, so a plain layout is
    on for that moment, but never while the user is at the keyboard.
    """

    def __init__(
        self, api, user, driver: Driver, letters: Letters, stop: threading.Event
    ) -> None:
        self._api, self._user, self._driver = api, user, driver
        self._letters = letters
        self._stop = stop

    async def type(self, window: DeskWindow, text: str, pause_ms: float) -> Answer:
        async with self.plain_letters(window.process, field=True):
            values = {
                "literal": True,
                "delay_ms": min(LONGEST_PAUSE_MS, round(pause_ms)),
            }
            said, longest = Answer(True), len(text)
            while text and not self._stop.is_set():
                part = text[:longest]
                said = await self._driver.act(
                    "type_text", window.process, window.id, text=part, **values
                )
                done, longest = _went(said, part, longest)
                if not done:
                    if said.about.get("code") == TOO_MUCH and longest < len(part):
                        continue
                    break
                text = text[done:]
            return said

    @asynccontextmanager
    async def plain_letters(
        self, process: int, *, field: bool = False
    ) -> AsyncIterator[None]:
        """While keys go to a program; ``field`` when text may go there without any."""
        if field and self._takes_text(process) or not self._letters.composes():
            yield
            return
        if self._user.works(QUIET_S):
            raise UserWorksError(self._users_program())
        before = self._letters.use_plain()
        try:
            await asyncio.sleep(TAKEN_S)
            yield
        finally:
            await asyncio.sleep(TAKEN_S)
            if before:
                self._letters.use(before)

    def keys_for(self, held: list[str], key: str) -> tuple[list[str], str] | None:
        """The keys that write ``key`` with the layout in use, as signs lie elsewhere on
        each; ``None`` where no key writes it."""
        if (
            len(key) != 1
            or (key.isascii() and key.isalpha())
            or (key.isdigit() and held)
        ):
            return held, key
        found = self._letters.keys_of(key)
        if found is None:
            return None
        more, name = found
        return [*held, *(one for one in more if one not in held)], name

    def _takes_text(self, process: int) -> bool:
        app = Path(self._api.app_of(self._api.path(process))).stem.lower()
        return app not in TERMINALS and self._api.takes_text(process)

    def _users_program(self) -> str:
        path = self._api.path(self._api.front())
        return Path(self._api.app_of(path) or path).stem


def _went(said: Answer, part: str, longest: int) -> tuple[int, int]:
    """How many characters arrived, and how many may go at once from now on."""
    about: dict[str, Any] = said.about
    if said.ok:
        return len(part), longest
    if about.get("code") == INCOMPLETE:
        return int(about.get("retry_from_character") or 0), longest
    if about.get("code") == TOO_MUCH:
        return 0, max(1, min(longest, int(about.get("max_chunk_chars") or longest)))
    return 0, longest
