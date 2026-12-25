"""A Windows made of plain values: monitors, windows, and a driver that acts on them."""

import asyncio
from collections.abc import Callable
from dataclasses import dataclass, field
from functools import partial
from itertools import count
from typing import Any

from PIL import Image

from kohakuterrarium.computer.sound.takes import Takes
from kohakuterrarium.computer.windows.hand.menus import Entry
from kohakuterrarium.computer.windows.hand.desk.arrivals import Arrivals
from kohakuterrarium.computer.windows.hand.desk.desk import WindowsDesk
from kohakuterrarium.computer.windows.hand.desk.documents import Document, Documents
from kohakuterrarium.computer.behind.hand.driver import Answer
from kohakuterrarium.computer.windows.hand.own.pointer import BorrowedPointer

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
    # the name of its class; what lies above ``client`` is the bar with its title
    kind: str = ""
    # the window it is a part of
    part_of: int = 0
    client: int = 0
    minimised: bool = False
    # asks about unsaved work instead of closing
    unsaved: bool = False
    furniture: bool = False
    # the frame of a packaged program, before the program is in it
    empty: bool = False
    # a push button of a dialog of Windows, on the monitor; pressing it closes the dialog
    button: tuple[int, int, int, int] | None = None


@dataclass
class FakeApi:
    """The front window comes first in ``order``."""

    area: tuple[int, int, int, int] = (100, 50, 1000, 700)
    there: dict[int, FakeWindow] = field(default_factory=dict)
    order: list[int] = field(default_factory=list)
    front_window: int = 0
    # Windows lets a process that is not in front set the front once
    may_set_front: int = 1
    idle: int = 60_000
    # the clock, in seconds
    now: float = 0.0
    pointer_at: tuple[int, int] = (0, 0)
    button: bool = False
    running: dict[int, int] = field(default_factory=lambda: {OURS: 1})
    bound: bool = True
    flashed: list[int] = field(default_factory=list)
    # the file of a program and when it began, in seconds since 1970
    files: dict[int, str] = field(default_factory=dict)
    # the part of a window that gets the keys, and the parts that are gone
    parts: dict[int, int] = field(default_factory=dict)
    # where the page of a program that is a browser underneath lies in its window
    pages: dict[int, tuple[int, int, int, int]] = field(default_factory=dict)
    gone_parts: set[int] = field(default_factory=set)
    began: dict[int, float] = field(default_factory=dict)

    def open(self, window: int, *args: Any, **values: Any) -> FakeWindow:
        self.there[window] = FakeWindow(*args, **values)
        self.order.insert(0, window)
        return self.there[window]

    def close(self, window: int) -> None:
        del self.there[window]
        self.order.remove(window)

    def children(self):
        return set(self.running)

    def unbind_children(self):
        self.bound = False

    def rebind_children(self):
        self.bound = True

    def all_windows(self):
        return list(self.there)

    def program_of(self, window):
        return 0 if self.there[window].empty else self.there[window].process

    def path(self, process):
        return self.files.get(process, "")

    def started(self, process):
        return self.began.get(process, 0.0)

    def parents(self):
        return {**self.running, USERS: 1}

    def end(self, process):
        del self.running[process]

    def main_of(self, window):
        while window in self.there and (owner := self.there[window].owner):
            window = owner
        return window

    def is_furniture(self, window):
        return self.there[window].furniture

    def ask_to_close(self, window):
        if self.there[window].unsaved:
            self.open(window + 900, "Save changes?", (0, 0, 9, 9), owner=window)
        else:
            self.close(window)

    def button_at(self, window, x, y):
        left, top, width, height = self.there[window].button or (0, 0, 0, 0)
        return window if left <= x < left + width and top <= y < top + height else 0

    def press(self, button):
        self.close(button)
        return True

    def flash(self, window):
        self.flashed.append(window)

    def pointer(self):
        return self.pointer_at

    def put_pointer(self, at):
        self.pointer_at = at

    def button_is_down(self):
        return self.button

    def last_input(self):
        return -self.idle

    def windows(self):
        return iter(list(self.order))

    def process_of(self, window):
        return self.there[window].process

    def title(self, window):
        return self.there[window].title

    def frame(self, window):
        return self.there[window].box

    def class_of(self, window):
        return self.there[window].kind

    def parts_at(self, window, x, y):
        parts = [part for part, about in self.there.items() if about.part_of == window]
        return [part for part in parts if self.is_inside(part, x, y)]

    def is_inside(self, window, x, y):
        left, top, width, height = self.there[window].box
        below = top + self.there[window].client <= y < top + height
        return left <= x < left + width and below

    def works_in(self, window):
        return next(iter(self.parts), 0)

    def owner(self, window):
        return self.there[window].owner

    def page_box(self, window):
        return self.pages.get(window)

    def is_enabled(self, window):
        return self.there[window].enabled

    def is_minimised(self, window):
        return self.there[window].minimised

    def is_shown(self, window):
        return window in self.order

    def show_behind(self, window, above=0):
        self.there[window].minimised = False
        self.order.remove(window)
        place = self.order.index(above) + 1 if above else len(self.order)
        self.order.insert(place, window)

    def raise_front(self, window):
        """A program brings its window to the front by itself."""
        self.there[window].minimised = False
        self.order.remove(window)
        self.order.insert(0, window)
        self.front_window = window

    def put(self, window, box):
        self.there[window].box = box

    def work_area(self):
        return self.area

    def front(self):
        return self.front_window

    def bring_front(self, window):
        if not self.may_set_front:
            return False
        self.may_set_front -= 1
        self.front_window = window
        return True

    def listens(self, window):
        return self.parts.get(window, 0)

    def let_listen(self, window, part):
        if part in self.gone_parts:
            return False
        self.parts[window] = part
        return True

    def minimise(self, window):
        self.parts.pop(window, None)
        self.there[window].minimised = True
        if window in (self.front_window, self.main_of(self.front_window)):
            left = [w for w in self.order if not self._is_away(w)]
            self.front_window = left[0] if left else 0

    def _is_away(self, window):
        main = self.main_of(window)
        return self.there[window].minimised or self.there[main].minimised

    def idle_ms(self):
        return self.idle


