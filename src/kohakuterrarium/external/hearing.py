"""Whether an agent outside KT hears a message now."""

import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any

#: One request stays open this long at most; the client asks again at once.
WAIT_AT_MOST = 25.0
#: So long after such a request the next one is on its way (seconds).
_ASKS_AGAIN = 3.0
#: Handed something so long ago, it was closed rather than busy (seconds).
_WORKS_AT_MOST = 1800.0


class Listening:
    """One request that waits for messages; ``news`` is set when it brought some."""

    news = False
    #: It lasted as long as one may: the next follows.
    full = False
    #: Nobody is there any more to take an answer.
    gone = False


class Hearing:
    """Counts the requests that wait for messages, and knows since when there is none.

    ``since`` is the last moment it was heard of, where that is known.
    """

    def __init__(
        self, clock: Callable[[], float] = time.time, since: float | None = None
    ) -> None:
        self._clock = clock
        self._open = 0
        self._named: dict[str, Listening] = {}
        self._since = clock() if since is None else since
        self._again = self._works = False

    @contextmanager
    def listening(self, name: str = "", *, stays: bool = False) -> Iterator[Listening]:
        """A request waits; with ``stays`` something listens again after the next turn."""
        self._open += 1
        this = self._named[name] = Listening()
        try:
            yield this
        finally:
            self._open -= 1
            if self._named.get(name) is this:
                del self._named[name]
            # What it looks at by itself while it works changes nothing.
            if stays or not self._works:
                self._since = self._clock()
                self._again = this.full and not this.news
                self._works = stays and this.news

    def hung_up(self, name: str) -> None:
        """The client of the request ``name`` is gone, which has to look at that itself."""
        if (this := self._named.get(name)) is not None:
            this.gone = True

    @property
    def now(self) -> bool:
        """Whether a message reaches it at once."""
        soon = self._again and self._clock() - self._since < _ASKS_AGAIN
        return self._open > 0 or soon

    def facts(self) -> dict[str, Any]:
        """``waiting``; ``deaf_since`` when it does not; ``works`` when it was handed
        something and listens again after that."""
        now = self.now
        return {
            "waiting": now,
            "deaf_since": None if now else self._since,
            "works": self._works
            and not now
            and self._clock() - self._since < _WORKS_AT_MOST,
        }


__all__ = ["WAIT_AT_MOST", "Hearing", "Listening"]
