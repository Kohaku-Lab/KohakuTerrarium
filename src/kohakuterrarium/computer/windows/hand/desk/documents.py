"""Which documents in a window with tabs the creature opened, and how to close them."""

import threading
import time
from collections.abc import Callable, Collection
from dataclasses import dataclass
from typing import Protocol

from kohakuterrarium.computer.windows.hand.desk.arrivals import shows

# A window may come before its tabs; it is asked again this often while it is new.
ASK_AGAIN_S = 0.5


@dataclass(frozen=True)
class Document:
    """A tab with a document in it. ``key`` stays the same while it is open."""

    key: tuple[int, ...]
    name: str
    chosen: bool = False


class Tabs(Protocol):
    """What reads and closes the tabs of a window."""

    def read(self, window: int) -> list[Document] | None:
        """The tabs; ``None`` when the program does not answer."""

    def close(self, window: int, document: Document) -> bool: ...


class Documents:
    """Remembers the creature's own tabs; every other one is the user's."""

    def __init__(self, tabs: Tabs, clock: Callable[[], float] = time.monotonic) -> None:
        self._tabs = tabs
        self._clock = clock
        self._asked: dict[int, float] = {}
        # what the first look saw, until the tabs stay as they are
        self._first: dict[int, list[Document]] = {}
        self._settled: set[int] = set()
        # new windows are also looked at beside the steps
        self._lock = threading.RLock()
        self._ours: dict[int, dict[tuple[int, ...], str]] = {}
        self._seen: dict[int, set[tuple[int, ...]]] = {}

    def meet(self, window: int, names: frozenset[str]) -> None:
        """Look into a window that came with a step speaking of ``names``.

        The creature's own is the last tab, when it is the chosen one and shows what
        the step opened; but not before two looks saw the same, as a program puts the
        old tabs of the user there first.
        """
        with self._lock:
            if self._is_to_meet(window):
                self._look_into(window, names)

    def _look_into(self, window: int, names: frozenset[str]) -> None:
        self._asked[window] = self._clock()
        there = self._tabs.read(window) or []
        self._seen.setdefault(window, set()).update(d.key for d in there)
        self._ours.setdefault(window, {})
        if there and there == self._first.get(window):
            self._settled.add(window)
            last = there[-1]
            if last.chosen and any(shows(last.name, name) for name in names):
                self._ours[window][last.key] = last.name
        self._first[window] = there

    def _is_to_meet(self, window: int) -> bool:
        """Whether its tabs are not certain yet, and it is time to look again."""
        asked = self._asked.get(window, -ASK_AGAIN_S)
        return window not in self._settled and self._clock() - asked >= ASK_AGAIN_S

    def is_uncertain(self, window: int) -> bool:
        """Whether there are tabs in it, and nobody knows yet whose."""
        return bool(self._seen.get(window)) and window not in self._settled

    def _has_tabs(self, window: int) -> bool:
        return bool(self._seen.get(window))

    def before(self, window: int) -> None:
        """Before a step in the window: what is new in it, the user opened."""
        if window in self._settled:
            self._seen[window] |= {d.key for d in self._tabs.read(window) or []}

    def after(self, window: int) -> None:
        """After a step in the window: what is new in it, the creature opened."""
        if window not in self._settled:
            return
        ours, seen = self._ours[window], self._seen[window]
        for document in self._tabs.read(window) or []:
            if document.key in ours or document.key not in seen:
                ours[document.key] = document.name
            seen.add(document.key)

    def own(self, window: int) -> tuple[list[Document], bool]:
        """The tabs that are certainly the creature's, and whether that is all there is.

        A program that does not answer may hold anything.
        """
        there, ours = self._tabs.read(window), self._ours.get(window, {})
        if there is None or (self._has_tabs(window) and not there):
            return [], False
        mine = [d for d in there if ours.get(d.key) == d.name]
        return mine, len(mine) == len(there)

    def is_open(self, window: int, key: tuple[int, ...]) -> bool:
        return any(d.key == key for d in self._tabs.read(window) or [])

    def holds_others(self, window: int) -> bool:
        """Whether there are certainly tabs of the user beside the creature's."""
        others = self._seen.get(window, set()) - set(self._ours.get(window, {}))
        return window in self._settled and bool(others)

    def keep(self, windows: Collection[int]) -> None:
        """Forget all others: Windows gives the number of a closed one out again."""
        with self._lock:
            for known in (self._asked, self._first, self._ours, self._seen):
                for window in set(known) - set(windows):
                    del known[window]
            self._settled &= set(windows)

    def close(self, window: int, document: Document) -> bool:
        return self._tabs.close(window, document)
