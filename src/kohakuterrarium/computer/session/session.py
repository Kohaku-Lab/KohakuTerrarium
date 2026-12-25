"""One creature at one desk: looking, doing lists of steps, and the user's part."""

import asyncio
from collections.abc import Callable
from contextlib import asynccontextmanager, contextmanager
from dataclasses import asdict, dataclass, field, replace
from typing import Any

from kohakuterrarium.computer.desks import (
    has_owner,
    note_owner,
    note_used,
    remove_desk,
)
from kohakuterrarium.computer.errors import (
    ComputerError,
    PlaceUnavailableError,
    ScreenError,
    ScreenLostError,
)
from kohakuterrarium.computer.pictures import opened, share_different
from kohakuterrarium.computer.places.holds import HOLDS, Holds
from kohakuterrarium.computer.places.protocol import (
    CAN_SET_UP,
    NOT_HERE,
    SETTING_UP,
    AtWork,
    Desk,
    Place,
    Region,
    Screen,
    SharedScreen,
    Window,
    Words,
)
from kohakuterrarium.computer.steps.beside import NOBODY, Tell
from kohakuterrarium.computer.steps.check import checked_region, checked_steps
from kohakuterrarium.computer.steps.kinds import STOP
from kohakuterrarium.computer.steps.reading import in_reading_order
from kohakuterrarium.computer.steps.run import StepReport, StepRun, StepStopped
from kohakuterrarium.screen.control import USER, USER_HOLDS, Control
from kohakuterrarium.screen.source import Glance
from kohakuterrarium.screen.steps import Steps
from kohakuterrarium.utils.policies import FolderLimits

# The part of the screen around a point that must still look the same.
AROUND_POINT = 48
CHANGED_THERE = 0.5
MOVES_BY_ITSELF = 0.05
MOMENT_S = 0.15
TAKEN_OVER = (
    "the user took over the screen; go on, your next call waits until they give it back"
)
STARTS_AGAIN = (
    "the next call starts the desktop again, with its files but without the programs "
    "that were open"
)
STARTS_NEW = "the user has deleted this desktop; the next call starts a new, empty one"

# What the user can do on the live picture.
INPUTS = frozenset({"click", "move", "down", "up", "drag", "scroll", "key", "type"})

CLOSED = "its creature is stopped; its computer starts with it again"
USED = "The user has worked on this screen since your last call."
RESTARTED = (
    "What your programs may reach has changed, so the desktop was started again; the "
    "programs that were open are closed."
)
OVERTAKEN = (
    "the user worked on this screen since your last call; nothing was done, go on from "
    "the screen as it is now"
)


@dataclass
class Look:
    """What a creature sees: the picture and what can be told in words."""

    picture: bytes
    size: tuple[int, int]
    region: Region | None = None
    windows: list[Window] = field(default_factory=list)
    words: list[Words] | None = None
    note: str = ""
    # titles of what the user has open beside it, on a desktop they share
    others: list[str] = field(default_factory=list)


@dataclass
class Done:
    """A list of steps that ran, and the look of the screen after it."""

    report: StepReport
    look: Look


