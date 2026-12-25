"""Typed single-turn drivers for agents.

Provides single-turn result and event-stream APIs without consuming output
intended for other sinks. Timed-out turns are interrupted rather than abandoned.
"""

import asyncio
import math
import time
from collections.abc import AsyncIterator, Awaitable, Callable, Set
from typing import Any

from kohakuterrarium.errors import (
    AgentNotRunningError,
    TurnError,
    TurnTimeoutError,
    WrongLoopError,
)
from kohakuterrarium.core.incoming.inbox import EventEnvelope, TurnOutcome
from kohakuterrarium.core.events import (
    EventType,
    TriggerEvent,
    create_user_input_event,
)
from kohakuterrarium.core.recovery.outage import go_on_event
from kohakuterrarium.core.turn import (
    FollowUpCapture,
    ReplyCapture,
    TurnCapture,
    TurnEnded,
    TurnEvent,
    TurnResult,
)
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.timing.work_clock import WorkClock, within

logger = get_logger(__name__)

# Grace period for the interrupted turn to unwind after a timeout.
_INTERRUPT_GRACE_S = 10.0
# How often a waiting caller is asked whether it has waited enough.
_ASK_EVERY_S = 5.0
# The trigger that has a message answered whose turn was stopped for another request.
STILL_WAITS = "still_waits"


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
        commands: bool = False,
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
            commands: Read text that starts with ``/`` as a slash command, as a
                chat does. One that needs no turn gives an empty result.
        """
        result = await self._take_input(
            content, TurnCapture(), timeout, source, commands
        )
        if raise_on_error:
            if result.status == "timeout":
                raise TurnTimeoutError(
                    f"turn exceeded timeout={timeout}s "
                    f"(captured {len(result.text)} chars before interrupt)"
                    + (f"; {result.error}" if result.error else "")
                )
            if result.status == "error":
                raise TurnError(result.error or "turn failed")
        return result

    async def _take_input(
        self,
        content: Any,
        capture: TurnCapture,
        timeout: float | None,
        source: str,
        commands: bool,
    ) -> TurnResult:
        """Drive the turn ``content`` asks for, or run it as a slash command."""
        if commands:
            content, result = await self._run_command(content, capture, source)
            if result is not None:
                return result
        return await self._drive_turn(content, capture, timeout=timeout, source=source)

    async def _run_command(
        self, content: Any, capture: TurnCapture, source: str
    ) -> tuple[Any, TurnResult | None]:
        """Run a slash command; return what the turn reads, or the result without one."""
        self.output_router.add_secondary(capture)
        try:
            content = await self._prepare_injected_input(content, source)
        finally:
            self.output_router.remove_secondary(capture)
        if content is not None:
            return content, None
        errors = [a.detail for a in capture.activities if a.kind == "command_error"]
        result = capture.build_result("error" if errors else "ok")
        result.error = errors[0] if errors else None
        return None, result

    async def run_stream(
        self,
        content: Any,
        *,
        timeout: float | None = None,
        source: str = "programmatic",
        commands: bool = False,
    ) -> AsyncIterator[TurnEvent]:
        """Drive one turn, yielding typed events live; ``commands`` as for :meth:`run`.

        Yields :class:`TextChunk` / :class:`Activity` events as they
        happen and a final ``TurnEnded(result)``.  Errors surface as
        ``Activity(kind="processing_error")`` events and in the final
        result. Cancelling iteration or explicitly closing the generator
        withdraws its request and joins owned cleanup. Use ``aclosing`` when
        breaking out early; ordinary iterator breaks do not close generators.
        """
        queue: "asyncio.Queue[TurnEvent]" = asyncio.Queue()
        capture = TurnCapture(queue=queue)

        task = asyncio.create_task(
            self._take_input(content, capture, timeout, source, commands)
        )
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
                    + (f"; {result.error}" if result.error else "")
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
        on_wait: Callable[[list[str]], None] | None = None,
        wait_notice_every: float | None = None,
        enough: Callable[[], Awaitable[bool]] | None = None,
        source: str = "programmatic",
        raise_on_error: bool = True,
        commands: bool = False,
    ) -> TurnResult:
        """Drive a turn, then every turn its background work brings back.

        Returns once no background job that reports back is running and no
        event is queued. ``text`` is the last reply that said anything;
        activities and tool calls cover every turn, but those in which the
        creature only answers what a user says meanwhile.

        Args:
            timeout: As for :meth:`run`, follow-up turns included.
            idle_timeout: Seconds to wait with nothing but background jobs
                running, those not counted in which a job waits for its model's
                service; a turn in between starts the count again. On expiry
                the result is a ``timeout`` and the jobs are left running.
            on_wait: Called with a description of each job when only
                background jobs are left running, and when they change.
            wait_notice_every: Seconds after which ``on_wait`` is called again
                for jobs that did not change.
            enough: Asked every few seconds while only background jobs run;
                ``True`` ends the wait and leaves them running.
            source, raise_on_error, commands: As for :meth:`run`.
        """
        started = time.monotonic()
        clock = WorkClock()
        driven = TurnCapture()
        follow_up = FollowUpCapture(driven, self.answers_user_only)
        self.output_router.add_secondary(follow_up)
        try:
            with self._turn_waits.followed(clock):
                result = await self._take_input(
                    content, driven, timeout, source, commands
                )
                if result.ok:
                    failure = await self._wait_until_settled(
                        follow_up,
                        clock,
                        timeout,
                        idle_timeout,
                        on_wait,
                        wait_notice_every,
                        enough,
                    )
                    result = follow_up.fold_into(result, failure)
        finally:
            self.output_router.remove_secondary(follow_up)
        result.duration_s = time.monotonic() - started
        if raise_on_error:
            if result.status == "timeout":
                raise TurnTimeoutError(result.error or f"exceeded timeout={timeout}s")
            if result.status == "error":
                raise TurnError(result.error or "turn failed")
        return result

    def answers_user_only(self) -> bool:
        """Whether the running turn answers a user and no background work."""
        run = getattr(self, "_active_event_run", None) or ()
        kinds = {env.event.type for env in run}
        return EventType.USER_INPUT in kinds and EventType.TOOL_COMPLETE not in kinds

    @property
    def settled(self) -> bool:
        """Whether no turn runs, none is queued and no background job reports back."""
        return self.settled_but_for(frozenset())

    def settled_but_for(self, jobs: Set[str]) -> bool:
        """Whether nothing is left to do or to wait for but background ``jobs``."""
        if not self._running:
            return True
        parked = self._consumer_quiescent.is_set()
        return parked and not self._event_inbox and self._awaited_background <= jobs

    @property
    def awaited_background(self) -> frozenset[str]:
        """The background jobs whose result comes back to the model."""
        return frozenset(self._awaited_background)

    async def wait_until_settled(
        self,
        *,
        on_wait: Callable[[list[str]], None] | None = None,
        wait_notice_every: float | None = None,
        enough: Callable[[], Awaitable[bool]] | None = None,
    ) -> None:
        """Wait out the running turn, what is queued and the background jobs.

        ``on_wait``, ``wait_notice_every`` and ``enough`` are those of :meth:`run_until_settled`.
        """
        over = TurnCapture()
        over.ended = True
        follow_up = FollowUpCapture(over)
        self.output_router.add_secondary(follow_up)
        try:
            await self._wait_until_settled(
                follow_up, WorkClock(), None, None, on_wait, wait_notice_every, enough
            )
        finally:
            self.output_router.remove_secondary(follow_up)

    async def _wait_until_settled(
        self,
        follow_up: FollowUpCapture,
        clock: WorkClock,
        timeout: float | None,
        idle_timeout: float | None,
        on_wait: Callable[[list[str]], None] | None,
        wait_notice_every: float | None,
        enough: Callable[[], Awaitable[bool]] | None,
    ) -> str | None:
        """Wait out awaited background jobs and their turns; return what expired.

        ``timeout`` is compared with ``clock``, which runs since the driven
        turn was submitted.
        """
        seen_turns = 0
        idle, idle_since = WorkClock(), None
        announced: set[str] = set()
        notice_at = math.inf
        with (
            self.outage.waits.pausing(idle),
            clock.on_change(self._settle_wake.set),
            idle.on_change(self._settle_wake.set),
        ):
            while self._running:
                self._settle_wake.clear()
                if self.settled:
                    return None
                queued = bool(self._event_inbox)
                parked = self._consumer_quiescent.is_set()
                if not parked or queued:
                    idle_since = None
                elif idle_since is None or follow_up.turns != seen_turns:
                    idle_since = idle.spent
                seen_turns = follow_up.turns
                if idle_since is not None and enough is not None:
                    if await enough() and self.settled_but_for(self.awaited_background):
                        return None
                if (
                    idle_since is not None
                    and self._awaited_background
                    and (
                        announced != self._awaited_background
                        or time.monotonic() >= notice_at
                    )
                ):
                    announced = set(self._awaited_background)
                    notice_at = time.monotonic() + (wait_notice_every or math.inf)
                    if on_wait is not None:
                        on_wait(self.describe_jobs(announced))
                ask_left = None
                if idle_since is not None and enough is not None:
                    ask_left = _ASK_EVERY_S
                work_left = None
                if timeout is not None and not clock.paused:
                    work_left = timeout - clock.spent
                    if work_left <= 0:
                        await self._interrupt_follow_up_turn()
                        return f"exceeded timeout={timeout}s"
                idle_left = None
                if (
                    idle_timeout is not None
                    and idle_since is not None
                    and not idle.paused
                ):
                    idle_left = idle_since + idle_timeout - idle.spent
                    if idle_left <= 0:
                        jobs = ", ".join(self.describe_jobs(self._awaited_background))
                        return (
                            "background work still running after "
                            f"{idle_timeout:g}s idle: {jobs}"
                        )
                notice_left = None
                if idle_since is not None and notice_at < math.inf:
                    notice_left = max(notice_at - time.monotonic(), 0.0)
                limits = [
                    left
                    for left in (work_left, idle_left, notice_left, ask_left)
                    if left is not None
                ]
                try:
                    await asyncio.wait_for(
                        self._settle_wake.wait(), min(limits, default=None)
                    )
                except asyncio.TimeoutError:
                    continue
        return None

    def _stop_for(self, request: EventEnvelope | None) -> bool:
        """Stop the running turn for ``request``, or for work that followed from one.

        What others said to that turn is answered in the next one. False when the turn
        is all theirs: then it goes on.
        """
        run = self._active_event_run or []
        others = [
            env
            for env in run
            if env is not request
            and not env.withdrawn
            and env.event.type != EventType.TOOL_COMPLETE
        ]
        if run and len(others) == len(run):
            return False
        done = {id(env) for env in run[: self._answered_events]}
        self._event_inbox.put_front(
            [
                self._still_waits(env, request)
                for env in others
                if id(env) not in done and self._running
            ]
        )
        self._interrupt_active_turn()
        return True

    def _still_waits(
        self, env: EventEnvelope, request: EventEnvelope | None
    ) -> EventEnvelope:
        """What has the model answer ``env``, whose turn is stopped for ``request``."""
        asked = self._quote_event(request.event) if request else ""
        gone = f' "{asked}"' if asked else ""
        said = self._quote_event(env.event)
        text = f"[The request{gone} is no longer waited for and was stopped. "
        text += "Do not return to it. Answer what was said meanwhile"
        text += f': "{said}"]' if said else ".]"
        capture = env.capture if isinstance(env.capture, ReplyCapture) else None
        if capture is not None:
            capture.mark_queued()
        event = go_on_event(
            STILL_WAITS, text, "a message that joined a stopped request is answered"
        )
        return EventEnvelope(event, capture=capture)

    async def _interrupt_follow_up_turn(self) -> None:
        """Interrupt the turn now running, if it is of this work, and let it unwind."""
        if self._consumer_quiescent.is_set() or not self._stop_for(None):
            return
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
        loop = asyncio.get_running_loop()
        if self._running and getattr(self, "_loop", loop) is not loop:
            raise WrongLoopError(
                f"Agent {self.config.name!r} runs in another event loop. From another "
                "thread use asyncio.run_coroutine_threadsafe(agent.run(...), loop) with "
                "the loop that started it; asyncio.run() makes a new loop each time"
            )
        future = loop.create_future()
        env = EventEnvelope(event, future=future, capture=capture)
        if not self._running:
            if event.type == "user_input" and getattr(self, "_strict", True):
                raise AgentNotRunningError(
                    f"Agent {self.config.name!r} is not running — "
                    "start() it before injecting input"
                )
            env.resolve("rejected")
        elif getattr(self, "_paused", False):
            env.resolve("rejected")
        else:
            self._put_in_inbox(env)
        return env

    async def _withdraw_awaiting(self, env: EventEnvelope) -> None:
        """Withdraw only this request and join its bounded active-turn cleanup."""
        if env.future.done():
            return
        env.withdrawn = True
        self._event_inbox.withdraw(env)
        active = getattr(self, "_active_event_run", None) or []
        if not any(item is env for item in active):
            env.resolve("interrupted")
            return
        self._stop_for(env)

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
        unanswered = ""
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
                        unanswered = self.output_router.widgets.unanswered()
                        await self._withdraw_awaiting(env)
                        if env.future.done():
                            outcome = env.future.result()
        except asyncio.CancelledError:
            if env is not None and not env.withdrawn:
                await self._withdraw_awaiting(env)
            raise
        except (AgentNotRunningError, WrongLoopError):
            # Caller misuse, not a turn failure — keep the type.
            raise
        except Exception as exc:
            status = "error"
            if capture.error is None:
                capture.error = str(exc)

        if status == "timeout" and unanswered and capture.error is None:
            capture.error = f"the time ran out: {unanswered}"

        # Preserve the consumer's terminal status unless this caller timed out
        # or failed independently. Cancellation must not become an empty success.
        if outcome is not None and status == "ok":
            status = outcome.status
            if event.type == EventType.USER_INPUT:
                capture.end_stopped(outcome.stopped)
        result = capture.build_result(status, duration_s=time.monotonic() - t0)
        result.interrupted_by_user = bool(outcome and outcome.interrupted_by_user)
        return result
