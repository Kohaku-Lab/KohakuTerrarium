"""A computer made of plain values, for tests without a real screen.

``FakePlace`` opens ``FakeScreen`` connections to one ``FakeDesktop`` per desk.
A desktop is an image, a list of windows, words and files. ``on[kind]`` is called
with the desktop and the step whenever a step of that kind is done; it may change
the desktop, answer a script, or raise.
"""

import asyncio
import io
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from PIL import Image, ImageDraw

from kohakuterrarium.computer.errors import (
    ScreenError,
    ScreenLostError,
    UserWorksHereError,
)
from kohakuterrarium.computer.linux.names import desk_name
from kohakuterrarium.computer.places.protocol import (
    CAN_SET_UP,
    READY,
    AtWork,
    Desk,
    DeskInfo,
    Features,
    PlaceState,
    Window,
    Words,
)
from kohakuterrarium.computer.shared.picture import for_a_person
from kohakuterrarium.computer.shared.quality import VIEW_QUALITY
from kohakuterrarium.computer.shared.watch import changed
from kohakuterrarium.computer.sound.recording import Heard, heard
from kohakuterrarium.computer.steps.kinds import KINDS

SIZE = (400, 300)


@dataclass
class FakeDesktop:
    image: Image.Image = field(default_factory=lambda: Image.new("RGB", SIZE, "white"))
    windows: list[Window] = field(default_factory=list)
    words: list[Words] = field(default_factory=list)
    # why no words can be read, if they cannot
    wordless: str = ""
    files: set[str] = field(default_factory=set)
    # what those hold that have something in them
    logs: dict[str, str] = field(default_factory=dict)
    steps: list[dict[str, Any]] = field(default_factory=list)
    on: dict[str, Callable[["FakeDesktop", dict], Any]] = field(default_factory=dict)
    let_go: int = 0
    lost: bool = False
    # titles of the user's windows, and the one they type or click in now
    others: list[str] = field(default_factory=list)
    user_in: str = ""
    # set while the connection is made again; steps wait for its end
    away: asyncio.Event = field(default_factory=asyncio.Event)
    slow: bool = False
    # what plays there, 16 bit stereo at 48 kHz, and whether it takes its time
    plays: Callable[[float], bytes] | None = None
    plays_on: bool = False
    # recordings that were ended without being given
    unheard: int = 0
    # who hears it live now
    heard_by: int = 0

    def paint(self, box: tuple[int, int, int, int], colour: str) -> None:
        ImageDraw.Draw(self.image).rectangle(box, fill=colour)

    def open_window(self, title: str, box=(10, 10, 100, 80)) -> None:
        self.windows.append(Window(str(len(self.steps) + 100), title, *box))

    def kinds(self) -> list[str]:
        return [step["do"] for step in self.steps]


class FakeRecording:
    """One of a desktop whose time passes at once, unless it ``plays_on``."""

    def __init__(self, desktop: FakeDesktop, seconds: float) -> None:
        self.desktop = desktop
        self.seconds = seconds

    async def left(self) -> float:
        return self.seconds if self.desktop.plays_on else 0.0

    async def end(self) -> Heard:
        part = self.seconds / 2 if self.desktop.plays_on else self.seconds
        return heard(self.desktop.plays(part))

    async def drop(self) -> None:
        self.desktop.unheard += 1


class FakeHearing:
    """The live sound of a desktop, a piece at each call."""

    def __init__(self, desktop: FakeDesktop) -> None:
        self.desktop = desktop
        desktop.heard_by += 1

    async def next(self) -> bytes:
        await asyncio.sleep(0.001)
        if self.desktop.lost:
            raise ScreenLostError("the connection to the screen ended")
        if self.desktop.plays is None:
            raise ScreenError("this desk gives no sound")
        return self.desktop.plays(0.05)

    async def close(self) -> None:
        self.desktop.heard_by -= 1


