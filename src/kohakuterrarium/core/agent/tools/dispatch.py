"""Agent tool execution mixin — handles tool dispatch, result collection, and background jobs."""

import asyncio
import time
from dataclasses import dataclass, field
from typing import Any

from kohakuterrarium.core.agent.tools.runtime_tools import (
    AgentRuntimeToolsMixin,
    _make_job_label,
)
from kohakuterrarium.core.agent.tools.told import record_told
from kohakuterrarium.core.asyncio_compat import request_cancellation
from kohakuterrarium.core.agent.tools.metrics import (
    emit_completion_metrics as _emit_completion_metrics,
)
from kohakuterrarium.core.jobs.backgroundify import BackgroundifyHandle, PromotionResult
from kohakuterrarium.core.controller.controller import Controller
from kohakuterrarium.core.conversation.elide import TOOL_FEEDBACK_KIND
from kohakuterrarium.core.events import create_tool_complete_event
from kohakuterrarium.core.jobs.job import (
    AGENT_STOPPED,
    FINAL_STATE_LABELS,
    USER_STOPPED,
    JobResult,
    JobState,
    failed_final_state,
)
from kohakuterrarium.core.tools.dispatch import failed_tool_task, start_tool_task
from kohakuterrarium.core.tools.output import render_content_text
from kohakuterrarium.llm.message import content_parts_to_dicts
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


def _was_interrupted(result: Any) -> bool:
    metadata = getattr(result, "metadata", None) or {}
    return bool(getattr(result, "interrupted", False) or metadata.get("interrupted"))


