"""The step ``open``: start a program the way that lets the most of it be used."""

import asyncio
import os
import threading
import time
from pathlib import Path
from typing import Any

from kohakuterrarium.computer.windows.hand.api import SHOW_NOT_ACTIVE
from kohakuterrarium.computer.windows.hand.arrivals import Arrivals
from kohakuterrarium.computer.windows.hand.desk import WindowsDesk
from kohakuterrarium.computer.windows.hand.entrance.entrances import Entrances
from kohakuterrarium.computer.windows.hand.entrance.pipe import EntranceError
from kohakuterrarium.computer.windows.hand.opening.find import (
    APPS,
    BROWSERS,
    Found,
    find,
    has_entrance,
)

WINDOW_S = 20.0
# What a running program takes over may show no window of its own.
TAKEN_OVER_S = 5.0
# A program of the Store that loses the front while it starts at times never shows up;
# started again, it does.
AGAIN_S = 6.0
ASK_EVERY_S = 0.1
NOT_FOUND = (
    "there is no program, file or address {text!r} here; give the whole path, or look "
    "with a `run` step for what is installed"
)
_LIMITED = "clicks arrive, but typing, shortcuts and often the wheel do not"
RAN_ALREADY = (
    "{name} was already running, so that one opened it. In it "
    + _LIMITED
    + "; ask the user to close {name} and open it again with this step, or change its "
    "files with a script. computer_look with `window` shows its window"
)
OPENED_AGAIN = "{name} was open here already and took it over"
BROWSER = "{name}: " + _LIMITED + "; for work on websites use browser tools"
NO_WINDOW = (
    "no new window came within {seconds:g} s; it may be a program without one, slow, "
    "or in a window the user has open"
)


class OpenError(Exception):
    """Nothing was opened; the text says why."""


class Opener:
    """Opens what a step names, and waits for its window."""

    def __init__(
        self,
        desk: WindowsDesk,
        arrivals: Arrivals,
        entrances: Entrances,
        stop: threading.Event,
    ) -> None:
        self._desk = desk
        self._arrivals = arrivals
        self._entrances = entrances
        self._stop = stop

    async def open(self, step: dict[str, Any], folder: Path) -> str:
        """Open it, and return what the creature should know about it."""
        text, arguments = step["text"], step.get("arguments", "")
        found = await asyncio.to_thread(find, text, arguments, folder)
        if found is None:
            raise OpenError(NOT_FOUND.format(text=text))
        known = {window.id for window in self._desk.windows()}
        came = self._arrivals.begin(f"{text} {arguments} {found.program or ''}")
        try:
            note, seconds = await self._start(found, folder)
            seconds = step.get("timeout", seconds)
            if found.thing.startswith(APPS) and seconds > AGAIN_S:
                if not await self._window_came(known, AGAIN_S):
                    await self._start(found, folder)
            if not await self._window_came(known, seconds):
                note = note or NO_WINDOW.format(seconds=seconds)
        except (OSError, EntranceError) as exc:
            raise OpenError(f"{text!r} did not open: {exc}") from None
        finally:
            self._arrivals.end(came)
        return note or f"{found.name} is open"

    async def _start(self, found: Found, folder: Path) -> tuple[str, float]:
        """Start it; a note on what does not work in it, and how long to wait."""
        program = found.program
        if program and has_entrance(program):
            if await self._entrances.start(program, found.arguments, folder):
                return "", WINDOW_S
            if self._entrances.runs(program):
                return OPENED_AGAIN.format(name=found.name), TAKEN_OVER_S
            return RAN_ALREADY.format(name=found.name), TAKEN_OVER_S
        await asyncio.to_thread(
            os.startfile,
            str(program or found.thing),
            "open",
            found.arguments,
            str(folder),
            SHOW_NOT_ACTIVE,
        )
        if program and program.name.lower() in BROWSERS:
            return BROWSER.format(name=found.name), WINDOW_S
        return "", WINDOW_S

    async def _window_came(self, known: set[int], seconds: float) -> bool:
        until = time.monotonic() + seconds
        while time.monotonic() < until and not self._stop.is_set():
            if any(w.title and w.id not in known for w in self._desk.windows()):
                return True
            await asyncio.sleep(ASK_EVERY_S)
        return False
