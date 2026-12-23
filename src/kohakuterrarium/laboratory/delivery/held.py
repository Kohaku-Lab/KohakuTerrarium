"""Messages for a machine that is away, sent in order once it is back."""

import asyncio
import time
from collections import deque
from collections.abc import Awaitable, Callable, Hashable
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

HOLD_SECONDS = 3600.0
RETRY_SECONDS = 5.0


class Delivery(Enum):
    """How a message fared."""

    ARRIVED = "arrived"
    HELD = "held"
    LOST = "lost"
    WITHDRAWN = "withdrawn"


@dataclass(eq=False)
class _Waiting:
    message: Any
    until: float
    first_answer: asyncio.Future[Delivery] = field(repr=False)
    on_its_way: bool = False


class HeldMessages:
    """One ordered queue per target.

    ``deliver(target, message)`` tries once: HELD means that the target is away.
    ``give_up(target, message)`` gets each message that was held and then lost,
    by an answer or because ``hold_seconds`` passed (``inf`` waits without a limit).
    """

    def __init__(
        self,
        deliver: Callable[[Hashable, Any], Awaitable[Delivery]],
        give_up: Callable[[Hashable, Any], None],
        *,
        hold_seconds: float | None = None,
        retry_seconds: float | None = None,
    ) -> None:
        self._deliver = deliver
        self._give_up = give_up
        self._hold_seconds = hold_seconds or HOLD_SECONDS
        self._retry_seconds = retry_seconds or RETRY_SECONDS
        self._queues: dict[Hashable, deque[_Waiting]] = {}
        self._pumps: dict[Hashable, asyncio.Task] = {}
        self._away: set[Hashable] = set()

    async def send(self, target: Hashable, message: Any) -> Delivery:
        """Send a message behind those before it; returns once it arrived or waits."""
        return await self.put(target, message)

    def has_waiting(self, target: Hashable) -> bool:
        """Whether messages for a target are on their way or wait."""
        return target in self._queues

    def targets(self) -> list[Hashable]:
        """The targets that messages are on their way to or wait for."""
        return list(self._queues)

    def waiting(self, target: Hashable) -> list[Any]:
        """The messages for a target in order."""
        return [one.message for one in self._queues.get(target, ())]

    def withdraw(self, target: Hashable, message: Any) -> bool:
        """Take back a message that waits; False when it is gone or on its way."""
        queue = self._queues.get(target, ())
        for waiting in queue:
            if waiting.message is message and not waiting.on_its_way:
                queue.remove(waiting)
                _answer(waiting, Delivery.WITHDRAWN)
                return True
        return False

    def put(self, target: Hashable, message: Any) -> asyncio.Future[Delivery]:
        """Send without waiting for it; the future tells what :meth:`send` returns."""
        loop = asyncio.get_running_loop()
        waiting = _Waiting(
            message, time.monotonic() + self._hold_seconds, loop.create_future()
        )
        self._queues.setdefault(target, deque()).append(waiting)
        if target in self._away:
            waiting.first_answer.set_result(Delivery.HELD)
        if target not in self._pumps:
            self._pumps[target] = loop.create_task(self._pump(target))
        return waiting.first_answer

    async def _pump(self, target: Hashable) -> None:
        queue = self._queues[target]
        try:
            while queue:
                first = queue[0]
                first.on_its_way = True
                outcome = await self._try(target, first.message)
                first.on_its_way = False
                if outcome is not Delivery.HELD:
                    self._away.discard(target)
                    self._settle(target, queue.popleft(), outcome)
                    continue
                if target not in self._away:
                    logger.info("target is away, messages wait", target=str(target))
                self._away.add(target)
                for waiting in queue:
                    _answer(waiting, Delivery.HELD)
                await asyncio.sleep(self._retry_seconds)
                while queue and queue[0].until <= time.monotonic():
                    self._settle(target, queue.popleft(), Delivery.LOST)
        finally:
            self._away.discard(target)
            del self._pumps[target], self._queues[target]

    async def _try(self, target: Hashable, message: Any) -> Delivery:
        try:
            return await self._deliver(target, message)
        except Exception:
            logger.exception("message not delivered", target=str(target))
            return Delivery.LOST

    def _settle(self, target: Hashable, waiting: _Waiting, outcome: Delivery) -> None:
        was_held = waiting.first_answer.done()
        _answer(waiting, outcome)
        if was_held and outcome is Delivery.LOST:
            self._give_up(target, waiting.message)

    def close(self) -> None:
        """Stop; what still waits is lost."""
        for queue in self._queues.values():
            for waiting in queue:
                _answer(waiting, Delivery.LOST)
        for pump in list(self._pumps.values()):
            pump.cancel()


def _answer(waiting: _Waiting, outcome: Delivery) -> None:
    if not waiting.first_answer.done():
        waiting.first_answer.set_result(outcome)


__all__ = ["Delivery", "HeldMessages"]
