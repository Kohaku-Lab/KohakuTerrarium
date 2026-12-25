"""The short lessons of ktui: one sentence above the input, about the page that is shown.

Each step ends when the user has done what it says, with the real keys. A lesson opens by
itself once, for somebody new, the first time its page or ctrl+k is open and nothing else
goes on; ``/lesson`` shows one again. ``alt+l`` or leaving the page ends it. What was seen is
kept with that of the web page.
"""

import asyncio
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

from kohakutui.ui import Cell, Node, Picker, Text

import kohakuterrarium.terminal.ktui.frame.data as data
from kohakuterrarium.studio.lessons.kept import Kept, begin, kept
from kohakuterrarium.terminal.ktui.pages.graph.graph import GRAPH
from kohakuterrarium.terminal.ktui.pages.graph.team import read
from kohakuterrarium.terminal.ktui.pages.work.work import WORK
from kohakuterrarium.terminal.ktui.start.sessions import session_dir
from kohakuterrarium.terminal.ktui.words import say

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.shell.shell import KtuiShell

PALETTE = "palette"
# a page stands still for this many looks, one a second or more, before a lesson opens on it
QUIET_LOOKS = 2


def _nothing(_: "KtuiShell") -> None:
    return None


def _never(_: "KtuiShell") -> bool:
    return False


@dataclass(frozen=True)
class Step:
    """``words`` tell what to do. It is done once ``now`` says something else than at its
    start, or one of ``keys`` (actions of the key table) was pressed. It is left out
    ``unless`` it has a use."""

    words: Callable[[], str]
    now: Callable[["KtuiShell"], Any] = _nothing
    keys: tuple[str, ...] = ()
    unless: Callable[["KtuiShell"], bool] = _never


@dataclass(frozen=True)
class Lesson:
    """``after`` is what the user can do then."""

    title: Callable[[], str]
    after: Callable[[], str]
    steps: tuple[Step, ...]


def _channels(shell: "KtuiShell") -> int:
    graph = data.graph_of(shell)
    return len(graph.channels) if graph is not None else 0


def _drives(shell: "KtuiShell") -> int:
    return len(shell.chrome.pages.work.drives.rows)


def _opened(shell: "KtuiShell") -> tuple:
    reading = shell.chrome.pages.work.frame.reading
    return reading, shell.dialogs, shell.forms.is_open, shell.palette.is_open


def _who_hears(shell: "KtuiShell") -> tuple:
    team = read(shell)
    return team.sends, team.listens


LESSONS = {
    WORK: Lesson(
        lambda: say("Give a creature a goal, and see all that goes on"),
        lambda: say(
            "It keeps at it by itself, and you answer or stop it in one place."
        ),
        (
            Step(
                lambda: say(
                    "n sets a goal. A creature keeps working at it by itself until it is reached."
                ),
                now=_drives,
                unless=lambda shell: "new_goal" not in shell.chrome.pages.can()
                or _drives(shell) > 0,
            ),
            Step(
                lambda: say(
                    "↑↓ goes over what waits for you, what runs, what is planned and what is done."
                ),
                keys=("work_up", "work_down"),
            ),
            Step(
                lambda: say(
                    "enter opens it: read what happens, answer, pause or stop it."
                ),
                now=_opened,
            ),
        ),
    ),
    GRAPH: Lesson(
        lambda: say("Have creatures work together"),
        lambda: say(
            "Add a creature, let them read each other in a channel, and write to all at once."
        ),
        (
            Step(
                lambda: say("a adds a creature to the one that is here."),
                now=lambda shell: len(shell.entries),
                unless=lambda shell: shell.multi,
            ),
            Step(
                lambda: say("n names a channel. What is said there, all of them read."),
                now=_channels,
                unless=lambda shell: _channels(shell) > 0,
            ),
            Step(
                lambda: say(
                    "Go with ↑↓←→ to where a creature meets the channel. s: whether it sends there, "
                    "l: whether it listens."
                ),
                now=_who_hears,
            ),
            Step(
                lambda: say(
                    "enter on the name of the channel opens it. Write there, and all who listen read it."
                ),
                now=lambda shell: shell.chrome.channel is not None,
            ),
        ),
    ),
    PALETTE: Lesson(
        lambda: say("Go to anything without knowing its key"),
        lambda: say("One place finds every creature, channel, setting and command."),
        (
            Step(
                lambda: say(
                    "Type part of a name: a creature, a channel, a setting, a command."
                ),
                now=lambda shell: bool(shell.palette.query),
            ),
            Step(lambda: say("↑↓ picks one, enter goes there."), keys=("pick_enter",)),
        ),
    ),
}


