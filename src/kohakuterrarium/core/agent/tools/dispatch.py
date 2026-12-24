"""Agent tool execution mixin — handles tool dispatch, result collection, and background jobs."""

import asyncio
import time
from dataclasses import dataclass, field, replace
from typing import Any

from kohakuterrarium.core.agent.tools.runtime_tools import (
    AgentRuntimeToolsMixin,
    _make_job_label,
)
from kohakuterrarium.core.agent.tools.metrics import emit_completion_metrics
from kohakuterrarium.core.agent.tools.shown import shown_end
from kohakuterrarium.core.agent.tools.told import put_told, record_told
from kohakuterrarium.core.asyncio_compat import request_cancellation
from kohakuterrarium.core.jobs.backgroundify import BackgroundifyHandle, PromotionResult
from kohakuterrarium.core.controller.controller import Controller
from kohakuterrarium.core.events import TriggerEvent
from kohakuterrarium.core.jobs.job import (
    AGENT_STOPPED,
    USER_STOPPED,
    JobResult,
    JobState,
    JobStatus,
)
from kohakuterrarium.core.tools.dispatch import failed_tool_task, start_tool_task
from kohakuterrarium.core.tools.results import completion_event, ended
from kohakuterrarium.modules.subagent.result import run_facts
from kohakuterrarium.parsing import ToolCallEvent
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# Seconds a stopped tool or sub-agent has to end before its call is answered without it.
STOP_WAIT_S = 5.0
# Seconds that calls of one answer keep their order once a message moved all of them on.
ORDER_AFTER_MESSAGE_S = 60.0
# How often a call that nobody has stopped yet is looked at again.
_LOOK_S = 0.5
# What a call ends with that goes on in spite of its stop.
_GOES_ON = object()


def _is_interactive_user_input(event: Any) -> bool:
    return getattr(event, "type", "") == "user_input" and not (
        getattr(event, "context", None) or {}
    ).get("await_turn")


