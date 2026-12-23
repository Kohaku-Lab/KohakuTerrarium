"""Typed single-turn drivers for agents.

Provides single-turn result and event-stream APIs without consuming output
intended for other sinks. Timed-out turns are interrupted rather than abandoned.
"""

import asyncio
import time
from collections.abc import AsyncIterator
from typing import Any

from kohakuterrarium.errors import AgentNotRunningError, TurnError, TurnTimeoutError
from kohakuterrarium.core.event_inbox import EventEnvelope, TurnOutcome
from kohakuterrarium.core.events import TriggerEvent, create_user_input_event
from kohakuterrarium.core.turn import (
    FollowUpCapture,
    TurnCapture,
    TurnEnded,
    TurnEvent,
    TurnResult,
)
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.work_clock import WorkClock, within

logger = get_logger(__name__)

# Grace period for the interrupted turn to unwind after a timeout.
_INTERRUPT_GRACE_S = 10.0


def _event_correlation(event: TriggerEvent) -> str | None:
    """Pull the delivery/correlation id an ingress adapter put in context."""
    context = getattr(event, "context", None) or {}
    value = context.get("delivery_id") or context.get("correlation_id")
    return value if isinstance(value, str) else None


async def _finish_owned_cleanup(future: asyncio.Future):
    """Join owned cleanup despite repeated caller cancellation."""
    cancelled = False
    while not future.done():
        try:
            await asyncio.shield(future)
        except asyncio.CancelledError:
            cancelled = True
    result = future.result()
    if cancelled:
        raise asyncio.CancelledError
    return result


