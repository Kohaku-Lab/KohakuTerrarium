"""How far the conversion of a session to the present format is: one share of the whole,
from the first reading of the old file to the finished new one."""

import time
from collections.abc import Iterator
from contextlib import contextmanager
from functools import partial
from pathlib import Path
from typing import Any, NamedTuple

from kohakuterrarium.session.store.lifecycle.version import (
    FORMAT_VERSION,
    detect_format_version,
)
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.progress import counted_work, report_progress

logger = get_logger(__name__)


class Step(NamedTuple):
    """A part of the conversion, and from where to where in percent of all it goes."""

    phase: str
    begin: int
    end: int


# As long as each took for a session of 4,000 turns.
READING = Step("reading", 0, 25)
COPYING = Step("copying", 25, 28)
EVENTS = Step("migrating", 28, 75)
CONVERSATIONS = Step("migrating", 75, 88)
PACKING = Step("compacting", 88, 100)
PHASES = frozenset({"reading", "copying", "migrating", "compacting"})
_WHOLE = 100


def tell(step: Step, share: float = 0.0) -> None:
    """Tell whoever waits that ``share`` of ``step``, 0 to 1, is over."""
    done = step.begin + (step.end - step.begin) * min(max(share, 0.0), 1.0)
    report_progress(step.phase, int(done), _WHOLE)


def is_old(path: str | Path) -> bool:
    """Whether a session file is converted before it goes on (requires blocking)."""
    try:
        return detect_format_version(path) < FORMAT_VERSION
    except Exception as exc:  # noqa: BLE001 - the resume says what is wrong with it
        logger.debug("Format not known", path=str(path), error=str(exc))
        return False


@contextmanager
def reading_first(path: str | Path) -> Iterator[None]:
    """Tell what the block reads of an old file as the first step of its conversion
    (requires blocking)."""
    if not is_old(path):
        yield
        return
    tell(READING)
    with counted_work(partial(tell, READING)):
        yield


class Standing:
    """What the resume of a session is doing, for all who wait for it.

    While a session is converted, ``done`` of ``total`` only ever grows.
    """

    def __init__(self) -> None:
        self.phase = "starting"
        self.done: int | None = None
        self.total: int | None = None
        self._began: float | None = None
        self._furthest = 0

    def report(self, phase: str, done: int | None, total: int | None) -> None:
        """Take in a report of the resume; callable from any thread."""
        if phase in PHASES:
            if self._began is None:
                self._began = time.monotonic()
            if done and total:
                self._furthest = max(self._furthest, _WHOLE * done // total)
            done, total = self._furthest, _WHOLE
        elif phase == "opening" and self.converts:
            # The new file is opened between two steps, or the old one before the first.
            return
        else:
            # The next session of a team begins anew.
            self._began, self._furthest = None, 0
        self.phase, self.done, self.total = phase, done, total

    @property
    def converts(self) -> bool:
        """Whether the session is being converted now."""
        return self.phase in PHASES

    @property
    def seconds(self) -> int:
        """How long ago the conversion under way began, 0 without one."""
        return 0 if self._began is None else int(time.monotonic() - self._began)

    def told(self) -> dict[str, Any]:
        """The standing as clients see it."""
        said = {"phase": self.phase, "done": self.done, "total": self.total}
        return {**said, "converts": self.converts, "seconds": self.seconds}


__all__ = [
    "CONVERSATIONS",
    "COPYING",
    "EVENTS",
    "PACKING",
    "PHASES",
    "READING",
    "Standing",
    "is_old",
    "reading_first",
    "tell",
]