class FakeScreen:
    note = ""

    @property
    def away(self) -> bool:
        return self.desktop.away.is_set()

    @property
    def slow(self) -> bool:
        return self.desktop.slow

    def __init__(self, desktop: FakeDesktop) -> None:
        self.desktop = desktop
        self.closed = False
        self._seen: bytes | None = None
        # the size and quality of each picture for a person
        self.asked: list[tuple[tuple[int, int] | None, int]] = []
        # as with a real one, a connection learns of a new size by its own pictures
        self.size = desktop.image.size

    @property
    def alive(self) -> bool:
        return not self.desktop.lost and not self.closed

    def _alive(self) -> FakeDesktop:
        if not self.alive:
            raise ScreenLostError("the connection to the screen ended")
        return self.desktop

    async def picture(self, region=None, *, pointer: bool = True) -> bytes:
        image = self._alive().image
        self.size = image.size
        if region:
            x, y, width, height = region
            image = image.crop((x, y, x + width, y + height))
        return _saved(image, "PNG")

    async def view(
        self, *, fresh=False, fit=None, quality=VIEW_QUALITY, wait=0.0
    ) -> bytes | None:
        async def look() -> bytes | None:
            image = self._alive().image
            self.size = image.size
            seen, self._seen = self._seen, image.tobytes()
            return self._seen if fresh or seen != self._seen else None

        if await changed(look, wait) is None:
            return None
        self.asked.append((fit, quality))
        return for_a_person(self.desktop.image, fit, quality)

    async def listen(self, seconds: float) -> FakeRecording:
        if self._alive().plays is None:
            raise ScreenError("this desk gives no sound")
        return FakeRecording(self.desktop, seconds)

    async def hear(self) -> FakeHearing:
        return FakeHearing(self._alive())

    async def windows(self) -> list[Window]:
        return list(self._alive().windows)

    async def words(self, region=None) -> list[Words]:
        if why := self._alive().wordless:
            raise ScreenError(why)
        words = self._alive().words
        if not region:
            return list(words)
        left, top, width, height = region
        return [
            line
            for line in words
            if left <= line.center[0] < left + width
            and top <= line.center[1] < top + height
        ]

    async def exists(self, path: str, text: str = "") -> bool:
        desktop = self._alive()
        return path in desktop.files and text in desktop.logs.get(path, "")

    async def perform(self, step: dict[str, Any]) -> dict[str, Any] | None:
        desktop = self._alive()
        while self.away:
            await asyncio.sleep(0.005)
        desktop.steps.append(step)
        act = desktop.on.get(step["do"])
        answer = act(desktop, step) if act is not None else None
        if hasattr(answer, "__await__"):
            answer = await answer
        if step["do"] == "run":
            return answer or {"exit": 0, "text": "", "cut": False}
        return answer if step["do"] in ("type", "key") else None

    async def let_go(self) -> None:
        self.desktop.let_go += 1

    async def close(self) -> None:
        self.closed = True


class FakeSharedScreen(FakeScreen):
    """The screen on a desktop that has windows of the user too."""

    def __init__(self, desktop: FakeDesktop) -> None:
        super().__init__(desktop)
        self.at_work: AtWork | None = None

    async def others(self) -> list[str]:
        return list(self.desktop.others)

    async def show(self, title: str) -> bool:
        for name in self.desktop.others:
            if title.lower() in name.lower():
                self.desktop.others.remove(name)
                window = Window(name, name, 0, 0, *self.size, users=True)
                self.desktop.windows.append(window)
        for window in self.desktop.windows:
            if title.lower() in window.title.lower():
                self.at_work = AtWork(window.title, window.users)
                return True
        return False

    async def perform(self, step: dict[str, Any]) -> dict[str, Any] | None:
        if self.desktop.user_in:
            raise UserWorksHereError(self.desktop.user_in)
        return await super().perform(step)


class FakePlace:
    def __init__(
        self,
        id: str = "fake.desk",
        shared: bool = False,
        with_user: bool = False,
        walled: bool = True,
    ) -> None:
        self.id = id
        self.features = Features(
            steps=frozenset(KINDS),
            shared=shared,
            about="a desktop made of values",
            with_user=with_user,
            walled=walled,
        )
        self.status = PlaceState(READY)
        self.desktops: dict[str, FakeDesktop] = {}
        self.asked: dict[str, Desk] = {}
        # every desk as it was at the moment it was opened
        self.opened: list[Desk] = []
        self.running: set[str] = set()
        self.screens: list[FakeScreen] = []

    async def state(self) -> PlaceState:
        return self.status

    async def set_up(self, report) -> None:
        self.status = PlaceState(READY)

    async def open(self, desk: Desk) -> FakeScreen:
        name = self.desk_id(desk)
        self.opened.append(desk)
        self.asked.setdefault(name, desk)
        desktop = self.desktops.setdefault(name, FakeDesktop())
        if desktop.lost:
            desktop = self.desktops[name] = FakeDesktop()
        self.running.add(name)
        kind = FakeSharedScreen if self.features.with_user else FakeScreen
        self.screens.append(kind(desktop))
        return self.screens[-1]

    async def stop(self, desk: Desk) -> None:
        self.running.discard(self.desk_id(desk))

    def desk_id(self, desk: Desk) -> str:
        return f"fake-{desk_name(desk)}"

    async def remove(self, desk_id: str) -> None:
        self.running.discard(desk_id)
        self.desktops.pop(desk_id, None)
        self.asked.pop(desk_id, None)

    async def clear(self) -> None:
        self.desktops.clear()
        self.asked.clear()
        self.running.clear()
        self.status = PlaceState(CAN_SET_UP, "system_missing")

    async def desks(self, sizes: bool = True) -> list[DeskInfo]:
        return [
            DeskInfo(
                self.id,
                name,
                desk.session,
                desk.creature,
                name in self.running,
                2_500_000 if sizes else None,
            )
            for name, desk in self.asked.items()
        ]

    @property
    def desktop(self) -> FakeDesktop:
        """The only desktop there is."""
        (desktop,) = self.desktops.values()
        return desktop


def _saved(image: Image.Image, kind: str) -> bytes:
    out = io.BytesIO()
    image.save(out, kind)
    return out.getvalue()
