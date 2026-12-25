"""Which windows came with the work of the creature, and which are the user's."""

import re
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import PureWindowsPath

# So long after a step a window still counts as one that came with it.
GRACE_S = 10.0
LOOK_EVERY_S = 0.1
# So long a window counts as one that has just come.
NEW_S = 2.0
# A program may bring a window up twice while it opens a file.
AGAIN_S = 1.5
# A program may still come to the front this long after an action in it.
ACTS_ON_S = 0.5
# The user touched mouse or keyboard this shortly before: the window may be theirs.
TOUCHED_MS = 2000
SHORTEST_NAME = 4

USERS, DOUBTFUL, CREATURES = "user", "doubtful", "creature"


@dataclass
class Step:
    """One step of the creature; ``names`` are the programs and files it speaks of.

    ``before`` are the windows that were there, ``put_away`` the minimised ones.
    """

    before: frozenset[int]
    put_away: frozenset[int]
    names: frozenset[str]
    began: float
    began_at: float
    until: float = float("inf")
    # the window a click or a key goes to
    on: int = 0
    # the windows as they lay, the front one first
    order: tuple[int, ...] = ()
    # windows that it brought up, and when they first went back
    gone_back: dict[int, float] = field(default_factory=dict)
    # a process: what it or one below it opens meanwhile is certainly the creature's
    of: int = 0


