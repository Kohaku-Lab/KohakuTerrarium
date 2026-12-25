"""What people are told while a harness is at work and nothing comes from it."""

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from kohakuterrarium.core.recovery.silence import Request
from kohakuterrarium.llm.stream.signs import Again, Sign


class HostWaitMixin:
    """The request of the harness at the ``SilenceDesk`` of its creature.

    A harness does not name its requests to a model. One is open from the start of a
    turn, and from the end of the last call that runs, until the harness writes or
    calls something. Without ``activity`` its own calls are not known, so nothing is
    told of it.
    """

    creature: Any

    def _init_wait_state(self) -> None:
        self._request: Request | None = None
        # The calls that run now, of the harness and of KT.
        self._running: set[Any] = set()

    def waits(self) -> None:
        """The harness has the word: its model is asked, unless a call still runs."""
        if self._request is not None or self._running or self.turn_end_reason:
            return
        creature = self.creature
        if creature._external_turn_active and self.supports("activity"):
            self._request = creature.silence.asks(creature.llm)

    def _answers(self) -> None:
        """The harness wrote or called something, or its turn is over."""
        request, self._request = self._request, None
        if request is not None:
            request.begun()

    def turn_is_over(self) -> None:
        """Nothing is waited for any more."""
        self._running.clear()
        self._answers()

    def hears(self, sign: Sign | Again) -> None:
        """Take a sign that the harness is at work; one that thinks, or asks again, has
        asked its model."""
        if sign is Sign.THINKS or isinstance(sign, Again):
            self.waits()
        if self._request is not None:
            self._request.sign(sign)

    def _begins(self, call: Any) -> None:
        self._running.add(call)
        self._answers()

    def _ends(self, call: Any) -> None:
        self._running.discard(call)
        self.waits()

    @contextmanager
    def _call_runs(self) -> Iterator[None]:
        """While KT itself works, or asks the user, for the harness."""
        call = object()
        self._begins(call)
        try:
            yield
        finally:
            self._ends(call)