@dataclass
class FakeTabs:
    """The tabs of windows; closing one that is ``unsaved`` leaves it there."""

    there: dict[int, list[Document]] = field(default_factory=dict)
    unsaved: set[str] = field(default_factory=set)
    # windows of programs that do not answer
    silent: set[int] = field(default_factory=set)
    # what a program does when one of its tabs closes
    on_close: Callable[[int], None] = lambda window: None

    def read(self, window):
        if window in self.silent:
            return None
        return list(self.there.get(window, []))

    def close(self, window, document):
        if document.name not in self.unsaved:
            self.there[window].remove(document)
        self.on_close(window)
        return True


def desk_of(api: FakeApi, arrivals: Arrivals | None = None, tabs=None) -> WindowsDesk:
    # each question comes a second after the one before
    documents = Documents(tabs or FakeTabs(), count(step=1.0).__next__)
    return WindowsDesk(api, arrivals or Arrivals(api), documents)


@dataclass
class FakeDriver:
    """Says ``says[tool]`` after ``on[tool]`` changed the windows."""

    api: FakeApi
    told: list[tuple[str, int, dict[str, Any]]] = field(default_factory=list)
    says: dict[str, Answer] = field(default_factory=dict)
    on: dict[str, Callable[[], None]] = field(default_factory=dict)
    # windows that give no picture now
    silent: set[int] = field(default_factory=set)
    pictures: int = 0

    async def act(self, tool, process, window, **values):
        assert self.api.process_of(window) == process
        self.told.append((tool, window, values))
        if tool in self.on:
            self.on[tool]()
        await asyncio.sleep(0)
        return self.says.get(tool, Answer(True))

    async def picture(self, process, window):
        assert self.api.process_of(window) == process
        self.pictures += 1
        if window in self.silent:
            return None
        there = self.api.there[window]
        return Image.new("RGB", there.box[2:], there.colour)


@dataclass
class FakePage:
    """Notes what it is told; ``fault`` is raised instead."""

    told: list[tuple[Any, ...]] = field(default_factory=list)
    words: list[tuple[str, float, float, float, float]] = field(default_factory=list)
    fault: Exception | None = None

    def __getattr__(self, name):
        async def tell(*values):
            if self.fault:
                raise self.fault
            self.told.append((name, *values))

        return tell

    async def pieces(self):
        return self.words


