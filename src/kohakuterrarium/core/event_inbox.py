"""Unbounded single-consumer ingress queue for agent events.

Queue claims are synchronous and therefore atomic on the event-loop thread.
Enqueueing also wakes the parked consumer, while a pre-park recheck prevents
lost wakeups. Awaited envelopes resolve when their consuming turn ends.
"""

import asyncio
import itertools
import time
from collections import deque
from collections.abc import Callable, Coroutine
from dataclasses import dataclass, field
from typing import Any

from kohakuterrarium.core.events import EventType, TriggerEvent
from kohakuterrarium.core.pending_input import pending_id_of
from kohakuterrarium.llm.message import clean_content


@dataclass
class TurnOutcome:
    """Describe how an awaited envelope participated in its consuming turn."""

    status: str = "ok"
    was_primary: bool = True
    interrupted_by_user: bool = False


@dataclass
class EventEnvelope:
    """Pair a queued event with optional completion and output capture state."""

    event: TriggerEvent
    future: "asyncio.Future | None" = None
    capture: Any = None
    withdrawn: bool = False
    # Opens the next turn by itself, before everything else that waits.
    alone: bool = False
    number: int = field(default_factory=itertools.count(1).__next__)
    queued_at: float = field(default_factory=time.monotonic)

    def __post_init__(self) -> None:
        self.event.content = clean_content(self.event.content)


def keeps_own_turn(event: TriggerEvent) -> bool:
    """Whether the event opens a turn of its own instead of joining another."""
    return not event.stackable or bool((event.context or {}).get("await_turn"))


def sender_key(event: TriggerEvent) -> tuple[str, str]:
    """Identify who sent an event; events of one sender are taken in order."""
    ctx = event.context or {}
    if event.type == EventType.USER_INPUT:
        return ("user", "")
    if event.type.startswith("drive_"):
        return ("drive", str(ctx.get("drive_id") or ""))
    if event.job_id:
        return ("job", event.job_id)
    if sender := ctx.get("source") or ctx.get("sender"):
        return ("creature", str(sender))
    return (event.type, str(ctx.get("trigger_id") or ctx.get("trigger") or ""))