class ComputerSession:
    """The creature's desk in one place, opened at its first use.

    Calls run one after the other. ``round`` counts the model's answers: when one
    list stops early, or the user did something, the lists of the same answer after it
    are not done, as the model wrote them without knowing. It stays 0 where nobody
    counts, and then each call stands by itself.
    """

    # a desk that was deleted is made anew under the same session
    over = False

    def __init__(self, place: Place, desk: Desk, holds: Holds = HOLDS) -> None:
        self.place = place
        self.desk = desk
        # what the sandbox leaves to its programs now; the desk has it from its start
        self.limits = desk.limits
        self._restarted = False
        self.control = Control()
        self.steps = Steps()
        self.round = 0
        # whether there may be a desk to remove
        self.used = False
        # whether a list of steps runs now
        self.doing = False
        # set while its creature is stopped: nobody would shut the desk down then
        self.closed = False
        # whether the desk may run, also without a connection to it
        self._started = False
        self._news = ""
        # whether the user did something there that the creature has not seen
        self._overtaken = False
        # up to this answer the model does not know what the user did
        self._told_round = 0
        self._holds = holds
        self._lock = asyncio.Lock()
        self._opening = asyncio.Lock()
        self._screen: Screen | None = None
        self._shown: bytes | None = None
        # the last whole picture in the creature's conversation, as long as it is sure
        # to be there
        self.whole: bytes | None = None
        self._stopped_round = -1
        # what the screen said of itself when the creature was told last
        self._noted = ""

    @property
    def where(self) -> str:
        return self.place.id

    def about(self) -> dict[str, Any]:
        """The window worked in, on a desktop the user works at too, slow programs, and
        why nothing there can be heard, if so."""
        window = asdict(self.at_work) if self.at_work else None
        deaf = self.place.features.deaf
        return {"window": window, "cards": self.cards, "deaf": deaf}

    async def glance(self) -> Glance:
        """The window worked in, where there is one; a desktop tells nothing of its fields."""
        return Glance(title=self.at_work.title if self.at_work else "")

    def checked(self, step: Any, size: tuple[int, int]) -> list[dict[str, Any]]:
        """An input of the user as steps for the screen."""
        return checked_steps(step, size, INPUTS)

    @property
    def size(self) -> tuple[int, int] | None:
        """The size of the screen, ``None`` before its first use."""
        return self._screen.size if self._screen is not None else None

    async def look(
        self,
        *,
        region: Any = None,
        window: str = "",
        words: bool = False,
        tell: Tell = NOBODY,
    ) -> Look:
        """The screen, a region of it, or the window whose title holds ``window``."""
        async with self._turn(tell) as screen:
            self.steps.begin("look", window)
            if window:
                await self._show(screen, window)
                part: Region | None = await _window_region(screen, window)
            else:
                part = checked_region(region, screen.size)
            look = await self._look(screen, part, words)
            self._noted = screen.note
            look.note = " ".join(filter(None, (screen.note, self._news, look.note)))
            return look

    async def do(
        self,
        steps: Any,
        *,
        on_new_window: str = STOP,
        words: bool = False,
        tell: Tell = NOBODY,
    ) -> Done:
        """Do a list of steps and look at the screen afterwards."""
        asked_in = self.round
        async with self._turn(tell, steps=True) as screen:
            if 0 < asked_in == self._stopped_round:
                raise ComputerError(
                    "nothing was done: an earlier list of the same answer stopped "
                    "before its end; look at what it says first"
                )
            checked = checked_steps(steps, screen.size, self.place.features.steps)
            run = StepRun(
                screen,
                on_new_window=on_new_window,
                gate=self._gate,
                tell=tell,
                shown=self.steps,
            )
            try:
                report = await run.go(checked, self._still_the_same(screen))
            except BaseException:
                self._stopped_round = asked_in
                raise
            self.doing = False
            if report.stopped:
                self._stopped_round = asked_in
            look = await self._look(screen, None, words)
            new = screen.note if screen.note != self._noted else ""
            self._noted = screen.note
            look.note = " ".join(filter(None, (new, self._news, look.note)))
            return Done(report, look)

    @property
    def at_work(self) -> AtWork | None:
        """The window worked in last, on a desktop the user works at too."""
        return getattr(self._screen, "at_work", None)

    @property
    def cards(self) -> list[dict[str, Any]]:
        """Programs that draw on a slower graphics card than the computer has."""
        return getattr(self._screen, "cards", [])

    async def viewer(self) -> Screen:
        """A second connection to the desk, for the user's panel; starts it if needed."""
        if not self.running:
            await self._follow_limits()
            if self._screen is not None:
                await self._forget(self._screen)
            with self._held():
                await self._opened()
        async with self._opening:
            if self._screen is None:
                raise ScreenLostError("the computer was shut down")
            return await self.place.open(self.desk)

    @property
    def running(self) -> bool:
        return self._screen is not None and self._screen.alive

    async def stop(self) -> None:
        """Shut the desk down; what is in it stays for the next use."""
        self._holds.release(self.place.id, self.desk)
        async with self._opening:
            screen, self._screen = self._screen, None
            self._shown = None
            if screen is not None:
                await screen.close()
            if self._started:
                await self.place.stop(self.desk)
                self._started = False

    async def start_over(self) -> None:
        """Throw the desk away; the next use starts a new one."""
        await self.stop()
        await remove_desk(self.place, self.place.desk_id(self.desk))
        self.used = False

    def _gate(self) -> None:
        if self.control.holder == USER:
            raise StepStopped(TAKEN_OVER)
        if self._overtaken:
            raise StepStopped(OVERTAKEN)

    @asynccontextmanager
    async def _turn(self, tell: Tell, steps: bool = False):
        """The screen for one call, once the calls before it and the user are done.

        A call that does ``steps`` has the screen from the moment the user is done.
        """
        asked_in = self.round
        async with self._lock:
            await self.control.free(
                lambda waits: tell.waits(USER_HOLDS if waits else "", "")
            )
            self.doing = steps
            await self._follow_limits()
            used = self.control.was_used()
            if used:
                self._told_round = self.round
            self._overtaken = used or 0 < asked_in <= self._told_round
            news = (used and USED, self._restarted and RESTARTED)
            self._news = " ".join(filter(None, news))
            self._restarted = False
            try:
                with self._held():
                    screen = await self._opened()
                    try:
                        yield screen
                    except ScreenLostError as exc:
                        await self._forget(screen)
                        if not self.place.features.resets:
                            raise
                        then = STARTS_AGAIN if has_owner(self.desk) else STARTS_NEW
                        raise ScreenLostError(f"{exc}; {then}") from exc
            finally:
                self.doing = False
                self.steps.end()

    @contextmanager
    def _held(self):
        """Have the place for the block, if only one creature at a time can."""
        if not self.place.features.shared:
            yield
            return
        who = self.place.id, self.desk
        self._holds.take(*who)
        try:
            yield
        finally:
            if self.running:
                self._holds.rest(*who)
            else:
                self._holds.release(*who)

    async def _opened(self) -> Screen:
        async with self._opening:
            if self.closed:
                raise PlaceUnavailableError(CLOSED)
            if self._screen is None:
                await self._ready()
                note_used(self.place.id)
                note_owner(self.desk)
                self.used = self._started = True
                self._screen = await self.place.open(self.desk)
            return self._screen

    def belongs_to(self, session: str, creature: str) -> None:
        """Say whose the desk is now, after a rename or in another session."""
        if (self.desk.session, self.desk.creature) != (session, creature):
            self.desk = replace(self.desk, session=session, creature=creature)

    async def _follow_limits(self) -> None:
        """Shut the desk down when what its programs may reach is no longer the same;
        the next opening starts it with what holds now."""
        if self._started and _held(self) != _held(self, self.limits):
            await self.stop()
            self._restarted = True
        self.desk = replace(self.desk, limits=self.limits)

    async def _forget(self, screen: Screen) -> None:
        """Drop a lost connection. What the creature saw last stays known, so that a
        click it plans on the old picture is not done on a fresh desktop."""
        if self._screen is screen:
            self._screen = None
        await screen.close()

    async def _ready(self) -> None:
        state = await self.place.state()
        if state.status == SETTING_UP and not state.usable:
            raise PlaceUnavailableError(
                f"{self.place.id} is still being set up"
                + (f" ({state.detail})" if state.detail else "")
                + "; it takes a few minutes"
            )
        if state.status == CAN_SET_UP and state.told_creature:
            raise PlaceUnavailableError(state.told_creature)
        if state.status == CAN_SET_UP:
            raise PlaceUnavailableError(
                f"{self.place.id} is not set up yet; the user can do it in the settings"
            )
        if state.status == NOT_HERE:
            raise PlaceUnavailableError(f"{self.place.id}: {state.detail}")

    async def _show(self, screen: Screen, title: str) -> None:
        """Lay the window on top; the creature then knows the whole of the new screen."""
        if isinstance(screen, SharedScreen) and await screen.show(title):
            self._shown = await screen.picture()

    async def _look(self, screen: Screen, region: Region | None, words: bool) -> Look:
        """What is there now; where no words can be read, the note says why."""
        picture = await screen.picture(region)
        if region is None:
            self._shown = picture
        look = Look(picture, screen.size, region, await screen.windows())
        if words:
            try:
                look.words = in_reading_order(await screen.words(region))
            except ScreenLostError:
                raise
            except ScreenError as exc:
                look.note = f"No words were read: {exc}."
        if isinstance(screen, SharedScreen):
            look.others = await screen.others()
        return look

    def _still_the_same(self, screen: Screen) -> Callable[[dict[str, Any]], Any]:
        """Refuse a first point where the screen no longer looks as the creature saw it."""

        async def ask(step: dict[str, Any]) -> None:
            point = _first_point(step)
            if point is None or self._shown is None:
                return
            region = _around(point, screen.size)
            now = await screen.picture(region, pointer=False)
            before = await asyncio.to_thread(_part, self._shown, region)
            if share_different(before, opened(now)) < CHANGED_THERE:
                return
            await asyncio.sleep(MOMENT_S)
            again = await screen.picture(region, pointer=False)
            if share_different(opened(now), opened(again)) > MOVES_BY_ITSELF:
                return
            raise StepStopped(
                f"the screen has changed at ({point[0]:g}, {point[1]:g}) since your "
                "last picture; nothing was done, the new picture is here"
            )

        return ask


