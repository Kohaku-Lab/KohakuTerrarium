"""A Mac made of plain values: windows, programs, a keyboard, and a driver for them."""

from dataclasses import dataclass, field, replace
from itertools import count
from pathlib import Path
from typing import Any

from PIL import Image

from kohakuterrarium.computer.behind.hand.driver import Answer
from kohakuterrarium.computer.macos.hand import keys
from kohakuterrarium.computer.macos.hand.desk import MacDesk
from kohakuterrarium.computer.macos.hand.owners import Owners
from kohakuterrarium.computer.macos.hand.sight import WINDOW
from kohakuterrarium.computer.macos.hand.user import UserWatch

USERS, OURS, SHELL = 10, 77, 90
EDITOR = "/System/Applications/TextEdit.app"
PAINT = "/Applications/Paint.app"
# A pixel of the screen is half a point wide.
DENSITY = 2
REFUSED = Answer(False, True, "Background input refused", {"effect": "refused"})
LOST = Answer(False, text="no answer")
# The keys of a US keyboard that write signs and digits, by their number.
US = {
    (): {28: "8", 24: "=", 44: "/"},
    ("shift",): {28: "*", 24: "+", 44: "?"},
}


@dataclass(frozen=True)
class FakeWindow:
    id: int
    process: int
    title: str
    box: tuple[int, int, int, int]
    layer: int = 0
    owner: str = ""
    seen: bool = True
    # what the program says it is, its colour, and whether it asks before it closes
    kind: str = WINDOW
    colour: str = "white"
    unsaved: bool = False
    put_away: bool = False
    # an Open or Save panel, which another program draws
    panel: bool = False


@dataclass
class FakeField:
    """The name in a panel, all of it marked; ``takes`` are the ways that reach it."""

    text: str = "Untitled"
    takes: frozenset[str] = frozenset({"insert", "set"})

    def with_text(self, text):
        return text

    def insert(self, text):
        self.text = text if "insert" in self.takes else self.text
        return True

    def set(self, text):
        self.text = text if "set" in self.takes else self.text
        return True


@dataclass
class FakeMac:
    """The front window comes first in ``order``; ``programs`` are processes by path."""

    area: tuple[int, int, int, int] = (0, 25, 1200, 800)
    there: dict[int, FakeWindow] = field(default_factory=dict)
    order: list[int] = field(default_factory=list)
    programs: dict[int, str] = field(
        default_factory=lambda: {USERS: f"{EDITOR}/Contents/MacOS/TextEdit"}
    )
    parents: dict[int, int] = field(default_factory=dict)
    sessions: dict[int, int] = field(default_factory=dict)
    starts: dict[int, float] = field(default_factory=dict)
    in_front: int = USERS
    # the window in use of each program
    mains: dict[int, int] = field(default_factory=dict)
    now: float = 100.0
    keys: int = 0
    buttons: int = 0
    held: bool = False
    switching: bool = False
    # programs whose field takes text as a whole
    fields: set[int] = field(default_factory=lambda: {USERS, OURS})
    ended: list[int] = field(default_factory=list)
    # the process of each program that has to do with sound, by its number there
    sounds: dict[int, int] = field(default_factory=dict)
    # the program in whose name another works
    works_for: dict[int, int] = field(default_factory=dict)

    # the name in a Save panel, and the clicks in one
    name: "FakeField" = field(default_factory=lambda: FakeField())
    clicked: list[tuple[float, float, int]] = field(default_factory=list)

    def clock(self) -> float:
        return self.now

    def open(self, window: int, process: int, title: str, box, **more) -> FakeWindow:
        self.there[window] = FakeWindow(window, process, title, box, **more)
        self.order.insert(0, window)
        self.mains.setdefault(process, window)
        return self.there[window]

    def close(self, window: int) -> None:
        del self.there[window]
        self.order.remove(window)

    def change(self, window: int, **values) -> None:
        self.there[window] = replace(self.there[window], **values)

    def windows(self):
        return [self.there[w] for w in self.order if self.there[w].seen]

    def elsewhere(self):
        return [w for w in self.there.values() if not w.seen and w.title]

    def ids(self):
        return set(self.there)

    def lookup(self, ids):
        return [self.there[window] for window in ids if window in self.there]

    def work_area(self):
        return self.area

    def kind(self, window):
        return window.kind

    def front(self):
        return self.in_front

    def main_window(self, process):
        return self.mains.get(process, 0)

    def put(self, window, box):
        self.change(window.id, box=box)
        return True

    def is_put_away(self, window):
        return self.there[window.id].put_away

    def bring_back(self, window):
        self.change(window.id, put_away=False, seen=True)
        return True

    def ask_to_close(self, window):
        if not self.there[window.id].unsaved:
            self.close(window.id)
        return True

    def press_in_panel(self, window, key):
        if not self.there[window.id].panel:
            return None
        if key == "return" and not self.name.text:
            return False
        self.close(window.id)
        return True

    def click_in_panel(self, window, x, y, count):
        if self.there[window.id].panel:
            self.clicked.append((x, y, count))
        return self.there[window.id].panel

    def field_in_panel(self, window):
        return self.name if self.there[window.id].panel else None

    def picture(self, window):
        return None

    def ask_to_quit(self, process):
        self.ended.append(process)
        # as TextEdit does, also what was never saved, without a question
        for window in [w for w in self.there.values() if w.process == process]:
            self.close(window.id)
        return True

    def takes_text(self, process):
        return process in self.fields

    def path(self, process):
        return self.programs.get(process, "")

    def app_of(self, program):
        head, app, _ = program.partition(".app")
        return head + app if app else ""

    def running(self):
        return list(self.programs)

    def running_from(self, app):
        return {p for p, path in self.programs.items() if path.startswith(app)}

    def began(self, process):
        return self.starts.get(process, 0.0)

    def session(self, process):
        return self.sessions.get(process, 0)

    def lineage(self, process):
        found = []
        while process:
            found.append(process)
            process = self.parents.get(process, 0)
        return found

    def answers_for(self, process):
        return self.works_for.get(process, process)

    def sounding(self):
        return dict(self.sounds)

    def worked_s(self, process):
        return 0.0

    def end(self, process):
        self.ended.append(process)

    def default_app(self, thing):
        return EDITOR

    def keys_pressed(self):
        return self.keys

    def buttons_pressed(self):
        return self.buttons

    def is_held(self):
        return self.held

    def is_switching(self):
        return self.switching

    def user_types(self, process: int, window: int) -> None:
        """The user presses a key in this window of their own accord."""
        self.in_front, self.mains[process] = process, window
        self.keys += 1


