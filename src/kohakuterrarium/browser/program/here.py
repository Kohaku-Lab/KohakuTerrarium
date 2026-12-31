"""The browser of this computer: what there is, and how to get what is missing."""

import asyncio
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import TypeVar

from kohakuterrarium.browser.program.chromium import (
    SIZES,
    ChromiumFiles,
    playwrights_own,
)
from kohakuterrarium.browser.program.installed import CHANNELS, program_of
from kohakuterrarium.browser.program.playwright import PlaywrightFiles, wheels_here
from kohakuterrarium.utils.config_dir import config_path
from kohakuterrarium.utils.fetching.once import Report, SetUp
from kohakuterrarium.utils.fetching.wheels import system
from kohakuterrarium.utils.file.look import Kept, once

T = TypeVar("T")

READY, SETTING_UP = "ready", "setting_up"
CAN_SET_UP, NOT_HERE = "can_set_up", "not_here"
CHROMIUM = "chromium"
NAMES = {CHROMIUM: "Chromium", "chrome": "Google Chrome", "msedge": "Microsoft Edge"}
_MB = 1_000_000
# macOS opens no second Chrome or Edge while a hidden one runs, and gives it the links.
ONE_APP = sys.platform == "darwin"


@dataclass(frozen=True)
class ProgramState:
    """What a settings page shows of the browser of one computer.

    ``uses`` is the browser that is taken: ``chromium``, ``chrome``, ``msedge`` or
    empty; ``chromium`` whether one is there,
    ``fetched`` whether KohakuTerrarium brought it; ``small_mb`` what an installed browser still needs to be used and
    ``chromium_mb`` what Chromium takes with it; ``newer`` whether this
    KohakuTerrarium knows newer files; ``other_python`` whether what was fetched does
    not fit the Python it runs on now; ``lacks`` a command for the administrator.
    ``there`` are all browsers that could be taken; ``one_app`` whether the system takes
    an installed one for the same app as the user's own, which then does not open.
    """

    status: str
    uses: str = ""
    chromium: bool = False
    fetched: bool = False
    newer: bool = False
    other_python: bool = False
    there: tuple[str, ...] = ()
    small_mb: int = 0
    chromium_mb: int = 0
    stage: str = ""
    fault: str = ""
    lacks: str = ""
    one_app: bool = False


class BrowserProgram:
    """Finds and fetches the browser; one for the process."""

    def __init__(self) -> None:
        self._set_up = SetUp()
        # What Chromium lacks here, by the program that was tried.
        self._lacks: dict[Path, str] = {}
        self._kept = Kept()

    @property
    def folder(self) -> Path:
        return config_path() / "browser" / "program"

    @property
    def playwright(self) -> PlaywrightFiles:
        return PlaywrightFiles(self.folder)

    @property
    def chromium(self) -> ChromiumFiles:
        return ChromiumFiles(self.folder, self.playwright)

    def uses(self) -> str:
        """The browser that would be started now, empty without one."""
        return self._answer("browser", self._uses)

    def _answer(self, question: str, find: Callable[[], T]) -> T:
        key = question, id(self), str(self.folder)
        return once(key, lambda: self._kept.get(key, find))

    def _uses(self) -> str:
        return next(iter(self.usable()), "") if self.playwright.usable() else ""

    def can_be_here(self) -> bool:
        """Whether this kind of computer can have a browser; a phone has none."""
        return self._answer("browser-fits", self._can_be_here)

    def _can_be_here(self) -> bool:
        return wheels_here() is not None or self.playwright.usable()

    def usable(self) -> list[str]:
        """The browsers that are there, the one to take first in front."""
        return [name for name in (CHROMIUM, *CHANNELS) if self.path_of(name)]

    def path_of(self, name: str) -> Path | None:
        """The program of ``chromium``, ``chrome`` or ``msedge``."""
        if name != CHROMIUM:
            return program_of(name)
        return self.chromium.program() or playwrights_own(self.playwright)

    def state(self) -> ProgramState:
        """What there is now; blocks."""
        playwright, program = self.playwright, self.chromium.program()
        wheels, uses = wheels_here(), self.uses()
        small = 0 if playwright.usable() else sum(w.size for w in wheels or ()) // _MB
        there = self.usable()
        chromium = CHROMIUM in there
        if self._set_up.running:
            status = SETTING_UP
        elif uses:
            status = READY
        elif wheels or playwright.usable():
            status = CAN_SET_UP
        else:
            status = NOT_HERE
        return ProgramState(
            status,
            uses=next(iter(there), ""),
            chromium=chromium,
            fetched=program is not None,
            newer=playwright.newer,
            other_python=playwright.of_other_python,
            there=tuple(there),
            small_mb=small,
            chromium_mb=0 if chromium else small + SIZES.get(system()[:-6], 0),
            stage=self._set_up.stage,
            fault=self._set_up.fault,
            lacks=self._what_lacks(program),
            one_app=ONE_APP,
        )

    def _what_lacks(self, program: Path | None) -> str:
        if program is None or self._set_up.running:
            return ""
        # what lacked may have been brought since, so only a good answer is kept
        if program not in self._lacks:
            said = self.chromium.lacks()
            if said:
                return said
            self._lacks[program] = said
        return self._lacks[program]

    async def set_up(self, chromium: bool, report: Report = lambda stage: None) -> None:
        """Fetch what is missing: what drives a browser, and Chromium if it is wanted."""

        async def work(note: Report) -> None:
            self.folder.mkdir(parents=True, exist_ok=True)
            newer = self.playwright.newer
            await self.playwright.get(note)
            if chromium or (newer and self.chromium.program() is not None):
                await self.chromium.get(note)

        try:
            await self._set_up.run(work, report)
        finally:
            self._kept.forget()

    async def remove(self) -> None:
        """Delete the fetched Chromium; an installed browser stays."""
        self._set_up.forget()
        self._lacks.clear()
        await asyncio.to_thread(self.chromium.delete)
        self._kept.forget()


PROGRAM = BrowserProgram()