class EventInbox:
    """The single infinite queue drained by the agent's one consumer."""

    def __init__(self) -> None:
        self._dq: deque[EventEnvelope] = deque()
        self._waiter: asyncio.Future | None = None
        self._put_waiter: asyncio.Future | None = None
        # Called after every change of what is queued.
        self.on_change: Callable[[], None] | None = None

    def __bool__(self) -> bool:
        return bool(self._dq)

    def __len__(self) -> int:
        return len(self._dq)

    def empty(self) -> bool:
        return not self._dq

    def envelopes(self) -> tuple[EventEnvelope, ...]:
        """Every queued envelope, oldest first."""
        return tuple(self._dq)

    def _changed(self) -> None:
        if self.on_change is not None:
            self.on_change()

    def put(self, env: EventEnvelope) -> None:
        """Append (never blocks) and wake a parked consumer."""
        self._dq.append(env)
        self._changed()
        self.wake()

    def put_front(self, envs: list[EventEnvelope]) -> None:
        """Return claimed envelopes to the front without changing their order."""
        for env in reversed(envs):
            self._dq.appendleft(env)
        self._changed()
        self.wake()

    def wake(self) -> None:
        """Resolve the consumer's wake latch if it is parked."""
        for waiter in (self._waiter, self._put_waiter):
            if waiter is not None and not waiter.done():
                waiter.set_result(None)

    def drain_all(self) -> list[EventEnvelope]:
        """Atomically claim every queued envelope on the event-loop thread."""
        items = list(self._dq)
        self._dq.clear()
        self._changed()
        return items

    def opens_own_turn(self) -> bool:
        """Whether the oldest event keeps the next turn for itself."""
        if not self._dq:
            return False
        return self._dq[0].alone or keeps_own_turn(self._dq[0].event)

    def send_first(self, pending_id: str) -> bool:
        """Have a waiting message open the next turn alone; the rest keeps its order.

        False when it does not wait, or a rerun does, which goes before it.
        """
        if self.has_event(lambda event: bool((event.context or {}).get("rerun"))):
            return False
        for index, env in enumerate(self._dq):
            if pending_id_of(env.event) == pending_id:
                del self._dq[index]
                env.alone = True
                self._dq.appendleft(env)
                self._changed()
                return True
        return False

    @property
    def goes_alone(self) -> str:
        """The pending id of the message that opens the next turn alone, or ""."""
        if not self._dq or not self._dq[0].alone:
            return ""
        return pending_id_of(self._dq[0].event) or ""

    def claim_run(self) -> list[EventEnvelope]:
        """Claim what the next turn opens with; the rest stays queued.

        That is the oldest envelope alone when it keeps its own turn, otherwise
        everything that can share a turn.
        """
        if self.opens_own_turn():
            run = [self._dq.popleft()]
            self._changed()
            return run
        return self.drain_foldable()

    def drain_foldable(
        self, *, queued_before: float | None = None, after: int = 0
    ) -> list[EventEnvelope]:
        """Claim every envelope that may join a turn, oldest first.

        An event that keeps its own turn stays, and so does everything its
        sender queued after it. A rerun stays with everything behind it, and
        ``queued_before`` leaves what arrived later than that moment, ``after``
        what was made before the envelope of that number.
        """
        taken: list[EventEnvelope] = []
        left: list[EventEnvelope] = []
        held: set[tuple[str, str]] = set()
        closed = False
        for env in self._dq:
            event = env.event
            closed = closed or bool((event.context or {}).get("rerun"))
            if queued_before is not None and env.queued_at > queued_before:
                closed = True
            sender = sender_key(event)
            if keeps_own_turn(event) or env.number < after:
                held.add(sender)
            if closed or sender in held:
                left.append(env)
            else:
                taken.append(env)
        if taken:
            self._dq = deque(left)
            self._changed()
        return taken

    async def wait_nonempty(self) -> None:
        """Park until enqueueing wakes the consumer.

        Rechecking before latch creation closes the race between the caller's
        emptiness check and parking.
        """
        if self._dq:
            return
        loop = asyncio.get_running_loop()
        self._waiter = loop.create_future()
        try:
            await self._waiter
        finally:
            self._waiter = None

    def has_event(self, pred: Callable[[TriggerEvent], bool]) -> bool:
        """Return whether any queued event matches ``pred``."""
        return any(pred(env.event) for env in self._dq)

    def wait_put(self) -> Coroutine[Any, Any, None]:
        """Return a wait for the NEXT enqueue; queued residents do not satisfy it.

        ``wait_nonempty`` observes residency (the consumer's idle park);
        this observes arrival — a mid-turn waiter can react to new events
        without spinning on ones already queued behind the active turn.
        Every enqueue after this call counts, also one before the first await.
        """
        waiter = asyncio.get_running_loop().create_future()
        self._put_waiter = waiter
        return self._until_put(waiter)

    async def _until_put(self, waiter: asyncio.Future) -> None:
        try:
            await waiter
        finally:
            if self._put_waiter is waiter:
                self._put_waiter = None

    def edit(self, pending_id: str, content: Any) -> bool:
        """Rewrite a still-unclaimed event's content by pending id."""
        for env in self._dq:
            if pending_id_of(env.event) == pending_id:
                env.event.content = clean_content(content)
                self._changed()
                return True
        return False

    def cancel(self, pending_id: str) -> bool:
        """Drop a still-queued event by id; resolve its future if any."""
        for idx, env in enumerate(self._dq):
            if pending_id_of(env.event) == pending_id:
                del self._dq[idx]
                self._changed()
                _reject_future(env, status="rejected")
                return True
        return False

    def withdraw(self, target: EventEnvelope) -> None:
        """Remove this envelope by identity if it is still queued."""
        for index, env in enumerate(self._dq):
            if env is target:
                del self._dq[index]
                self._changed()
                return

    def remove_where(self, pred: Callable[[TriggerEvent], bool]) -> list[EventEnvelope]:
        """Remove and return envelopes whose events match ``pred``.

        The caller must resolve futures because removal may represent cancellation,
        interruption, or another domain-specific outcome.
        """
        removed = [env for env in self._dq if pred(env.event)]
        if removed:
            self._dq = deque(env for env in self._dq if not pred(env.event))
            self._changed()
        return removed


def _reject_future(env: EventEnvelope, *, status: str) -> None:
    """Resolve an awaiting envelope's future so its caller never hangs."""
    fut = env.future
    if fut is not None and not fut.done():
        fut.set_result(TurnOutcome(status=status, was_primary=False))
