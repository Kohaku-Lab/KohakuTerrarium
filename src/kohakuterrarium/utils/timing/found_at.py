"""As of when an answer holds that may have been found before it was asked for.

Lists give what they know when somebody else has just read it, or when a process does not
answer in time. Who gives such an answer calls :func:`found_at`, and who gives something in
place of a file it could not read :func:`refused`; who has to know reads in a
:func:`reading` block, which sees all that is found inside it, also by tasks and threads
that take its context along.
"""

import math
import os
import time
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar

# The clock of all moments here; fine enough to tell two steps of one beat apart.
moment = time.perf_counter

# So long a file that stays refused is asked for as often as the lists are read.
OFTEN_SECONDS = 30.0


class Reading:
    """``as_of`` is the moment whose state the reading has for certain, but for files that
    were refused: from ``again_at`` on it is worth to ask for them again."""

    def __init__(self) -> None:
        self.as_of = moment()
        self.again_at = math.inf


_current: ContextVar[Reading | None] = ContextVar("reading", default=None)


@contextmanager
def reading() -> Iterator[Reading]:
    """What is read in the block; an outer block hears nothing of it."""
    this = Reading()
    token = _current.set(this)
    try:
        yield this
    finally:
        _current.reset(token)


def found_at(when: float = -math.inf, *, again_at: float = math.inf) -> None:
    """What is given now was asked for at ``when``; without it nobody knows when."""
    if (this := _current.get()) is not None:
        this.as_of = min(this.as_of, when)
        this.again_at = min(this.again_at, again_at)


# By path the state of a file that was refused, since when it is, and when it was last.
_refused: dict[str, tuple[tuple[int, int] | None, float, float]] = {}


def refused(path: str | os.PathLike[str]) -> None:
    """What is given now lacks the file or folder at ``path``, which could not be read.

    While it stays as it is, it is asked for ever more seldom. One that nobody was
    refused for a while begins anew.
    """
    key, now = os.fspath(path), moment()
    try:
        stat = os.stat(path)
        state = stat.st_mtime_ns, stat.st_size
    except OSError:
        state = None
    known, since, last = _refused.get(key, (None, now, -math.inf))
    if known != state or now - last > last - since + 2 * OFTEN_SECONDS:
        since = now
    _refused[key] = state, since, now
    found_at(math.inf, again_at=now + max(0.0, now - since - OFTEN_SECONDS))


__all__ = ["OFTEN_SECONDS", "Reading", "found_at", "moment", "reading", "refused"]