def _held(session: ComputerSession, limits: FolderLimits | None = None) -> FolderLimits:
    """What a desk is started with; the rules for programs here are nothing to a
    computer of its own."""
    limits = session.desk.limits if limits is None else limits
    if not session.place.features.walled:
        return limits
    return replace(limits, confined=False, rules="")


def _first_point(step: dict[str, Any]) -> tuple[float, float] | None:
    if "x" in step:
        return step["x"], step["y"]
    return step["path"][0] if step.get("path") else None


def _around(point: tuple[float, float], size: tuple[int, int]) -> Region:
    side = AROUND_POINT
    x = int(min(max(0, point[0] - side / 2), max(0, size[0] - side)))
    y = int(min(max(0, point[1] - side / 2), max(0, size[1] - side)))
    return x, y, min(side, size[0]), min(side, size[1])


def _part(png: bytes, region: Region):
    x, y, width, height = region
    return opened(png).crop((x, y, x + width, y + height))


async def _window_region(screen: Screen, title: str) -> Region:
    windows = await screen.windows()
    for window in reversed(windows):
        if title.lower() in window.title.lower():
            full_w, full_h = screen.size
            left, top = max(0, window.x), max(0, window.y)
            right = min(full_w, window.x + window.width)
            bottom = min(full_h, window.y + window.height)
            if right <= left or bottom <= top:
                raise ComputerError(f"the window {window.title!r} is off the screen")
            return checked_region([left, top, right - left, bottom - top], screen.size)
    names = "; ".join(window.title for window in windows) or "none"
    raise ComputerError(f"no window is called {title!r}; open windows: {names}")
