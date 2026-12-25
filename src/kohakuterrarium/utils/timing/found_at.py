"""As of when an answer holds that may have been found before it was asked for.

Lists give what they know when somebody else has just read it, or when a process does not
answer in time. Who gives such an answer calls :func:`found_at`; who has to know reads in
a :func:`reading` block, which sees all that is found inside it, also by tasks and threads
that take its context along.
"""

import math
import time
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar

# The clock of all moments here; fine enough to tell two steps of one beat apart.
moment = time.perf_counter


class Reading:
    """``as_of`` is the moment whose state the reading has for certain."""

    def __init__(self) -> None:
        self.as_of = moment()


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


def found_at(when: float = -math.inf) -> None:
    """What is given now was asked for at ``when``; without it nobody knows when."""
    if (this := _current.get()) is not None:
        this.as_of = min(this.as_of, when)


__all__ = ["Reading", "found_at", "moment", "reading"]