class FakeDriver:
    """Reaches the windows of a :class:`FakeMac`; ``says`` holds other answers by tool."""

    def __init__(self, mac: FakeMac) -> None:
        self.mac = mac
        self.did: list[tuple[str, int, dict[str, Any]]] = []
        self.says: dict[str, list[Answer]] = {}
        # what a tool brings about besides, by its name
        self.effects: dict[str, Any] = {}
        # the text in each window
        self.texts: dict[int, str] = {}
        self._processes = count(500)

    async def act(self, tool, process, window, **values):
        self.did.append((tool, window, values))
        if self.says.get(tool):
            said = self.says[tool].pop(0)
            if tool == "type_text":
                went = said.about.get("retry_from_character", 0)
                self._write(window, values["text"][:went])
            return said
        if tool == "type_text":
            self._write(window, values["text"])
        if tool in self.effects:
            self.effects[tool](window)
        return Answer(True)

    def _write(self, window: int, text: str) -> None:
        self.texts[window] = self.texts.get(window, "") + text

    async def ask(self, tool, **values):
        self.did.append((tool, 0, values))
        if self.says.get(tool):
            return self.says[tool].pop(0)
        if tool == "launch_app":
            return self._launch(values)
        return Answer(True)

    def _launch(self, values):
        app, mac = values["name"], self.mac
        there = sorted(mac.running_from(app))
        if there and not values.get("creates_new_application_instance"):
            process = there[0]
        else:
            process = next(self._processes)
            mac.programs[process] = f"{app}/Contents/MacOS/{Path(app).stem}"
            mac.starts[process] = mac.now
        title = Path((values.get("urls") or ["Untitled"])[0]).name
        mac.open(process * 10, process, title, (300, 200, 600, 400), colour="blue")
        return Answer(True, about={"pid": process})

    async def picture(self, process, window, *, aside=False):
        there = self.mac.there.get(window)
        if there is None:
            return None
        width, height = there.box[2] * DENSITY, there.box[3] * DENSITY
        image = Image.new("RGB", (width, height), there.colour)
        # each letter is a stroke that a look can see
        for number in range(len(self.texts.get(window, ""))):
            at = 20 + 16 * number, 20
            image.paste("black", (*at, at[0] + 10, at[1] + 10))
        return image


class FakeLetters:
    """The input method of the user, and each change of it."""

    def __init__(self, name: str = "abc") -> None:
        self.name = name
        self.was: list[str] = []

    def composes(self):
        return self.name != "abc"

    def use_plain(self):
        before = self.name
        self.use("abc")
        return before

    def use(self, name):
        self.name = name
        self.was.append(name)
        return True

    def keys_of(self, sign):
        return keys.keys_of(sign, US)


def desk_on(mac: FakeMac) -> tuple[MacDesk, Owners, UserWatch]:
    user = UserWatch(mac, mac.clock)
    owners = Owners(mac, user, mac.clock, mac.clock)
    return MacDesk(mac, owners, mac.clock), owners, user