class AgentTurnMixin:
    """Mixin providing :meth:`run` and :meth:`run_stream`."""

    async def run(
        self,
        content: Any,
        *,
        timeout: float | None = None,
        source: str = "programmatic",
        raise_on_error: bool = True,
    ) -> TurnResult:
        """Drive one full turn and return its :class:`TurnResult`.

        Args:
            content: User input (str or multimodal content parts).
            timeout: Seconds including queue wait, but not the time the
                running turn waits for a person's answer. Expiry withdraws
                this request, interrupting it only if active. ``None`` = no
                limit. Active cleanup may take up to ten additional seconds.
            source: Recorded as the input's source tag.
            raise_on_error: Raise :class:`TurnError` /
                :class:`TurnTimeoutError` on failure (default).  Pass
                ``False`` to always get the result back and branch on
                ``result.status`` yourself.
        """
        capture = TurnCapture()
        result = await self._drive_turn(
            content, capture, timeout=timeout, source=source
        )
        if raise_on_error:
            if result.status == "timeout":
                raise TurnTimeoutError(
                    f"turn exceeded timeout={timeout}s "
                    f"(captured {len(result.text)} chars before interrupt)"
                )
            if result.status == "error":
                raise TurnError(result.error or "turn failed")
        return result

    async def run_stream(
        self,
        content: Any,
        *,
        timeout: float | None = None,
        source: str = "programmatic",
    ) -> AsyncIterator[TurnEvent]:
        """Drive one turn, yielding typed events live.

        Yields :class:`TextChunk` / :class:`Activity` events as they
        happen and a final ``TurnEnded(result)``.  Errors surface as
        ``Activity(kind="processing_error")`` events and in the final
        result. Cancelling iteration or explicitly closing the generator
        withdraws its request and joins owned cleanup. Use ``aclosing`` when
        breaking out early; ordinary iterator breaks do not close generators.
        """
        queue: "asyncio.Queue[TurnEvent]" = asyncio.Queue()
        capture = TurnCapture(queue=queue)

        async def _runner() -> TurnResult:
            return await self._drive_turn(
                content, capture, timeout=timeout, source=source
            )

        task = asyncio.create_task(_runner())
        getter = None
        try:
            while True:
                getter = asyncio.create_task(queue.get())
                done, _pending = await asyncio.wait(
                    {getter, task}, return_when=asyncio.FIRST_COMPLETED
                )
                if getter in done:
                    yield getter.result()
                    continue
                # Turn finished — drain whatever is left, then close.
                getter.cancel()
                while not queue.empty():
                    yield queue.get_nowait()
                yield TurnEnded(task.result())
                return
        finally:
            if getter is not None and not getter.done():
                getter.cancel()
            if not task.done():
                task.cancel()
            owned = [task] if getter is None else [task, getter]
            await _finish_owned_cleanup(asyncio.gather(*owned, return_exceptions=True))

    async def run_event(
        self,
        event: TriggerEvent,
        *,
        timeout: float | None = None,
        raise_on_error: bool = False,
    ) -> TurnResult:
        """Drive one turn from an existing event.

        The result preserves the event's delivery or correlation ID. Events for
        stopped agents are rejected rather than reported as successful, and
        rejection remains a return value even when ``raise_on_error`` is set.
        """
        correlation = _event_correlation(event)
        if not self._running:
            return TurnResult(status="rejected", correlation_id=correlation)
        # Drive events must wait for the processing lock rather than being
        # dropped or folded into the active turn.
        event.context["await_turn"] = True
        capture = TurnCapture()
        result = await self._drive_turn_event(event, capture, timeout=timeout)
        result.correlation_id = correlation
        result.interrupted_by_user = bool(event.context.get("interrupted_by_user"))
        if raise_on_error:
            if result.status == "timeout":
                raise TurnTimeoutError(
                    f"drive turn exceeded timeout={timeout}s "
                    f"(captured {len(result.text)} chars before interrupt)"
                )
            if result.status == "error":
                raise TurnError(result.error or "drive turn failed")
        return result

    async def run_until_settled(
        self,
        content: Any,
        *,
        timeout: float | None = None,
        idle_timeout: float | None = None,
        source: str = "programmatic",
        raise_on_error: bool = True,
    ) -> TurnResult:
        """Drive a turn, then every turn its background work brings back.

        Returns once no background job that reports back is running and no
        event is queued. ``text`` is the last reply that said anything;
        activities and tool calls cover every turn.

        Args:
            timeout: Seconds for the whole run, follow-up turns included.
            idle_timeout: Seconds to wait with nothing but background jobs
                running; a turn in between starts the count again. On expiry
                the result is a ``timeout`` and the jobs are left running.
            source, raise_on_error: As for :meth:`run`.
        """
        t0 = time.monotonic()
        result = await self.run(
            content, timeout=timeout, source=source, raise_on_error=False
        )
        if result.ok:
            result = await self._settle_background(result, t0, timeout, idle_timeout)
            result.duration_s = time.monotonic() - t0
        if raise_on_error:
            if result.status == "timeout":
                raise TurnTimeoutError(result.error or f"exceeded timeout={timeout}s")
            if result.status == "error":
                raise TurnError(result.error or "turn failed")
        return result

    async def _settle_background(
        self,
        first: TurnResult,
        started: float,
        timeout: float | None,
        idle_timeout: float | None,
    ) -> TurnResult:
        """Wait out awaited background jobs and fold their turns into ``first``.

        ``timeout`` counts from ``started``, a ``time.monotonic()`` reading.
        """
        capture = FollowUpCapture()
        deadline = None if timeout is None else started + timeout
        idle_deadline: float | None = None
        seen_turns = 0
        failure: str | None = None
        self.output_router.add_secondary(capture)
        try:
            while self._running:
                self._settle_wake.clear()
                queued = bool(self._event_inbox)
                parked = self._consumer_quiescent.is_set()
                if parked and not queued and not self._awaited_background:
                    break
                if capture.turns != seen_turns or not parked or queued:
                    seen_turns = capture.turns
                    idle_deadline = None
                elif idle_timeout is not None and idle_deadline is None:
                    idle_deadline = time.monotonic() + idle_timeout
                limits = [d for d in (deadline, idle_deadline) if d is not None]
                wait = None if not limits else max(0.0, min(limits) - time.monotonic())
                try:
                    await asyncio.wait_for(self._settle_wake.wait(), wait)
                except asyncio.TimeoutError:
                    if deadline is not None and deadline == min(limits):
                        failure = f"exceeded timeout={timeout}s"
                        await self._interrupt_follow_up_turn()
                    else:
                        jobs = ", ".join(sorted(self._awaited_background))
                        failure = (
                            f"background work still running after "
                            f"{idle_timeout}s idle: {jobs}"
                        )
                    break
        finally:
            self.output_router.remove_secondary(capture)
        return capture.fold_into(first, failure)

    async def _interrupt_follow_up_turn(self) -> None:
        """Interrupt the turn now running, if any, and let it unwind."""
        if self._consumer_quiescent.is_set():
            return
        self._interrupt_active_turn()
        try:
            await asyncio.wait_for(self._consumer_quiescent.wait(), _INTERRUPT_GRACE_S)
        except asyncio.TimeoutError:
            logger.warning("Interrupted follow-up turn is still finishing")

    async def _drive_turn(
        self,
        content: Any,
        capture: TurnCapture,
        *,
        timeout: float | None,
        source: str,
    ) -> TurnResult:
        """Build a ``user_input`` event and drive it through the shared body."""
        event = create_user_input_event(content, source=source)
        # Programmatic runs must wait for their own turn instead of becoming
        # feedback for a concurrent turn.
        event.context["await_turn"] = True
        return await self._drive_turn_event(event, capture, timeout=timeout)

    def _enqueue_awaiting(
        self, event: TriggerEvent, capture: TurnCapture
    ) -> EventEnvelope:
        """Enqueue one owned request, or settle rejected admission immediately."""
        future = asyncio.get_running_loop().create_future()
        env = EventEnvelope(event, future=future, capture=capture)
        if not self._running:
            if event.type == "user_input" and getattr(self, "_strict", True):
                raise AgentNotRunningError(
                    f"Agent {self.config.name!r} is not running — "
                    "start() it before injecting input"
                )
            future.set_result(TurnOutcome(status="rejected", was_primary=False))
        elif getattr(self, "_paused", False):
            future.set_result(TurnOutcome(status="rejected", was_primary=False))
        else:
            self._event_inbox.put(env)
            self._flush_trigger_backlog_stash()
        return env

    async def _withdraw_awaiting(self, env: EventEnvelope) -> None:
        """Withdraw only this request and join its bounded active-turn cleanup."""
        if env.future.done():
            return
        env.withdrawn = True
        self._event_inbox.withdraw(env)
        active = getattr(self, "_active_event_run", None) or []
        if not any(item is env for item in active):
            env.future.set_result(TurnOutcome(status="interrupted", was_primary=False))
            return
        self._interrupt_active_turn()

        async def finish():
            try:
                await asyncio.wait_for(
                    asyncio.shield(env.future), timeout=_INTERRUPT_GRACE_S
                )
            except asyncio.TimeoutError:
                logger.warning("Withdrawn turn is still finishing")

        await _finish_owned_cleanup(asyncio.create_task(finish()))

    async def _drive_turn_event(
        self,
        event: TriggerEvent,
        capture: TurnCapture,
        *,
        timeout: float | None,
    ) -> TurnResult:
        """Submit an event with its capture and build the resulting turn.

        The consumer scopes capture to the actual turn so concurrent submissions
        do not record one another's output.
        """
        t0 = time.monotonic()
        status = "ok"
        outcome: TurnOutcome | None = None
        env = None
        try:
            env = self._enqueue_awaiting(event, capture)
            clock = WorkClock()
            if timeout is None:
                with self._turn_waits.followed():
                    outcome = await asyncio.shield(env.future)
            else:
                try:
                    with self._turn_waits.followed(clock):
                        outcome = await within(
                            asyncio.shield(env.future), timeout, clock=clock
                        )
                except asyncio.TimeoutError:
                    if env.future.done():
                        outcome = env.future.result()
                    else:
                        status = "timeout"
                        await self._withdraw_awaiting(env)
                        if env.future.done():
                            outcome = env.future.result()
        except asyncio.CancelledError:
            if env is not None and not env.withdrawn:
                await self._withdraw_awaiting(env)
            raise
        except AgentNotRunningError:
            # Caller misuse, not a turn failure — keep the type.
            raise
        except Exception as exc:
            status = "error"
            if capture.error is None:
                capture.error = str(exc)

        # Preserve the consumer's terminal status unless this caller timed out
        # or failed independently. Cancellation must not become an empty success.
        if outcome is not None and status == "ok":
            status = outcome.status
        result = capture.build_result(status, duration_s=time.monotonic() - t0)
        result.interrupted_by_user = bool(outcome and outcome.interrupted_by_user)
        return result