class AgentToolsMixin(AgentRuntimeToolsMixin):
    """Provide tool execution, result handling, and background job management."""

    async def _start_tool_async(
        self, tool_call: ToolCallEvent, beside: bool = False
    ) -> tuple[str, asyncio.Task, bool]:
        """Start a tool asynchronously and return its ID, task, and wait mode.

        One ``beside`` the turn moves to the background once it has started.
        A call to a tool that the model may not use now is a job that has failed.
        """
        if (refusal := self._call_refusal(tool_call.name)) is not None:
            return failed_tool_task(tool_call.name, refusal)
        self.registry.ask_for(tool_call.name)
        return await start_tool_task(
            self.executor,
            tool_call,
            foreground=not self.config.background_jobs,
            beside=beside,
        )

    async def _wait_handles(
        self,
        handles: dict[str, BackgroundifyHandle],
        handle_order: list[str],
        controller: Controller,
        tool_call_ids: dict[str, str],
        native_mode: bool,
    ) -> tuple[dict[str, Any], bool]:
        """Collect direct results while processing background promotions.

        Interactive user input must not wait out a long direct job: the only
        mid-turn drain runs AFTER this wait, so its arrival promotes the
        remaining handles — the round boundary (and the drain behind it)
        runs now, and each promoted job's real result returns through the
        background-completion fold in a later round. Background
        completions alone keep the natural boundary.
        """
        if not handles:
            return {}, False

        results: dict[str, Any] = {}
        had_promotions = False
        pending = dict(handles)
        waiters = {
            jid: asyncio.create_task(self._outcome_of(jid, handle))
            for jid, handle in pending.items()
        }

        while waiters:
            if self._event_inbox.has_event(_is_interactive_user_input):
                for jid, handle in pending.items():
                    if not handle.promoted and handle.promote():
                        # `git add` still ends before the `git commit` behind it.
                        self.executor.let_go_later(jid, ORDER_AFTER_MESSAGE_S)
                        self._handle_promotion(jid)
            arrival = asyncio.create_task(self._event_inbox.wait_put())
            try:
                try:
                    done, _ = await asyncio.wait(
                        set(waiters.values()) | {arrival},
                        return_when=asyncio.FIRST_COMPLETED,
                    )
                finally:
                    if not arrival.done():
                        arrival.cancel()
                        await asyncio.gather(arrival, return_exceptions=True)
            except asyncio.CancelledError:
                for waiter in waiters.values():
                    waiter.cancel()
                await asyncio.gather(*waiters.values(), return_exceptions=True)
                for jid, handle in pending.items():
                    if handle.promoted:
                        self._handle_promotion(jid)
                        self._direct_job_meta.pop(jid, None)
                if results:
                    put_told(
                        self,
                        controller.conversation,
                        [jid for jid in handle_order if jid in results],
                        results,
                        tool_call_ids,
                        native=native_mode,
                    )
                raise

            finished_job_ids = [jid for jid, task in waiters.items() if task in done]
            for jid in finished_job_ids:
                future = waiters.pop(jid)
                pending.pop(jid, None)
                try:
                    result = future.result()
                except (asyncio.CancelledError, Exception) as exc:
                    result = exc

                if isinstance(result, PromotionResult):
                    self._handle_promotion(jid)
                    self._direct_job_meta.pop(jid, None)
                    had_promotions = True
                elif result is _GOES_ON:
                    results[jid] = self._answer_without(jid, handles[jid].task)
                    self._show_end(jid, results[jid])
                    self._clear_direct_job_tracking(jid)
                else:
                    results[jid] = result
                    self._end_call(jid, result)
                    self._show_end(jid, result)
                    self._clear_direct_job_tracking(jid)

        return results, had_promotions

    async def _outcome_of(self, job_id: str, handle: BackgroundifyHandle) -> Any:
        """What a direct job ends with, or ``_GOES_ON``."""
        waiting = asyncio.create_task(handle.wait())
        try:
            ended = await self._ended_after_stop(
                waiting, self._direct_job_meta.get(job_id, {})
            )
            return waiting.result() if ended else _GOES_ON
        finally:
            waiting.cancel()
            await asyncio.gather(waiting, return_exceptions=True)

    def _answer_without(self, job_id: str, task: asyncio.Task) -> JobResult:
        """The answer to a stopped call that has not ended.

        The job stays a running one. Its store keeps what it still returns.
        """
        logger.warning("Stopped job does not end", job_id=job_id)
        status = self._job_status(job_id)
        if status is not None:
            status.answered = True
        task.add_done_callback(
            lambda _: logger.info(
                "Stopped job has ended",
                job_id=job_id,
                state=status.state.value if status is not None else "",
            )
        )
        return JobResult(
            job_id=job_id,
            error=f"{USER_STOPPED} It has not ended yet and may still run.",
            metadata={"interrupted": True, "final_state": "interrupted"},
        )

    def _handle_promotion(self, job_id: str) -> None:
        """Answer and announce a direct job at the moment it moves to the background."""
        meta = self._direct_job_meta.get(job_id)
        if meta is None or meta.get("background"):
            return
        meta["background"] = True
        if self._should_notify_controller_on_background_complete(job_id):
            self._expect_background_report(job_id)
        tool_name, label = _make_job_label(job_id)
        logger.info("Task promoted to background", job_id=job_id)

        # Native tool-call protocols require a tool result for every call;
        # the promotion ack IS that result, delivered immediately and
        # definitive — the real output arrives later as a separate,
        # unpaired message (the background-dispatch model), so no
        # response slot stays open for a later completion to pair into.
        tool_call_id = meta.get("tool_call_id")
        conversation = self.controller.conversation
        if tool_call_id and conversation.unanswered_tool_call(tool_call_id) is not None:
            waits = self.executor.waits_for_user(job_id)
            state = "not done yet; it is" if waits else "running in background as"
            word = conversation.append(
                "tool",
                f"[{tool_name} {state} job {job_id}. "
                "The result will arrive as a separate message when it ends."
                f"{self.executor.background_note(job_id)}]",
                tool_call_id=tool_call_id,
                name=tool_name,
                metadata={"job_id": job_id, "tool_result_phase": "final"},
            )
            record_told(self, word, running=[job_id])

        if hasattr(self, "plugins") and self.plugins:
            asyncio.create_task(
                self.plugins.notify(
                    "on_task_promoted", job_id=job_id, tool_name=tool_name
                )
            )

        self.output_router.notify_activity(
            "task_promoted",
            f"[{label}] Moved to background",
            metadata={"job_id": job_id},
        )

    def _interrupt_direct_job(self, job_id: str) -> bool:
        """Cancel and finalize a direct job tracked by the current run."""
        meta = self._direct_job_meta.get(job_id)
        handle = self._active_handles.get(job_id)
        if not meta or not handle or handle.promoted:
            return False
        needs_finalizer = meta.get("settlement_owner") == "unclaimed" or getattr(
            self, "_interrupt_requested", False
        )
        if handle.done:
            if needs_finalizer:
                self._start_interrupt_finalizer(job_id)
            return False
        if meta.get("kind") == "subagent":
            self.subagent_manager.request_cancel(job_id)
        else:
            request_cancellation(handle.task)
        self._note_stop_asked(job_id)
        self.executor.let_go_later(job_id, STOP_WAIT_S)
        if needs_finalizer:
            self._start_interrupt_finalizer(job_id)
        return True

    def _release_direct_collectors(self, *, settle_uncollected: bool = False) -> None:
        """Hand cancelled or explicitly abandoned collectors' jobs to finalizers."""
        for job_id, meta in self._direct_job_meta.items():
            if meta.get("settlement_owner") != "collector":
                continue
            meta["settlement_owner"] = "unclaimed"
            handle = self._active_handles.get(job_id)
            if handle is None or handle.promoted:
                continue
            if settle_uncollected or meta.get("cancel_requested"):
                self._start_interrupt_finalizer(job_id)
            else:
                handle.task.add_done_callback(
                    lambda _, jid=job_id, own=meta: self._settle_unclaimed(jid, own)
                )

    def _settle_unclaimed(self, job_id: str, meta: dict[str, Any]) -> None:
        """Give a job that no turn waits for any more its end."""
        handle = self._active_handles.get(job_id)
        if (
            self._direct_job_meta.get(job_id) is meta
            and meta.get("settlement_owner") == "unclaimed"
            and handle is not None
            and not handle.promoted
        ):
            self._start_interrupt_finalizer(job_id)

    def _start_interrupt_finalizer(self, job_id: str) -> None:
        meta = self._direct_job_meta[job_id]
        if meta.get("settlement_owner") == "finalizer":
            return
        meta["settlement_owner"] = "finalizer"
        task = asyncio.create_task(self._settle_interrupted_job(job_id))
        self._interrupt_finalizers.add(task)
        task.add_done_callback(self._finish_interrupt_finalizer)

    def _finish_interrupt_finalizer(self, task: asyncio.Task) -> None:
        self._interrupt_finalizers.discard(task)
        self._interrupt_fence_wakeup.set()

    def _register_direct_job(
        self,
        job_id: str,
        *,
        kind: str,
        name: str,
        tool_call_id: str | None = None,
    ) -> None:
        """Track a direct job so interrupt/cancel can finalize it reliably."""
        self._direct_job_meta[job_id] = {
            "kind": kind,
            "name": name,
            "tool_call_id": tool_call_id,
            "announcement": (
                self.controller.conversation.unanswered_tool_call(tool_call_id)
                if tool_call_id
                else None
            ),
            "background": False,
            "settlement_owner": "collector",
            # Monotonic time avoids wall-clock adjustments corrupting durations.
            "started_at": time.monotonic(),
        }

    def _clear_direct_job_tracking(self, job_id: str) -> None:
        self._active_handles.pop(job_id, None)
        self._direct_job_meta.pop(job_id, None)
        self._bg_controller_notify.pop(job_id, None)
        self._forget_call(job_id)
        if hasattr(self, "_job_spawn_turn"):
            self._job_spawn_turn.pop(job_id, None)
        if hasattr(self, "_cleared_job_ids"):
            self._cleared_job_ids.discard(job_id)

    def _show_end(self, job_id: str, result: Any) -> None:
        """Show and count the end of a call, whichever way it ran.

        ``result`` is what ended it, or the event that brings that.
        """
        end = ended(result)
        name, is_subagent, duration_ms = self._call_facts(job_id)
        if is_subagent and isinstance(result, BaseException):
            known = self.subagent_manager.get_result(job_id)
            end = end._replace(facts=run_facts(known))
        activity, line, said = shown_end(job_id, name, end, is_subagent=is_subagent)
        self.output_router.notify_activity(activity, line, metadata=said)
        emit_completion_metrics(is_subagent, name, end.state, duration_ms)
        if self._termination_checker and not isinstance(result, TriggerEvent):
            self._termination_checker.record_tool_result(result)

    def _call_facts(self, job_id: str) -> tuple[str, bool, float]:
        """The name of a call, whether it is a sub-agent, and how long it took, in ms."""
        if (meta := self._direct_job_meta.get(job_id)) is not None:
            took = time.monotonic() - meta["started_at"]
            return meta["name"], meta["kind"] == "subagent", took * 1000.0
        status = self._job_status(job_id)
        name = _make_job_label(job_id)[0] if status is None else status.type_name
        took = 0.0 if status is None else status.duration
        return name, job_id.startswith("agent_"), took * 1000.0

    def _job_status(self, job_id: str) -> JobStatus | None:
        return self.executor.job_store.get_status(
            job_id
        ) or self.subagent_manager.get_status(job_id)

    async def _settle_interrupted_job(self, job_id: str) -> None:
        """Finalize a stopped job; its call gets an answer even when that fails."""
        meta = self._direct_job_meta.get(job_id)
        try:
            await self._finalize_interrupted_direct_job(job_id)
        except Exception as exc:
            logger.error(
                "Stopped job not settled in full",
                job_id=job_id,
                error=str(exc),
                exc_info=True,
            )
            if meta is not None and self._direct_job_meta.get(job_id) is meta:
                result = JobResult(
                    job_id=job_id, error=USER_STOPPED, metadata={"interrupted": True}
                )
                try:
                    self._tell_result(job_id, meta, result)
                finally:
                    self._clear_direct_job_tracking(job_id)

    async def _ended_after_stop(self, task: asyncio.Task, meta: dict[str, Any]) -> bool:
        """Wait for ``task``; false when it goes on in spite of being stopped."""
        while not task.done():
            asked_at = meta.get("stop_asked_at")
            left = _LOOK_S
            if asked_at is not None:
                left = asked_at + STOP_WAIT_S - time.monotonic()
                if left <= 0:
                    return False
            await asyncio.wait({task}, timeout=left)
        return True

    async def _finalize_interrupted_direct_job(self, job_id: str) -> None:
        """Wait for cancellation to settle, then emit a terminal interrupted event."""
        handle = self._active_handles.get(job_id)
        meta = self._direct_job_meta.get(job_id)
        if not meta:
            return

        result = None
        task = (
            handle.task
            if handle is not None
            else (
                self.subagent_manager.get_task(job_id)
                if meta.get("kind") == "subagent"
                else self.executor.get_task(job_id)
            )
        )
        if task is not None:
            if not await self._ended_after_stop(task, meta):
                result = self._answer_without(job_id, task)
            elif not task.cancelled():
                try:
                    result = task.result()
                except Exception as exc:
                    result = exc

        if (
            self._direct_job_meta.get(job_id) is not meta
            or handle is not None
            and self._active_handles.get(job_id) not in {handle, None}
        ):
            return

        runner = self.subagent_manager if meta["kind"] == "subagent" else self.executor
        if result is None:
            result = runner.get_result(job_id)
        if result is None:
            stopped = AGENT_STOPPED if meta.get("stop_requested") else USER_STOPPED
            result = JobResult(
                job_id=job_id, error=stopped, metadata={"interrupted": True}
            )
            if (store := getattr(runner, "job_store", None)) is not None:
                store.update_status(job_id, state=JobState.CANCELLED, error=stopped)
                store.store_result(result)
        elif ended(result).state == "cancelled":
            # It was not the call that somebody stopped, but the turn around it.
            known = {**result.metadata, "interrupted": True}
            result = replace(result, metadata=known)

        self._end_call(job_id, result)
        self._show_end(job_id, result)
        self._tell_result(job_id, meta, result)
        self._clear_direct_job_tracking(job_id)

    def _tell_result(self, job_id: str, meta: dict[str, Any], result: Any) -> None:
        """Tell the model the result of a call that its turn does not wait for any more.

        A call that has its answer keeps it: the turn may have given it meanwhile.
        """
        conversation = self.controller.conversation
        call_id = meta.get("tool_call_id")
        if call_id:
            open_ = conversation.owes_tool_response(call_id, meta.get("announcement"))
        else:
            open_ = not meta.get("conversation_flushed")
        if open_:
            put_told(
                self,
                conversation,
                [job_id],
                {job_id: result},
                {job_id: call_id},
                native=bool(call_id),
            )

    async def _on_backgroundify_complete(self, job_id: str, result: Any) -> None:
        """Take the result of a call that moved to the background."""
        self._on_bg_complete(completion_event(job_id, result), result)


@dataclass(slots=True)
class _TurnResult:
    """Results from a single LLM turn, used internally by the controller loop."""

    handles: dict[str, BackgroundifyHandle] = field(default_factory=dict)
    handle_order: list[str] = field(default_factory=list)
    text_output: list[str] = field(default_factory=list)
    native_mode: bool = False
    native_tool_call_ids: dict[str, str] = field(default_factory=dict)
    # The error that ended the model request before its answer was whole.
    fault: Exception | None = None