@dataclass
class FakeEntrances:
    """Windows with a page that takes orders."""

    api: FakeApi
    pages: dict[int, FakePage] = field(default_factory=dict)

    async def page_at(self, window, process, title):
        box = self.api.page_box(window)
        return (self.pages[window], box) if window in self.pages and box else None


@dataclass
class FakeMenuCalls:
    """Menu bars by window, and the commands that were sent."""

    bars: dict[int, tuple[Entry, ...]] = field(default_factory=dict)
    sent: list[tuple[int, int]] = field(default_factory=list)

    def entries(self, window):
        return self.bars.get(window, ())

    def send(self, window, command):
        self.sent.append((window, command))


@dataclass
class FakeScrolling:
    """Windows that look new when told in one of three ways, of which they know one."""

    api: FakeApi
    known: dict[int, int] = field(default_factory=dict)
    at: list[tuple[int, ...]] = field(default_factory=list)

    def ways(self, window, *where):
        def told(way, *notches):
            if self.known.get(window) == way:
                self.at.append((*where, *notches))
                self.api.there[window].colour = "green"

        return [partial(told, way) for way in range(3)]


@dataclass
class FakeKeyboard:
    """Windows that get keys; text turns them green, except in those that lose it."""

    api: FakeApi
    told: list[tuple[Any, ...]] = field(default_factory=list)
    deaf: set[int] = field(default_factory=set)
    losing: set[int] = field(default_factory=set)
    # whether all windows are of one program, with one state of the keys
    one_program: bool = False

    def shared_with(self, window):
        return self.api.front() if self.one_program else 0

    def press(self, window, held, key):
        if window not in self.deaf:
            self.told.append((window, held, key))
        return window not in self.deaf

    def turn_to(self, window):
        self.told.append((window, "turned to"))
        return True

    def type(self, window, text, ms=0):
        if window not in self.deaf:
            self.told.append((window, text))
        if window not in self.deaf | self.losing:
            self.api.there[window].colour = "green"
        return window not in self.deaf


@dataclass
class FakeMouse:
    told: list[tuple[Any, ...]] = field(default_factory=list)

    def __getattr__(self, name):
        def tell(*values):
            self.told.append((name, *values))
            return True

        return tell


@dataclass
class FakePopups:
    """Draws menus that the driver leaves out."""

    api: FakeApi

    def picture(self, window):
        there = self.api.there[window]
        return None if there.title else Image.new("RGB", there.box[2:], there.colour)


@dataclass
class FakePages:
    """Windows with a page that moves when it is told."""

    moved: dict[int, list[tuple[int, ...]]] = field(default_factory=dict)

    def scroll(self, window, *values):
        if window in self.moved:
            self.moved[window].append(values)
        return window in self.moved


class Silence:
    """The sound of a desk where nothing plays."""

    def read(self) -> bytes:
        return bytes(4800)

    def close(self) -> None:
        pass


def own_ways(api: FakeApi) -> dict[str, Any]:
    """What KT does by itself beside the driver, for a hand."""
    ways = {"keyboard": FakeKeyboard(api), "mouse": FakeMouse()}
    ways |= {"popups": FakePopups(api), "pages": FakePages()}
    return {**ways, "takes": Takes(Silence), "pointer": BorrowedPointer(api)}


@dataclass
class FakePrint:
    """How a window looks, drawn by Windows: those in ``black`` are black inside, and
    those in ``frozen`` stay as they were, until the driver looks where it is ``woken``.
    """

    api: FakeApi
    window: int
    black: set[int]
    frozen: set[int]
    asked: list[int]
    freed: list[int]
    woken: set[int] = field(default_factory=set)
    last: tuple[Any, ...] | None = None

    def take(self, frame):
        self.asked.append(self.window)
        there = self.api.there[self.window]
        now = there.colour, frame[2:]
        old = self.window in self.frozen - self.woken
        if now == self.last or (self.last and old):
            return False, None
        self.woken.discard(self.window)
        self.last = now
        image = Image.new("RGB", frame[2:], there.colour)
        if self.window in self.black:
            image.paste("black", (0, 40, *frame[2:]))
        return True, image

    def free(self):
        self.freed.append(self.window)
        self.last = None
