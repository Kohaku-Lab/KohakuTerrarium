"""Which programs are heard on a desk."""

import time
from collections.abc import Callable

from kohakuterrarium.computer.windows.hand.desk.arrivals import (
    CREATURES,
    USERS,
    Arrivals,
)
from kohakuterrarium.computer.windows.hand.programs.leaving import (
    with_what_they_started,
)


class Playing:
    """The programs of the creature, those too that Windows itself started for it, as it
    does with apps of the Microsoft Store.

    Such a program counts from its first window on, and only while the user has no window
    in it: what it plays may be for them.
    """

    def __init__(
        self, api, arrivals: Arrivals, now: Callable[[], float] = time.time
    ) -> None:
        self._api = api
        self._arrivals = arrivals
        self._began = now()

    def __call__(self) -> set[int]:
        own = self._api.children()
        return own | with_what_they_started(self._api, self._apart(own))

    def _apart(self, own: set[int]) -> set[int]:
        """The programs outside the group of the desk with windows of the creature alone."""
        having: dict[str, set[int]] = {CREATURES: set(), USERS: set()}
        for window in self._api.all_windows():
            if (kind := self._arrivals.known(window)) in having:
                having[kind].add(self._api.program_of(window))
        return {
            program
            for program in having[CREATURES] - having[USERS] - own
            if program and self._api.started(program) >= self._began
        }
