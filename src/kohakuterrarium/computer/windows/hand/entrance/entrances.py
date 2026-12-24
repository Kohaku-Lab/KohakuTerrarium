"""The programs of a desk that take orders through their entrance."""

import asyncio
import time
from pathlib import Path
from typing import Any

from kohakuterrarium.computer.windows.hand.entrance.page import Page
from kohakuterrarium.computer.windows.hand.entrance.pipe import (
    Entrance,
    EntranceError,
)

# A program that already runs is told what to open, and the new one ends soon.
HANDS_OVER_S, ASK_EVERY_S = 3.0, 0.1


class Entrances:
    """Started programs by their process, and the page behind each of their windows."""

    def __init__(self, api) -> None:
        self._api = api
        self._open: dict[int, Entrance] = {}
        self._pages: dict[str, Page] = {}
        # the page each window was seen to show
        self._shows: dict[int, str] = {}
        self._programs: dict[int, Path] = {}

    async def start(self, program: Path, arguments: str, folder: Path) -> bool:
        """Start it with its entrance; ``False`` when one that ran took over."""
        entrance = Entrance.start(program, arguments, folder)
        until = time.monotonic() + HANDS_OVER_S
        while time.monotonic() < until:
            if not entrance.open or entrance.process.poll() is not None:
                return False
            await asyncio.sleep(ASK_EVERY_S)
        process = entrance.process.pid
        self._open[process], self._programs[process] = entrance, program
        return True

    def runs(self, program: Path) -> bool:
        """Whether such a program was started here and still takes orders."""
        return any(
            entrance.open and self._programs[process] == program
            for process, entrance in self._open.items()
        )

    async def page_at(
        self, window: int, process: int, title: str
    ) -> tuple[Page, tuple[int, int, int, int]] | None:
        """The page a window shows, and where that lies in it; ``None`` for a dialog of
        Windows, or a program without an entrance."""
        entrance = self._open.get(process)
        if entrance is None or not entrance.open:
            return None
        box = self._api.page_box(window)
        if box is None:
            return None
        try:
            said = await entrance.ask("Target.getTargets")
            target = self._target(window, title, said["targetInfos"])
            if target is None:
                return None
            self._shows[window] = target
            if target not in self._pages:
                self._pages[target] = await Page.of(entrance, target)
        except EntranceError:
            return None
        return self._pages[target], box

    def _target(
        self, window: int, title: str, targets: list[dict[str, Any]]
    ) -> str | None:
        pages = [
            one
            for one in targets
            if one["type"] == "page" and not one["url"].startswith("devtools:")
        ]
        if self._shows.get(window) in {one["targetId"] for one in pages}:
            return self._shows[window]
        others = {page for other, page in self._shows.items() if other != window}
        return _of_title([one for one in pages if one["targetId"] not in others], title)


def _of_title(pages: list[dict[str, Any]], title: str) -> str | None:
    fitting = [one for one in pages if one["title"] and one["title"] == title]
    # some windows add the name of the program to the title of their page
    fitting = fitting or [
        one for one in pages if one["title"] and one["title"] in title
    ]
    if not fitting and len(pages) == 1:
        fitting = pages
    return fitting[0]["targetId"] if len(fitting) == 1 else None
