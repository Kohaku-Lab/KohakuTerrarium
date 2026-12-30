"""Which windows came with the work of the creature, and which are the user's."""

import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field

from kohakuterrarium.computer.macos.hand.names import is_named
from kohakuterrarium.computer.macos.hand.sight import UNKNOWN, WINDOW, has_place

USERS, CREATURES = "user", "creature"
# So long after a step a window still counts as one that came with it.
GRACE_S = 10.0
# A program may still come to the front this long after a step.
ACTS_S = 1.5
# The user touched the program this shortly before: the window is theirs.
TOUCHED_S = 2.0
LOOK_EVERY_S = 0.1
# A program that starts does not say at once what its windows are.
SORTED_WITHIN_S = 5.0
# The bar with the menus, the Dock and what lies above every program.
FURNITURE = frozenset({20, 24, 25})
HIGHEST_LAYER = 103
# It shows the dialogs for files of programs that may not see the files themselves.
FILE_DIALOGS = "openAndSavePanelService"


@dataclass
class Step:
    """One step of the creature: a click ``on`` a window, or something that opens
    ``programs`` or whatever has one of these ``names`` or was started ``below`` a
    process."""

    began: float
    began_at: float
    on: int = 0
    process: int = 0
    names: frozenset[str] = frozenset()
    below: int = 0
    programs: set[int] = field(default_factory=set)
    until: float = float("inf")


class Owners:
    """Judges each window once, when it is seen first.

    A program on a Mac runs once and has windows of the user and of the creature side by
    side, so it is the window that belongs to somebody and not the program.
    """

    def __init__(
        self,
        api,
        user,
        clock: Callable[[], float] = time.monotonic,
        now: Callable[[], float] = time.time,
    ) -> None:
        self._api, self._user = api, user
        self._clock, self._now = clock, now
        self._lock = threading.RLock()
        self._kinds = dict.fromkeys(api.ids(), USERS)
        # dialogs and menus, with the window they belong to
        self._mains: dict[int, int] = {}
        self._sorts: dict[int, str] = {}
        # windows whose program has not said what they are, since when
        self._unsorted: dict[int, float] = {}
        self._steps: list[Step] = []
        # programs that run because the creature started them
        self.programs: set[int] = set()
        # the sessions of its scripts; what they start stays in them
        self.sessions: set[int] = set()
        self._looked = -LOOK_EVERY_S

    def begin(
        self,
        on: int = 0,
        process: int = 0,
        names: frozenset[str] = frozenset(),
        below: int = 0,
    ) -> Step:
        with self._lock:
            now = self._clock()
            self._steps = [step for step in self._steps if now <= step.until]
            step = Step(now, self._now(), on, process, names, below)
            self._steps.append(step)
            return step

    def end(self, step: Step) -> None:
        step.until = self._clock() + GRACE_S

    def opened(self, step: Step, process: int, is_new: bool) -> None:
        """The step opened something in this program, which is new if it did not run."""
        with self._lock:
            step.programs.add(process)
            if is_new:
                self.programs.add(process)

    def look(self) -> None:
        """Judge what is new; called many times a second."""
        if self._clock() - self._looked >= LOOK_EVERY_S:
            self._looked = self._clock()
            for window in self._api.windows():
                self.kind(window)

    def kind(self, window) -> str:
        """``USERS`` or ``CREATURES``; a dialog and a menu are what their window is."""
        with self._lock:
            if window.id not in self._kinds:
                self._kinds[window.id] = self._judged(window)
                self._unsorted[window.id] = self._clock()
            # what it is shows in where it lies
            if window.id in self._unsorted and has_place(window.box):
                self._sort(window)
            return self._kinds[window.id]

    def _sort(self, window) -> None:
        """Ask what the window is, and to which one it belongs."""
        sort = self._api.kind(window)
        if sort == UNKNOWN:
            if self._clock() - self._unsorted[window.id] >= SORTED_WITHIN_S:
                del self._unsorted[window.id]
            return
        del self._unsorted[window.id]
        self._sorts[window.id] = sort
        if sort != WINDOW and (main := self._window_of(window)):
            self._mains[window.id] = main
            self._kinds[window.id] = self._kinds.get(main, USERS)

    def _window_of(self, window) -> int:
        """The window it lies on: the one a step works in, else the one in use."""
        for step in reversed(self._steps):
            if step.on and self._clock() <= step.until and self._is_of(step, window):
                there = self._api.lookup({step.on})
                if there and _overlap(there[0].box, window.box):
                    return self.main_of(step.on)
        main = self._api.main_window(window.process)
        return self.main_of(main) if main != window.id else 0

    def own(self) -> set[int]:
        with self._lock:
            return {window for window, kind in self._kinds.items() if kind == CREATURES}

    def forget(self, windows: set[int]) -> None:
        """Drop windows that are gone: their numbers are given out again."""
        with self._lock:
            for window in windows:
                self._kinds.pop(window, None)
                self._mains.pop(window, None)
                self._sorts.pop(window, None)
                self._unsorted.pop(window, None)

    def main_of(self, window: int) -> int:
        """The window a dialog or a menu belongs to, else the window itself."""
        return self._mains.get(window, window)

    def sort_of(self, window: int) -> str:
        """Whether it is a window for itself, a dialog, or a menu and the like."""
        return self._sorts.get(window, WINDOW)

    def is_at_work(self) -> bool:
        """Whether a step is being done now, or ended a moment ago."""
        now = self._clock()
        steps = list(self._steps)
        return any(now <= step.until - GRACE_S + ACTS_S for step in steps)

    def works_with(self, process: int) -> bool:
        """Whether the creature has something to do with this program now."""
        if self.is_started(process):
            return True
        now = self._clock()
        steps = [s for s in list(self._steps) if now <= s.until]
        return any(self._works_in(step, process) for step in steps)

    def _works_in(self, step: Step, process: int) -> bool:
        if process == step.process or process in step.programs:
            return True
        return bool(step.below) and step.below in self._api.lineage(process)[1:]

    def is_started(self, process: int) -> bool:
        """Whether it runs because the creature started it."""
        if self._api.session(process) in self.sessions:
            self.programs.add(process)
        return process in self.programs

    def _judged(self, window) -> str:
        if window.layer in FURNITURE or not 0 <= window.layer <= HIGHEST_LAYER:
            return USERS
        now = self._clock()
        step = next(
            (
                step
                for step in reversed(self._steps)
                if now <= step.until and self._is_of(step, window)
            ),
            None,
        )
        touched = self._user.touched(window.process)
        if step is not None:
            return USERS if touched > step.began else CREATURES
        if self.is_started(window.process):
            return USERS if now - touched < TOUCHED_S else CREATURES
        return USERS

    def _is_of(self, step: Step, window) -> bool:
        """Whether the window can have come with the step."""
        process = window.process
        if self._works_in(step, process):
            return True
        path = self._api.path(process)
        if FILE_DIALOGS in path and (step.on or step.programs):
            return True
        if self.is_started(process):
            return True
        if not is_named(self._api.app_of(path) or path, step.names):
            return False
        if self._api.began(process) >= step.began_at:
            self.programs.add(process)
        return True


def _overlap(one: tuple[int, ...], other: tuple[int, ...]) -> bool:
    return all(
        max(one[side], other[side])
        < min(one[side] + one[side + 2], other[side] + other[side + 2])
        for side in (0, 1)
    )
