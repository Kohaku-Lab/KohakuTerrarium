"""Which documents in a window with tabs the creature opened, and how to close them."""

import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

# A window may come before its tabs; it is asked again this often while it is new.
ASK_AGAIN_S = 0.5


@dataclass(frozen=True)
class Document:
    """A tab that can be closed by itself. ``key`` stays the same while it is open."""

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
        self._ours: dict[int, dict[tuple[int, ...], str]] = {}
        self._seen: dict[int, set[tuple[int, ...]]] = {}

    def meet(self, window: int, names: frozenset[str]) -> None:
        """See a window for the first time that came with a step speaking of ``names``."""
        self._asked[window] = self._clock()
        there = self._tabs.read(window) or []
        opened = [d for d in there if d.chosen and _is_of(d, names)]
        self._ours[window] = {document.key: document.name for document in opened}
        self._seen[window] = {document.key for document in there}

    def is_to_meet(self, window: int) -> bool:
        """Whether no tabs were seen in it yet, and it is time to ask again."""
        asked = self._asked.get(window, -ASK_AGAIN_S)
        return not self._has_tabs(window) and self._clock() - asked >= ASK_AGAIN_S

    def _has_tabs(self, window: int) -> bool:
        return bool(self._seen.get(window))

    def before(self, window: int) -> None:
        """Before a step in the window: what is new in it, the user opened."""
        if self._has_tabs(window):
            self._seen[window] |= {d.key for d in self._tabs.read(window) or []}

    def after(self, window: int) -> None:
        """After a step in the window: what is new in it, the creature opened."""
        if not self._has_tabs(window):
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
        """Whether there are tabs of the user beside those of the creature."""
        return bool(self._seen.get(window, set()) - set(self._ours.get(window, {})))

    def close(self, window: int, document: Document) -> bool:
        return self._tabs.close(window, document)


def _is_of(document: Document, names: frozenset[str]) -> bool:
    """Whether a tab shows a file or folder of ``names``."""
    shown = document.name.lower()
    return any(name in shown if "." in name else name == shown for name in names)
