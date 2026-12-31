"""Messages for a machine that is away, sent in order once it is back."""

import asyncio
from collections import deque
from collections.abc import Awaitable, Callable, Hashable, Mapping
from contextlib import suppress
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from kohakuterrarium.laboratory.delivery.shelf import ShelfLine
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

RETRY_SECONDS = 5.0

Pack = Callable[[Any, Any], Mapping[str, Any]]
# From the data and its number on the shelf to the target and the message.
Unpack = Callable[[Mapping[str, Any], int], tuple[Hashable, Any]]


class Delivery(Enum):
    """How a message fared."""

    ARRIVED = "arrived"
    HELD = "held"
    LOST = "lost"
    WITHDRAWN = "withdrawn"


@dataclass(eq=False)
class _Waiting:
    message: Any
    first_answer: asyncio.Future[Delivery] = field(repr=False)
    number: int | None = None
    on_its_way: bool = False
    # Taken back while on its way: it does not wait for another try.
    unwanted: bool = False
    lost: bool = False


class HeldMessages:
    """One ordered queue per target; a message waits without a time limit.

    ``deliver(target, message)`` tries once: HELD means that the target is away.
    ``give_up(target, message)`` tells the sender of a message that was held and then
    lost; False when it cannot be told yet, to be asked again.

    After :meth:`keep_on` a message is on disk until it arrived, was taken back or its
    sender was told, and the next process goes on with it. ``pack(target, message)``
    makes JSON data of it and ``unpack(data, number)`` reads that again. ``on_change`` is
    called when a message begins to wait or waits no more.
    """

    def __init__(
        self,
        deliver: Callable[[Any, Any], Awaitable[Delivery]],
        give_up: Callable[[Any, Any], Awaitable[bool]],
        *,
        pack: Pack | None = None,
        unpack: Unpack | None = None,
        retry_seconds: float | None = None,
        on_change: Callable[[], None] = lambda: None,
    ) -> None:
        self._deliver = deliver
        self._on_change = on_change
        self._give_up = give_up
        self._pack = pack
        self._unpack = unpack
        self._line: ShelfLine | None = None
        self._retry_seconds = retry_seconds or RETRY_SECONDS
        self._queues: dict[Hashable, deque[_Waiting]] = {}
        self._pumps: dict[Hashable, asyncio.Task] = {}
        self._away: set[Hashable] = set()
        # Targets whose messages go to another one once the first is no longer on its way.
        self._moves: dict[Hashable, Hashable] = {}
        self._soon = asyncio.Event()

    @property
    def retry_seconds(self) -> float:
        """How long a message that waits is left alone between two tries."""
        return self._retry_seconds

    def try_now(self) -> None:
        """Try every message that waits again at once: a target may be back."""
        soon, self._soon = self._soon, asyncio.Event()
        soon.set()

    def keep_on(self, line: ShelfLine) -> None:
        """Keep messages on ``line``, and go on with those there; call it in the loop.

        Called again, it adds those that another process has put there meanwhile.
        """
        self._line = line
        known = {one.number for queue in self._queues.values() for one in queue}
        for one in line.everything():
            if one.number in known:
                continue
            try:
                target, message = self._unpack(one.message, one.number)
            except (AttributeError, KeyError, TypeError, ValueError) as exc:
                logger.warning("a waiting message is not understood", error=repr(exc))
                continue
            self._put(target, message, one.number).set_result(Delivery.HELD)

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

    def everything(self) -> list[tuple[Hashable, Any]]:
        """Every message with its target."""
        return [
            (target, one.message) for target, q in self._queues.items() for one in q
        ]

    def held(self) -> list[tuple[Hashable, Any]]:
        """Every message whose sender was told that it waits, with its target."""
        return [
            (target, one.message)
            for target, queue in self._queues.items()
            for one in queue
            if one.first_answer.done()
        ]

    def withdraw(
        self, target: Hashable, message: Any, *, also_later: bool = False
    ) -> bool:
        """Take back a message that waits; False when it is gone or on its way.

        With ``also_later``, one on its way that does not arrive is taken back then.
        """
        queue = self._queues.get(target, ())
        for waiting in queue:
            if waiting.message is message and waiting.on_its_way:
                waiting.unwanted |= also_later
                return False
            if waiting.message is message:
                queue.remove(waiting)
                self._end(waiting, Delivery.WITHDRAWN)
                return True
        return False

    def move(self, target: Hashable, new: Hashable) -> None:
        """Send what waits for ``target`` to ``new`` from now on."""
        queue = self._queues.get(target)
        if not queue:
            return
        if queue[0].on_its_way:
            self._moves[target] = new
            return
        while queue:
            waiting = queue.popleft()
            before, line = waiting.number, self._line
            if before is not None and line is not None:
                waiting.number = line.put(self._pack(new, waiting.message))
                line.take_off(before)
            self._enqueue(new, waiting)

    def rename(self, now: Callable[[Any], Any]) -> None:
        """Send what waits or is on its way to what ``now`` makes of its target."""
        for target in self.targets():
            goal = self._moves.get(target, target)
            if now(goal) != goal:
                self.move(target, now(goal))

    def put(
        self, target: Hashable, message: Any, number: int | None = None
    ) -> asyncio.Future[Delivery]:
        """Send without waiting for it; the future tells what :meth:`send` returns.

        ``number`` is that of a message which is on the shelf already.
        """
        if number is None and self._line is not None:
            number = self._line.put(self._pack(target, message))
        first_answer = self._put(target, message, number)
        if target in self._away:
            first_answer.set_result(Delivery.HELD)
            self._on_change()
        return first_answer

    def _put(
        self, target: Hashable, message: Any, number: int | None
    ) -> asyncio.Future[Delivery]:
        future = asyncio.get_running_loop().create_future()
        waiting = _Waiting(message, future, number)
        self._enqueue(target, waiting)
        return waiting.first_answer

    def _enqueue(self, target: Hashable, waiting: _Waiting) -> None:
        self._queues.setdefault(target, deque()).append(waiting)
        if target not in self._pumps:
            pump = asyncio.get_running_loop().create_task(self._pump(target))
            self._pumps[target] = pump

    async def _pump(self, target: Hashable) -> None:
        queue = self._queues[target]
        try:
            while queue:
                soon = self._soon
                outcome = await self._try(target, queue[0])
                if outcome is Delivery.HELD and queue[0].unwanted:
                    outcome = Delivery.WITHDRAWN
                if outcome is not Delivery.HELD:
                    self._away.discard(target)
                    self._end(queue.popleft(), outcome)
                    self._move_on(target)
                    continue
                if self._move_on(target):
                    continue
                if target not in self._away:
                    logger.info("target is away, messages wait", target=str(target))
                self._away.add(target)
                if new := [one for one in queue if not one.first_answer.done()]:
                    for waiting in new:
                        _answer(waiting, Delivery.HELD)
                    self._on_change()
                with suppress(asyncio.TimeoutError):
                    await asyncio.wait_for(soon.wait(), self._retry_seconds)
        finally:
            self._away.discard(target)
            self._moves.pop(target, None)
            del self._pumps[target], self._queues[target]

    def _move_on(self, target: Hashable) -> bool:
        """Do a :meth:`move` that had to wait; whether there was one."""
        if target not in self._moves:
            return False
        self.move(target, self._moves.pop(target))
        return True

    async def _try(self, target: Hashable, waiting: _Waiting) -> Delivery:
        """Deliver a message, or tell its sender; HELD when neither is possible yet."""
        try:
            if self._is_gone(waiting):
                return Delivery.WITHDRAWN
            waiting.on_its_way = True
            if not waiting.lost:
                outcome = await self._deliver(target, waiting.message)
                if outcome is not Delivery.LOST or not waiting.first_answer.done():
                    return outcome
                waiting.lost = True
            told = await self._give_up(target, waiting.message)
            return Delivery.LOST if told else Delivery.HELD
        except Exception:
            logger.exception("message not delivered", target=str(target))
            return Delivery.LOST
        finally:
            waiting.on_its_way = False

    def _is_gone(self, waiting: _Waiting) -> bool:
        """Whether another process on the same shelf has seen to a message that waited."""
        return (
            waiting.number is not None
            and self._line is not None
            and waiting.first_answer.done()
            and self._line.is_gone(waiting.number)
        )

    def _end(self, waiting: _Waiting, outcome: Delivery) -> None:
        waited = waiting.first_answer.done()
        _answer(waiting, outcome)
        if waiting.number is not None and self._line is not None:
            self._line.take_off(waiting.number)
        if waited:
            self._on_change()

    def close(self) -> None:
        """Stop; what is not on disk is lost."""
        for queue in self._queues.values():
            for waiting in queue:
                _answer(waiting, Delivery.LOST)
        for pump in list(self._pumps.values()):
            pump.cancel()


def _answer(waiting: _Waiting, outcome: Delivery) -> None:
    if not waiting.first_answer.done():
        waiting.first_answer.set_result(outcome)


__all__ = ["Delivery", "HeldMessages"]
