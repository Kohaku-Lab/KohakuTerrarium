"""Requests that a model service has taken and not begun to answer.

One :class:`SilenceDesk` belongs to each creature. Every request of its own turn
and of its sub-agents is a :class:`Request` there. After :data:`AFTER_S` seconds
without a word or a tool call it is told, one that is asked again at once, and
nothing else happens to it.
"""

import asyncio
from collections.abc import Callable
from datetime import datetime, timezone
from enum import Enum
from functools import cached_property
from typing import Any

from kohakuterrarium.llm.profiles.service_name import service_name
from kohakuterrarium.llm.stream.signs import Again, Sign
from kohakuterrarium.utils.timing.clock import Clock

AFTER_S = 20.0
# How long a sign that the service works holds without another one.
LASTS_S = 30.0


class How(str, Enum):
    """What is known of a service that has not begun to answer."""

    SILENT = "silent"
    WORKS = "works"
    THINKS = "thinks"
    AGAIN = "again"


class Request:
    """One request, from the call of the provider to the first piece of its answer."""

    def __init__(self, desk: "SilenceDesk", llm: Any, job: str) -> None:
        self.job = job
        self._llm = llm
        self._desk = desk
        # When it went out, on the clock of the desk and on the wall; None on its way.
        self._since: float | None = None
        self._at = 0.0
        # The try that a service did not answer led to; the time goes on through it.
        self._again: Again | None = None
        self._first = desk.clock.elapsed(), desk.clock.now()
        self._worked: float | None = None
        self._thinks = False
        self._held = False
        self._over = False
        self._heard = False
        self._go_out()

    @cached_property
    def service(self) -> str:
        return service_name(self._llm)

    def sign(self, sign: Sign | Again) -> None:
        """Take what the provider tells."""
        if self._over:
            return
        if sign in (Sign.WORKS, Sign.THINKS):
            self._is_heard()
        match sign:
            case Again():
                self._again, self._worked, self._thinks = sign, None, False
                self._since, self._at = self._first
            case Sign.SENDING | Sign.SENT if self._again is not None:
                return
            case Sign.SENDING:
                self._since = self._worked = None
                self._thinks = False
            case Sign.SENT:
                self._go_out()
            case Sign.WORKS:
                self._again, self._worked = None, self._desk.clock.elapsed()
            case Sign.THINKS:
                self._again, self._thinks = None, True
        self._desk.look()

    def hold(self, held: bool) -> None:
        """While ``held`` something else is told, a retry for example."""
        if self._held and not held:
            self._go_out()
        self._held = held
        self._desk.look()

    def begun(self) -> None:
        """The answer has begun, or the request has ended."""
        if not self._over:
            self._is_heard()
            self._over = True
            self._desk.leaves(self)

    def _is_heard(self) -> None:
        """The first sign of life of the service to a request of the creature itself."""
        if not self._heard and not self.job and self._since is not None:
            self._heard = True
            self._desk.waited = self._desk.clock.elapsed() - self._since

    def _go_out(self) -> None:
        clock = self._desk.clock
        self._since, self._at = clock.elapsed(), clock.now()
        self._worked, self._thinks, self._again = None, False, None

    def how(self) -> How | None:
        """What is to be told of it now; None before :data:`AFTER_S`."""
        now = self._desk.clock.elapsed()
        if self._again is not None and not self._held:
            return How.AGAIN
        if self._held or self._since is None or now - self._since < AFTER_S:
            return None
        if self._thinks:
            return How.THINKS
        works = self._worked is not None and now - self._worked < LASTS_S
        return How.WORKS if works else How.SILENT

    def next_look(self) -> float | None:
        """When :meth:`how` may be another one without a further sign."""
        if self._held or self._since is None or self._again is not None:
            return None
        now = self._desk.clock.elapsed()
        if now - self._since < AFTER_S:
            return self._since + AFTER_S
        if self._thinks or self._worked is None or now - self._worked >= LASTS_S:
            return None
        return self._worked + LASTS_S

    def told(self, how: How) -> dict[str, Any]:
        since = datetime.fromtimestamp(self._at, timezone.utc).isoformat()
        return {
            "service": self.service,
            "waits_since": since,
            "how": how.value,
            "job": self.job,
            **self._tries(),
        }

    def _tries(self) -> dict[str, int]:
        again = self._again
        return {"try": again.attempt, "of": again.of} if again is not None else {}


class SilenceDesk:
    """The unanswered requests of one creature.

    ``changed`` is called with :meth:`told` whenever that is another.
    """

    def __init__(
        self,
        changed: Callable[[list[dict[str, Any]]], None],
        clock: Callable[[], Clock] = Clock,
    ) -> None:
        self._changed = changed
        self._clock = clock
        self._requests: list[Request] = []
        self._last: list[dict[str, Any]] = []
        # How long the service took to begin its last answer to the creature itself.
        self.waited: float | None = None
        self._watch: asyncio.Task | None = None
        self._watches_until = 0.0
        self._sooner = asyncio.Event()

    @property
    def clock(self) -> Clock:
        return self._clock()

    def asks(self, llm: Any, job: str = "") -> Request:
        """A request to ``llm`` begins, of the creature itself or of a sub-agent's ``job``."""
        request = Request(self, llm, job)
        self._requests.append(request)
        self.look()
        return request

    def leaves(self, request: Request) -> None:
        self._requests.remove(request)
        self.look()

    def told(self) -> list[dict[str, Any]]:
        """Each request that waits for long, for people."""
        return [r.told(how) for r in self._requests if (how := r.how()) is not None]

    def look(self) -> None:
        """Tell what is another now, and look again when time alone can change it."""
        told = self.told()
        if told != self._last:
            self._last = told
            self._changed(told)
        self._look_again()

    def _next(self) -> float | None:
        times = [at for r in self._requests if (at := r.next_look()) is not None]
        return min(times, default=None)

    def _look_again(self) -> None:
        at = self._next()
        if self._watch is None or self._watch.done():
            if at is not None:
                self._watches_until = at
                self._watch = asyncio.create_task(self._watching())
        elif at is None:
            self._watch.cancel()
            self._watch = None
        elif at < self._watches_until:
            self._sooner.set()

    async def _watching(self) -> None:
        while (at := self._next()) is not None:
            self._sooner.clear()
            self._watches_until = at
            clock = self.clock
            await clock.wait(at - clock.elapsed(), self._sooner)
            told = self.told()
            if told != self._last:
                self._last = told
                self._changed(told)


__all__ = ["AFTER_S", "LASTS_S", "How", "Request", "SilenceDesk"]
