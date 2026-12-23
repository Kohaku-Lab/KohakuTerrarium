"""A Windows made of plain values: monitors, windows, and a driver that acts on them."""

import asyncio
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from PIL import Image

from kohakuterrarium.computer.windows.hand.driver import Answer

USERS, OURS = 10, 77
LOST = Answer(False, text="UIA pixel click timeout")
REFUSED = Answer(False, refused=True, text="Background delivery is not available")


@dataclass
class FakeWindow:
    title: str
    box: tuple[int, int, int, int]
    process: int = OURS
    colour: str = "white"
    owner: int = 0
    enabled: bool = True
    minimised: bool = False


@dataclass
class FakeApi:
    """The front window comes first in ``order``."""

    area: tuple[int, int, int, int] = (100, 50, 1000, 700)
    there: dict[int, FakeWindow] = field(default_factory=dict)
    order: list[int] = field(default_factory=list)
    front_window: int = 0
    idle: int = 60_000

    def open(self, window: int, *args: Any, **values: Any) -> FakeWindow:
        self.there[window] = FakeWindow(*args, **values)
        self.order.insert(0, window)
        return self.there[window]

    def close(self, window: int) -> None:
        del self.there[window]
        self.order.remove(window)

    def children(self):
        return {OURS}

    def windows(self):
        return iter(list(self.order))

    def process_of(self, window):
        return self.there[window].process

    def title(self, window):
        return self.there[window].title

    def frame(self, window):
        return self.there[window].box

    def owner(self, window):
        return self.there[window].owner

    def is_enabled(self, window):
        return self.there[window].enabled

    def is_minimised(self, window):
        return self.there[window].minimised

    def show_behind(self, window):
        self.there[window].minimised = False
        self.order.remove(window)
        self.order.append(window)

    def put(self, window, box):
        self.there[window].box = box

    def work_area(self):
        return self.area

    def front(self):
        return self.front_window

    def bring_front(self, window):
        self.front_window = window
        return True

    def idle_ms(self):
        return self.idle


@dataclass
class FakeDriver:
    """Says ``says[tool]`` after ``on[tool]`` changed the windows."""

    api: FakeApi
    told: list[tuple[str, int, dict[str, Any]]] = field(default_factory=list)
    says: dict[str, Answer] = field(default_factory=dict)
    on: dict[str, Callable[[], None]] = field(default_factory=dict)
    # windows that give no picture now
    silent: set[int] = field(default_factory=set)

    async def act(self, tool, process, window, **values):
        assert self.api.process_of(window) == process == OURS
        self.told.append((tool, window, values))
        if tool in self.on:
            self.on[tool]()
        await asyncio.sleep(0)
        return self.says.get(tool, Answer(True))

    async def picture(self, process, window):
        assert process == OURS
        if window in self.silent:
            return None
        there = self.api.there[window]
        return Image.new("RGB", there.box[2:], there.colour)
