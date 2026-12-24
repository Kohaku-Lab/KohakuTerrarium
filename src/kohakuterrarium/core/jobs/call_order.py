"""The order of the calls of one answer that change shared files or state."""

import asyncio
import time
from collections.abc import Callable
from dataclasses import dataclass, field

# Seconds of waiting after which a call says that it waits, and for what.
SHOW_AFTER_SECONDS = 1.0


@dataclass(eq=False)
class OrderedCall:
    """A call with a place in the order; ``about`` is its command or file.

    It starts once each call in ``after`` is done or goes on in the background.
    """

    job_id: str
    tool_name: str
    about: str = ""
    asker: str = ""
    after: tuple["OrderedCall", ...] = ()
    # Whether the answer it belongs to is still being worked on.
    current: bool = True
    passed: asyncio.Event = field(default_factory=asyncio.Event)

    def __str__(self) -> str:
        about = f": {self.about}" if self.about else ""
        return f"{self.job_id} ({self.tool_name}{about})"


class CallOrder:
    """Calls wait for the direct ones written before them in the same answer.

    ``on_wait(call, other)`` is called once a wait is worth showing, again when the
    call waits for another one, and with ``None`` when the wait is over.
    """

    def __init__(
        self, on_wait: Callable[[OrderedCall, OrderedCall | None], None]
    ) -> None:
        self._on_wait = on_wait
        # Those that others may have to wait for, and those whose wait is shown.
        self._calls: dict[str, OrderedCall] = {}
        self._waiting: dict[str, OrderedCall] = {}

    def enter(self, call: OrderedCall) -> None:
        """Give ``call`` its place, behind the others of the same answer and asker."""
        call.after = tuple(
            one
            for one in self._calls.values()
            if one.current and one.asker == call.asker
        )
        self._calls[call.job_id] = call

    def begin_answer(self) -> None:
        """The calls from now on belong to another answer: they wait for none before."""
        for call in self._calls.values():
            call.current = False

    def let_go(self, job_id: str) -> None:
        """Nobody waits for this call any more: it is done or in the background."""
        if (call := self._calls.pop(job_id, None)) is not None:
            call.passed.set()

    async def wait(self, call: OrderedCall) -> None:
        """Return once it is the turn of ``call``."""
        shown_at = time.monotonic() + SHOW_AFTER_SECONDS
        try:
            for other in call.after:
                if call.job_id not in self._waiting:
                    left = max(0.0, shown_at - time.monotonic())
                    try:
                        await asyncio.wait_for(other.passed.wait(), left)
                        continue
                    except asyncio.TimeoutError:
                        pass
                if other.passed.is_set():
                    continue
                self._waiting[call.job_id] = other
                self._on_wait(call, other)
                await other.passed.wait()
        finally:
            call.after = ()
            if self._waiting.pop(call.job_id, None) is not None:
                self._on_wait(call, None)

    def waits(self) -> dict[str, OrderedCall]:
        """Each job whose wait is shown, with the call it waits for."""
        return dict(self._waiting)


__all__ = ["CallOrder", "OrderedCall"]