class Teaching:
    """``KtuiShell.teaching``."""

    def __init__(self, shell: "KtuiShell"):
        self.shell = shell
        # what the user has seen; None until it is read
        self._kept: Kept | None = None
        self._lesson: Lesson | None = None
        self._place = ""
        self._at = 0
        self._before: Any = None
        self._node: Node | None = None
        self._quiet = 0

    # -- what was seen --------------------------------------------------

    async def load(self) -> None:
        store = getattr(self.shell.focused.agent, "session_store", None)
        name = Path(getattr(store, "path", "") or "").name
        self._kept = await asyncio.to_thread(kept, session_dir(), but=name)

    def _is_pending(self, place: str) -> bool:
        seen = self._kept
        return seen is not None and seen.new and f"ktui.{place}" not in seen.seen

    async def _begin(self, place: str, by_itself: bool) -> bool:
        known = self._kept
        if known is not None:
            seen = (*known.seen, f"ktui.{place}")
            self._kept = Kept(known.new, known.way, seen)
        return await asyncio.to_thread(begin, f"ktui.{place}", by_itself=by_itself)

    # -- opening --------------------------------------------------------

    async def open(self, name: str = "") -> None:
        """``/lesson``: the one called ``name``, else a choice."""
        shell = self.shell
        if name not in LESSONS:
            items = [
                {"label": one.title(), "detail": one.after(), "value": place}
                for place, one in LESSONS.items()
            ]
            title = say("Which one shall ktui show you?")
            name = str(await shell.panel(Picker(items=items, title=title)) or "")
        if name not in LESSONS:
            return
        if name == PALETTE:
            if not shell.palette.everything:
                shell.palette.toggle()
                await asyncio.sleep(0)
        else:
            if shell.mode != "fullscreen":
                shell.set_mode("fullscreen")
            shell.chrome.show_page(name)
        self._start(name)
        await self._begin(name, False)

    def _here(self) -> str:
        """The place with a lesson that is open now, or an empty string."""
        shell = self.shell
        if shell.palette.everything:
            return PALETTE
        return shell.chrome.page if shell.chrome.page in (WORK, GRAPH) else ""

    def _disturbs(self) -> bool:
        """Something goes on that a lesson would come between."""
        shell = self.shell
        busy = any(map(shell.is_busy, shell.entries.values()))
        waits = shell.interactions.count or shell.elsewhere.here
        return bool(busy or waits or shell.dialogs or shell.forms.is_open)

    def second_passed(self) -> None:
        """Opens the lesson of what is shown, for somebody new to it."""
        here = "" if self._lesson else self._here()
        if not here or not self._is_pending(here) or self._disturbs():
            self._quiet = 0
            return
        self._quiet += 1
        if self._quiet >= QUIET_LOOKS:
            self._quiet = 0
            self.shell.spawn(self._by_itself(here))

    async def _by_itself(self, place: str) -> None:
        if await self._begin(place, True) and self._here() == place:
            self._start(place)

    # -- the steps ------------------------------------------------------

    def _start(self, place: str) -> None:
        self.end()
        self._place, self._lesson, self._at = place, LESSONS[place], -1
        self._go_on()

    def _go_on(self) -> None:
        """On to the next step that has a use here."""
        steps = self._lesson.steps
        self._at += 1
        while self._at < len(steps) and steps[self._at].unless(self.shell):
            self._at += 1
        if self._at >= len(steps):
            self.end()
            return
        self._before = steps[self._at].now(self.shell)
        self._show(steps[self._at].words())

    def _show(self, words: str) -> None:
        self._clear()
        self._node = self.shell.app.live.add(
            Cell(
                role="system",
                icon="›",
                title=words,
                tone="accent",
                children=[Text(say("alt+l: no more of this"), tone="muted")],
            ),
            index=0,
        )

    def pressed(self, action: str) -> None:
        """A bound key was pressed."""
        if action == "end_lesson":
            self.end()
        elif self._lesson and action in self._lesson.steps[self._at].keys:
            self._go_on()

    def look(self) -> None:
        """Goes on when the step is done; ends when the user went elsewhere."""
        if self._lesson is None:
            return
        shell, step = self.shell, self._lesson.steps[self._at]
        if step.now(shell) != self._before:
            self._go_on()
        covered = shell.palette.is_open or shell.dialogs or shell.forms.is_open
        if self._lesson and self._here() != self._place:
            if self._place == PALETTE or not covered:
                self.end()

    def end(self) -> None:
        self._lesson = None
        self._clear()

    def _clear(self) -> None:
        if self._node is not None:
            self._node.remove()
            self._node = None


__all__ = ["LESSONS", "Teaching"]