def _is_told_plainly(result: Any) -> bool:
    """Whether the model hears of a tool's ``result`` what its event in the log says."""
    if isinstance(result, asyncio.CancelledError) or _was_interrupted(result):
        return False
    if isinstance(result, Exception) or getattr(result, "error", None):
        return not getattr(result, "cancelled", False)
    return result is None or not hasattr(result, "success") or result.success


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
                        self._handle_promotion(
                            jid, controller, tool_call_ids, native_mode
                        )
                        self._direct_job_meta.pop(jid, None)
                if results:
                    if native_mode:
                        self._add_native_results_to_conversation(
                            controller, handle_order, results, tool_call_ids
                        )
                    else:
                        text = self._format_text_results(handle_order, results)
                        if text:
                            told = [jid for jid in handle_order if jid in results]
                            self._append_text_results(controller, text, told)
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
                    self._handle_promotion(jid, controller, tool_call_ids, native_mode)
                    self._direct_job_meta.pop(jid, None)
                    had_promotions = True
                elif result is _GOES_ON:
                    results[jid] = self._answer_without(jid, handles[jid].task)
                    self._emit_interrupted_activity(jid, results[jid])
                    self._clear_direct_job_tracking(jid)
                else:
                    results[jid] = result
                    self._end_call(jid, result)
                    self._emit_direct_completion_activity(jid, result)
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
        status = self.executor.job_store.get_status(
            job_id
        ) or self.subagent_manager.get_status(job_id)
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

    def _handle_promotion(
        self,
        job_id: str,
        controller: Controller,
        tool_call_ids: dict[str, str],
        native_mode: bool,
    ) -> None:
        """Handle a task that was promoted to background mid-wait."""
        tool_name, label = _make_job_label(job_id)
        logger.info("Task promoted to background", job_id=job_id)

        # Native tool-call protocols require a tool result for every call;
        # the promotion ack IS that result, delivered immediately and
        # definitive — the real output arrives later as a separate,
        # unpaired message (the background-dispatch model), so no
        # response slot stays open for a later completion to pair into.
        tool_call_id = tool_call_ids.get(job_id)
        meta = self._direct_job_meta.get(job_id)
        if (
            native_mode
            and tool_call_id
            and controller.conversation.unanswered_tool_call(tool_call_id) is not None
        ):
            waits = self.executor.waits_for_user(job_id)
            state = "not done yet; it is" if waits else "running in background as"
            word = controller.conversation.append(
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

        if meta is not None:
            meta["background"] = True
            meta["interruptible"] = False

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
            job = self.subagent_manager._jobs.get(job_id)
            if job and hasattr(job, "subagent"):
                job.subagent.cancel()
        self._note_stop_asked(job_id)
        request_cancellation(handle.task)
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
        notify_controller_on_background_complete: bool = True,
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
            "interruptible": True,
            "settlement_owner": "collector",
            "notify_controller_on_background_complete": notify_controller_on_background_complete,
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

    def _emit_interrupted_activity(self, job_id: str, result: Any) -> None:
        """Emit terminal activity for an interrupted direct job."""
        meta = self._direct_job_meta.get(job_id, {})
        kind = meta.get("kind", "tool")
        _, label = _make_job_label(job_id)
        error = getattr(result, "error", None) or USER_STOPPED
        activity = "subagent_error" if kind == "subagent" else "tool_error"
        # User interruption is a terminal outcome and must contribute to metrics.
        started_at = meta.get("started_at")
        duration_ms = (
            (time.monotonic() - started_at) * 1000.0
            if isinstance(started_at, (int, float))
            else 0.0
        )
        metric_name = meta.get("name") or job_id.rsplit("_", 1)[0]
        _emit_completion_metrics(
            kind == "subagent", metric_name, "interrupted", duration_ms
        )
        activity_meta: dict[str, Any] = {
            "job_id": job_id,
            "interrupted": True,
            "cancelled": False,
            "final_state": "interrupted",
            "error": error,
        }
        if kind == "subagent":
            activity_meta["result"] = getattr(result, "output", "") or error
            activity_meta["turns"] = getattr(result, "turns", 0)
            activity_meta["duration"] = getattr(result, "duration", 0)
            activity_meta["total_tokens"] = getattr(result, "total_tokens", 0)
            activity_meta["prompt_tokens"] = getattr(result, "prompt_tokens", 0)
            activity_meta["completion_tokens"] = getattr(result, "completion_tokens", 0)
            activity_meta["cached_tokens"] = getattr(result, "cached_tokens", 0)
            activity_meta.update(getattr(result, "cost", {}))
            activity_meta["tools_used"] = getattr(result, "metadata", {}).get(
                "tools_used", []
            )
        self.output_router.notify_activity(
            activity,
            f"[{label}] INTERRUPTED: {error}",
            metadata=activity_meta,
        )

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
                result = JobResult(job_id=job_id, error=USER_STOPPED)
                try:
                    self._append_interrupted_tool_message(job_id, meta, result)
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

        if result is None:
            kind = meta.get("kind", "tool")
            if kind == "subagent":
                result = self.subagent_manager.get_result(job_id)
            else:
                result = self.executor.get_result(job_id)

        if result is None:
            stop_requested = bool(meta.get("stop_requested"))
            result = JobResult(
                job_id=job_id,
                error=(AGENT_STOPPED if stop_requested else USER_STOPPED),
                metadata={"interrupted": True, "final_state": "interrupted"},
            )
            store = (
                getattr(self.subagent_manager, "job_store", None)
                if kind == "subagent"
                else getattr(self.executor, "job_store", None)
            )
            if store is not None:
                store.update_status(
                    job_id,
                    state=JobState.CANCELLED,
                    error=result.error,
                )
                store.store_result(result)

        if not getattr(result, "cancelled", False) and not getattr(
            result, "metadata", {}
        ).get("interrupted", False):
            self._end_call(job_id, result)
            self._emit_direct_completion_activity(job_id, result)
            if (
                call_id := meta.get("tool_call_id")
            ) and self.controller.conversation.owes_tool_response(
                call_id, meta.get("announcement")
            ):
                self._add_native_results_to_conversation(
                    self.controller,
                    [job_id],
                    {job_id: result},
                    {job_id: meta["tool_call_id"]},
                )
        else:
            self._emit_interrupted_activity(job_id, result)
            self._append_interrupted_tool_message(job_id, meta, result)
        if not meta.get("tool_call_id") and not meta.get("conversation_flushed"):
            text = self._format_text_results([job_id], {job_id: result})
            if text:
                self._append_text_results(self.controller, text, [job_id])
        self._clear_direct_job_tracking(job_id)

    def _append_interrupted_tool_message(
        self, job_id: str, meta: dict[str, Any], result: Any
    ) -> None:
        """Add the tool response required for an interrupted direct job.

        Interrupting ``_processing_task`` can prevent the normal result path from
        pairing the assistant's tool call with a tool response. Providers reject
        that incomplete conversation on the next request.

        Existing responses are preserved because cancellation can race with the
        normal result path.
        """
        controller = getattr(self, "controller", None)
        conversation = getattr(controller, "conversation", None)
        if conversation is None:
            return
        tool_call_id = meta.get("tool_call_id")
        if not tool_call_id or not conversation.owes_tool_response(
            tool_call_id, meta.get("announcement")
        ):
            return
        tool_name = meta.get("name") or _make_job_label(job_id)[0]
        error_text = getattr(result, "error", None) or "User cancelled this job."
        content = f"Interrupted: {error_text}"
        if output := render_content_text(getattr(result, "output", None) or ""):
            content += f"\n{output}"
        message = conversation.append(
            "tool",
            content,
            tool_call_id=tool_call_id,
            name=tool_name,
            metadata={"job_id": job_id, "tool_result_phase": "final"},
        )
        record_told(self, message, jobs=[job_id])

    async def _on_backgroundify_complete(self, job_id: str, result: Any) -> None:
        """Callback when a promoted (backgroundified) task completes.

        Builds a TriggerEvent and reuses the existing ``_on_bg_complete``
        path for activity notification and event processing.
        """
        # ``CancelledError`` is a ``BaseException`` and must precede the generic
        # arm so cancellation is reported as an interrupt rather than an error.
        if isinstance(result, asyncio.CancelledError):
            extra_context: dict[str, Any] = {
                "interrupted": True,
                "final_state": "interrupted",
            }
            event = create_tool_complete_event(
                job_id=job_id,
                content="",
                error=USER_STOPPED,
                **extra_context,
            )
        elif isinstance(result, BaseException):
            extra_context = {}
            event = create_tool_complete_event(
                job_id=job_id, content="", error=str(result), **extra_context
            )
        elif hasattr(result, "output"):
            extra_context = {
                "interrupted": bool(getattr(result, "interrupted", False)),
                "cancelled": bool(getattr(result, "cancelled", False)),
            }
            if extra_context["interrupted"]:
                extra_context["final_state"] = "interrupted"
            elif extra_context["cancelled"]:
                extra_context["final_state"] = "cancelled"
            event = create_tool_complete_event(
                job_id=job_id,
                content=result.output or "",
                exit_code=getattr(result, "exit_code", 0),
                error=result.error if hasattr(result, "error") else None,
                result_metadata=dict(getattr(result, "metadata", {}) or {}),
                **extra_context,
            )
            if hasattr(result, "turns"):
                if event.context is None:
                    event.context = {}
                result_metadata = getattr(result, "metadata", {})
                event.context["subagent_metadata"] = {
                    "tools_used": result_metadata.get("tools_used", []),
                    "subagent": result_metadata.get("subagent", ""),
                    "llm_name": result_metadata.get("llm_name", ""),
                    "model": result_metadata.get("model", ""),
                    "turns": result.turns,
                    "duration": getattr(result, "duration", 0),
                    "total_tokens": getattr(result, "total_tokens", 0),
                    "prompt_tokens": getattr(result, "prompt_tokens", 0),
                    "completion_tokens": getattr(result, "completion_tokens", 0),
                    "cached_tokens": getattr(result, "cached_tokens", 0),
                    **getattr(result, "cost", {}),
                    "interrupted": bool(getattr(result, "interrupted", False)),
                    "cancelled": bool(getattr(result, "cancelled", False)),
                }
        else:
            event = create_tool_complete_event(
                job_id=job_id, content=str(result) if result else ""
            )

        self._on_bg_complete(event)
        self._clear_direct_job_tracking(job_id)

    def _emit_direct_completion_activity(self, job_id: str, result: Any) -> None:
        """Emit terminal activity immediately when a direct job finishes."""
        # Termination checkers need the recent result tail to evaluate stopping.
        checker = getattr(self, "_termination_checker", None)
        if checker is not None and hasattr(checker, "record_tool_result"):
            try:
                checker.record_tool_result(result)
            except Exception:  # pragma: no cover — defensive
                pass
        meta = self._direct_job_meta.get(job_id, {})
        kind = meta.get("kind", "subagent" if job_id.startswith("agent_") else "tool")
        _, label = _make_job_label(job_id)
        is_subagent = kind == "subagent"
        done_activity = "subagent_done" if is_subagent else "tool_done"
        error_activity = "subagent_error" if is_subagent else "tool_error"

        # Missing background metadata still contributes a count with zero duration.
        # Use the registry name because job-ID suffixes would create unbounded labels.
        started_at = meta.get("started_at")
        duration_ms = (
            (time.monotonic() - started_at) * 1000.0
            if isinstance(started_at, (int, float))
            else 0.0
        )
        metric_name = meta.get("name") or job_id.rsplit("_", 1)[0]

        if isinstance(result, (Exception, asyncio.CancelledError)):
            interrupted = isinstance(result, asyncio.CancelledError)
            error_text = USER_STOPPED if interrupted else str(result)
            metadata: dict[str, Any] = {
                "job_id": job_id,
                "interrupted": interrupted,
                "cancelled": False,
                "final_state": "interrupted" if interrupted else "error",
                "error": error_text,
            }
            if is_subagent:
                metadata["result"] = error_text
                existing = self.subagent_manager.get_result(job_id)
                if existing is not None:
                    metadata["turns"] = getattr(existing, "turns", 0)
                    metadata["duration"] = getattr(existing, "duration", 0)
                    metadata["total_tokens"] = getattr(existing, "total_tokens", 0)
                    metadata["prompt_tokens"] = getattr(existing, "prompt_tokens", 0)
                    metadata["completion_tokens"] = getattr(
                        existing, "completion_tokens", 0
                    )
                    metadata["cached_tokens"] = getattr(existing, "cached_tokens", 0)
                    metadata.update(getattr(existing, "cost", {}))
                    metadata["tools_used"] = getattr(existing, "metadata", {}).get(
                        "tools_used", []
                    )
            self.output_router.notify_activity(
                error_activity,
                f"[{label}] {'INTERRUPTED' if interrupted else 'FAILED'}: {error_text}",
                metadata=metadata,
            )
            status = "interrupted" if interrupted else "error"
            _emit_completion_metrics(is_subagent, metric_name, status, duration_ms)
            return

        if result is not None and hasattr(result, "error") and result.error:
            output = render_content_text(result.output or "")
            interrupted = bool(getattr(result, "interrupted", False))
            cancelled = bool(getattr(result, "cancelled", False))
            final_state = failed_final_state(
                interrupted, cancelled, getattr(result, "metadata", None)
            )
            metadata = {
                "job_id": job_id,
                "interrupted": interrupted,
                "cancelled": cancelled,
                "final_state": final_state,
                "error": result.error,
                "result": output,
            }
            if is_subagent:
                metadata["turns"] = getattr(result, "turns", 0)
                metadata["duration"] = getattr(result, "duration", 0)
                metadata["total_tokens"] = getattr(result, "total_tokens", 0)
                metadata["prompt_tokens"] = getattr(result, "prompt_tokens", 0)
                metadata["completion_tokens"] = getattr(result, "completion_tokens", 0)
                metadata["cached_tokens"] = getattr(result, "cached_tokens", 0)
                metadata.update(getattr(result, "cost", {}))
                metadata["tools_used"] = getattr(result, "metadata", {}).get(
                    "tools_used", []
                )
            self.output_router.notify_activity(
                error_activity,
                f"[{label}] {FINAL_STATE_LABELS[final_state]}{result.error}",
                metadata=metadata,
            )
            _emit_completion_metrics(is_subagent, metric_name, final_state, duration_ms)
            return

        output = (
            result.output
            if hasattr(result, "output")
            else str(result) if result else ""
        )
        output = output or ""
        exit_code = getattr(result, "exit_code", 0)
        # ``exit_code=None`` is valid for tools that do not launch a process, so
        # prefer the result's canonical success signal when available.
        succeeded = result.success if hasattr(result, "success") else exit_code == 0
        status = "OK" if succeeded else f"exit={exit_code}"
        preview = (
            result.get_text_output()[:5000]
            if hasattr(result, "get_text_output")
            else str(output)[:5000]
        )
        metadata = {
            "job_id": job_id,
            # Full output for the session event log (recoverable via search_history);
            # preview stays for UI rendering.
            "output": output,
            "output_preview": preview,
            "exit_code": exit_code,
        }
        if not is_subagent and isinstance(output, list):
            metadata["result"] = content_parts_to_dicts(output)
        if not succeeded:
            metadata["error"] = f"Tool exited with code {exit_code}"
            metadata["final_state"] = "error"
        if is_subagent:
            result_metadata = getattr(result, "metadata", {})
            metadata["result"] = preview
            metadata["subagent"] = result_metadata.get("subagent", metric_name)
            metadata["llm_name"] = result_metadata.get("llm_name", "")
            metadata["model"] = result_metadata.get("model", "")
            metadata["turns"] = getattr(result, "turns", 0)
            metadata["duration"] = getattr(result, "duration", 0)
            metadata["total_tokens"] = getattr(result, "total_tokens", 0)
            metadata["prompt_tokens"] = getattr(result, "prompt_tokens", 0)
            metadata["completion_tokens"] = getattr(result, "completion_tokens", 0)
            metadata["cached_tokens"] = getattr(result, "cached_tokens", 0)
            metadata.update(getattr(result, "cost", {}))
            metadata["tools_used"] = getattr(result, "metadata", {}).get(
                "tools_used", []
            )
        # Preserve preview metadata so event consumers can render modified files.
        tool_metadata = getattr(result, "metadata", None) or {}
        canvas_preview = tool_metadata.get("canvas_preview")
        if canvas_preview:
            metadata["canvas_preview"] = canvas_preview
        # A call that failed in part has changed its file as well.
        if change := tool_metadata.get("change"):
            metadata["change"] = change
        session_metadata = tool_metadata.get("session_metadata")
        if isinstance(session_metadata, dict):
            metadata["tool_metadata"] = dict(session_metadata)
        self.output_router.notify_activity(
            done_activity if succeeded else error_activity,
            f"[{label}] {status}",
            metadata=metadata,
        )
        _emit_completion_metrics(
            is_subagent,
            metric_name,
            "ok" if succeeded else "error",
            duration_ms,
        )

    def _add_native_results_to_conversation(
        self,
        controller: Controller,
        handle_order: list[str],
        results: dict[str, Any],
        tool_call_ids: dict[str, str],
    ) -> None:
        """Add completed results as role='tool' messages (native mode)."""
        for job_id in handle_order:
            if job_id not in results:
                continue  # Promoted jobs already have a protocol placeholder.

            result = results[job_id]
            tool_name, _ = _make_job_label(job_id)
            tool_call_id = tool_call_ids.get(job_id, job_id)

            if isinstance(result, (Exception, asyncio.CancelledError)):
                interrupted = isinstance(result, asyncio.CancelledError)
                error_text = USER_STOPPED if interrupted else str(result)
                prefix = "Interrupted" if interrupted else "Error"
                content = f"{prefix}: {error_text}"
            elif result is not None and hasattr(result, "error") and result.error:
                output = render_content_text(result.output or "")
                interrupted = _was_interrupted(result)
                cancelled = bool(getattr(result, "cancelled", False))
                prefix = (
                    "Interrupted"
                    if interrupted
                    else "Cancelled" if cancelled else "Error"
                )
                content = f"{prefix}: {result.error}"
                if output:
                    content += f"\n{output}"
            elif result is not None:
                content = result.output if hasattr(result, "output") else str(result)
                content = content or ""
            else:
                content = ""

            message = controller.conversation.append(
                "tool",
                content,
                tool_call_id=tool_call_id,
                name=tool_name,
                metadata={"job_id": job_id, "tool_result_phase": "final"},
            )
            if job_id.startswith("agent_") or not _is_told_plainly(result):
                record_told(self, message, jobs=[job_id])

    def _append_text_results(
        self, controller: Controller, text: str, jobs: list[str]
    ) -> None:
        """Add the results of ``jobs`` as one user message (non-native mode)."""
        message = controller.conversation.append(
            "user",
            text,
            metadata={
                "origin_known": False,
                "kind": TOOL_FEEDBACK_KIND,
                "job_ids": jobs,
                "tool_result_phase": "final",
            },
        )
        record_told(self, message, jobs=jobs)

    def _format_text_results(
        self,
        handle_order: list[str],
        results: dict[str, Any],
    ) -> str:
        """Format completed results as text feedback (non-native mode)."""
        result_strs: list[str] = []
        for job_id in handle_order:
            if job_id not in results:
                continue

            result = results[job_id]

            if isinstance(result, (Exception, asyncio.CancelledError)):
                interrupted = isinstance(result, asyncio.CancelledError)
                error_text = USER_STOPPED if interrupted else str(result)
                result_strs.append(
                    f"## {job_id} - {'INTERRUPTED' if interrupted else 'FAILED'}\n{error_text}"
                )
            elif result is not None:
                output = render_content_text(
                    result.output if hasattr(result, "output") else str(result)
                )
                error = getattr(result, "error", None)
                if error:
                    interrupted = _was_interrupted(result)
                    cancelled = bool(getattr(result, "cancelled", False))
                    state = (
                        "INTERRUPTED"
                        if interrupted
                        else "CANCELLED" if cancelled else "ERROR"
                    )
                    result_strs.append(f"## {job_id} - {state}\n{error}\n{output}")
                else:
                    exit_code = getattr(result, "exit_code", 0)
                    status = "OK" if exit_code == 0 else f"exit={exit_code}"
                    result_strs.append(f"## {job_id} - {status}\n{output}")

        return "\n\n".join(result_strs) if result_strs else ""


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