class Arrivals:
    """Judges each window once, when it is seen first.

    A window of a program outside the group of the hand (a packaged app, a program that
    was running already) is the creature's only when it is certain; else the user's.
    ``DOUBTFUL`` is a window of the creature's program that the user may have opened.
    ``untouched_s`` tells since when they have pressed nothing, which is enough where the
    step names the window; else, and without it, moving the mouse counts too.
    """

    def __init__(
        self,
        api,
        clock: Callable[[], float] = time.monotonic,
        now: Callable[[], float] = time.time,
        *,
        untouched_s: Callable[[], float] | None = None,
    ) -> None:
        self._api = api
        self._clock = clock
        self._now = now
        self._untouched_s = untouched_s or (lambda: api.idle_ms() / 1000)
        self._steps: list[Step] = []
        self._kinds: dict[int, str] = {}
        self._came: dict[int, float] = {}
        # windows in which nothing can be the user's
        self._certain: set[int] = set()
        self._looked = -LOOK_EVERY_S

    def begin(self, code: str = "", on: int = 0, of: int = 0) -> Step:
        """A step begins: a script with this ``code``, an action ``on`` a window, or a
        window ``of`` a process."""
        self._forget()
        known = frozenset(self._api.all_windows())
        order = tuple(self._api.windows())
        put_away = frozenset(filter(self._api.is_minimised, order))
        step = Step(
            known,
            put_away,
            names_in(code),
            self._clock(),
            self._now(),
            on=on,
            order=order,
            of=of,
        )
        self._steps.append(step)
        return step

    def end(self, step: Step) -> None:
        step.until = self._clock() + GRACE_S

    def look(self) -> None:
        """Judge what is new; called many times a second."""
        if self._clock() - self._looked >= LOOK_EVERY_S:
            self._looked = self._clock()
            for window in self._api.windows():
                self.kind(window)

    def kind(self, window: int) -> str:
        """``USERS``, ``DOUBTFUL`` or ``CREATURES``; a dialog is what its window is."""
        main = self._api.main_of(window)
        if (said := self._kinds.get(main)) is None:
            if not self._api.program_of(main) and self.came_of(main):
                self._came[main] = self._clock()
                return DOUBTFUL
            said = self._judged(main)
            # a window without a title is not finished yet, or never one to work in
            if self._api.title(main):
                self._kinds[main] = said
                self._came[main] = self._clock()
        return said

    def known(self, window: int) -> str:
        """The same, without judging a window that nobody has asked about; empty then."""
        return self._kinds.get(self._api.main_of(window), "")

    def is_certain(self, window: int) -> bool:
        """Whether nothing in it can be the user's."""
        return self._api.main_of(window) in self._certain

    def came_of(self, window: int) -> Step | None:
        """The latest step this window can have come with."""
        now, main = self._clock(), self._api.main_of(window)
        fitting = (s for s in self._steps if main not in s.before and now <= s.until)
        return max(fitting, key=lambda step: step.began, default=None)

    def is_new(self, window: int) -> bool:
        """Whether it came a moment ago, and may not be complete yet."""
        return self.came_of(window) is not None

    def just_came(self, window: int) -> bool:
        """Whether it was not there two seconds ago, so nobody can have asked for it."""
        return self._clock() - self._came.get(window, -NEW_S) < NEW_S

    def names_of(self, window: int) -> frozenset[str]:
        step = self.came_of(window)
        return step.names if step else frozenset()

    def called_up(self, window: int) -> bool:
        """Whether a step, and not the user, brought up this window that was there.

        That is so only for a moment after it went back: then they want to see it.
        """
        return any(
            self._clock() <= step.until
            and window in step.before
            and self._may_go_back(step, window)
            and self._is_named(step, window)
            for step in self._steps
        )

    def acted_on(self, window: int) -> bool:
        """Whether an action of the creature in this window is being done now."""
        main, now = self._api.main_of(window), self._clock()
        return any(
            step.on == main and now <= step.until - GRACE_S + ACTS_ON_S
            for step in self._steps
            if step.on
        )

    def is_at_work(self) -> bool:
        """Whether a step is being done now, or ended a moment ago."""
        now = self._clock()
        return any(now <= s.until - GRACE_S + ACTS_ON_S for s in list(self._steps))

    def went_back(self, window: int) -> None:
        """The window gave the front back to the user."""
        for step in self._steps:
            step.gone_back.setdefault(window, self._clock())

    def above(self, window: int) -> int:
        """The window that lay right above it before the latest step, if any does."""
        shown = [w for w in self._api.windows() if not self._api.is_minimised(w)]
        for step in reversed(self._steps):
            if window in step.order:
                higher = step.order[: step.order.index(window)]
                return next((w for w in reversed(higher) if w in shown), 0)
        return 0

    def was_put_away(self, window: int) -> bool:
        """Whether a window that a step called up was minimised before."""
        return any(window in step.put_away for step in self._steps)

    def _judged(self, main: int) -> str:
        program = self._api.program_of(main)
        step = self.came_of(main)
        if step is not None and self._is_of(step, program):
            self._certain.add(main)
            return CREATURES
        if self._api.process_of(main) in self._api.children():
            others = {
                self._api.program_of(window)
                for window, kind in list(self._kinds.items())
                if kind != USERS and window != main
            }
            if step or program not in others or self._api.idle_ms() >= TOUCHED_MS:
                return CREATURES
            return DOUBTFUL
        if step is None:
            return USERS
        since, idle = self._clock() - step.began, self._api.idle_ms() / 1000
        fresh = self._api.started(program) >= step.began_at
        if self._is_named(step, main):
            sure = fresh or self._untouched_s() >= since
        else:
            sure = fresh and idle >= since
        return CREATURES if sure else USERS

    def _is_of(self, step: Step, program: int) -> bool:
        """Whether the step opens a window of this program, or does something in one
        that is certain."""
        if step.on in self._certain:
            return self._api.program_of(step.on) == program
        if not step.of:
            return False
        parents, seen = self._api.parents(), set()
        while program and program not in seen:
            if program == step.of:
                return True
            seen.add(program)
            program = parents.get(program, 0)
        return False

    def _may_go_back(self, step: Step, window: int) -> bool:
        return self._clock() - step.gone_back.get(window, self._clock()) < AGAIN_S

    def _is_named(self, step: Step, window: int) -> bool:
        """Whether the step spoke of the program of the window or of the file in it."""
        path = self._api.path(self._api.program_of(window))
        program = PureWindowsPath(path).stem.lower()
        title = self._api.title(window)
        return any(
            program.startswith(name) if "." not in name else shows(title, name)
            for name in step.names
        )

    def _forget(self) -> None:
        """Drop what is over: Windows gives the number of a closed window out again."""
        there, now = set(self._api.all_windows()), self._clock()
        self._kinds = {w: kind for w, kind in self._kinds.items() if w in there}
        self._came = {w: when for w, when in self._came.items() if w in there}
        self._certain &= there
        self._steps = [step for step in self._steps if now <= step.until]


def shows(title: str, name: str) -> bool:
    """Whether a title or a tab names this file or folder. Windows hides the ending of
    files it knows, so a file may stand there without it."""
    title, stem = title.lower(), PureWindowsPath(name).stem
    parts = {part.strip(" *●") for part in re.split(r" [-–—] ", title)}
    return name in parts or stem in parts or ("." in name and name in title)


def names_in(code: str) -> frozenset[str]:
    """The words of a script that can be a program, and the files, without folders."""
    paths = re.split(r"[\s'\"`(){}\[\]|;,=&<>]+", code.lower())
    last = {re.split(r"[\\/:]", path.rstrip("\\/"))[-1].strip(".-") for path in paths}
    names = {name.removesuffix(".exe") for name in last}
    return frozenset(name for name in names if len(name) >= SHORTEST_NAME)
