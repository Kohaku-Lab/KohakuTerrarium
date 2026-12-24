import time
from typing import Any

from kohakuterrarium.core.jobs.backgroundify import BackgroundifyHandle
from kohakuterrarium.core.controller.controller import Controller
from kohakuterrarium.core.event_inbox import EventEnvelope
from kohakuterrarium.core.events import TriggerEvent
from kohakuterrarium.core.pending_input import stamp_pending_id
from kohakuterrarium.core.jobs.job import FINAL_STATE_LABELS, failed_final_state
from kohakuterrarium.core.jobs.label import make_job_label
from kohakuterrarium.core.token_ledger import ledger_for
from kohakuterrarium.core.asyncio_compat import request_cancellation
from kohakuterrarium.core.tools.output import render_content_text
from kohakuterrarium.llm.cost import add_cost, cost_fields
from kohakuterrarium.llm.message import content_parts_to_dicts
from kohakuterrarium.llm.usage import take_lost_usage
from kohakuterrarium.parsing import (
    CommandResultEvent,
    SubAgentCallEvent,
    ToolCallEvent,
)
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


_make_job_label = make_job_label


def _kept_change(result_metadata: Any) -> dict[str, Any]:
    """The lines a tool changed in a file, also when it failed in part."""
    change = isinstance(result_metadata, dict) and result_metadata.get("change")
    return {"change": change} if change else {}


class AgentRuntimeToolsMixin:
    def _should_notify_controller_on_background_complete(self, job_id: str) -> bool:
        meta = self._direct_job_meta.get(job_id)
        if meta and "notify_controller_on_background_complete" in meta:
            return bool(meta["notify_controller_on_background_complete"])
        return bool(self._bg_controller_notify.get(job_id, True))

    def _end_quietly(self, job_id: str) -> None:
        """Keep the end of a background job that the creature stops out of its turns."""
        if job_id in self._bg_controller_notify:
            self._bg_controller_notify[job_id] = False
        if meta := self._direct_job_meta.get(job_id):
            meta["notify_controller_on_background_complete"] = False
        self._turn_dispatched_bg.discard(job_id)

    def _notify_command_result(self, parse_event: CommandResultEvent) -> None:
        """Route command results to activity log (not user-facing output)."""
        activity = "command_error" if parse_event.error else "command_done"
        detail = (
            f"[{parse_event.command}] {parse_event.error}"
            if parse_event.error
            else f"[{parse_event.command}] OK"
        )
        self.output_router.notify_activity(activity, detail)

    def _notify_tool_start(
        self,
        parse_event: ToolCallEvent,
        job_id: str,
        is_direct: bool,
        *,
        tool_call_id: str | None = None,
    ) -> None:
        """Notify output of a tool start with a human-readable preview."""
        _, label = _make_job_label(job_id)
        full_args, arg_parts = {}, []
        for k, v in (parse_event.args or {}).items():
            if k.startswith("_"):
                continue
            full_args[k] = v
            arg_parts.append(f"{k}={str(v)[:40]}")
        bg_tag = " (bg)" if not is_direct else ""
        metadata = {
            "job_id": job_id,
            "tool_name": parse_event.name,
            "args": full_args,
            "background": not is_direct,
        }
        if tool_call_id:
            metadata.update(
                tool_call_id=tool_call_id, tool_call_arguments=parse_event.raw
            )
        self.output_router.notify_activity(
            "tool_start",
            f"[{label}]{bg_tag} {' '.join(arg_parts)[:80]}",
            metadata=metadata,
        )

    def _emit_token_usage(self, controller: Controller) -> None:
        """Emit and accumulate usage from the last LLM turn."""
        self._count_usage(getattr(controller, "_last_usage", {}))

    def _emit_lost_usage(self, controller: Controller) -> None:
        """Count what requests that were stopped, broke off or gave nothing used."""
        for usage in take_lost_usage(getattr(controller, "llm", None)):
            self._count_usage(usage)

    def _count_usage(self, usage: dict[str, Any]) -> None:
        """Emit and accumulate the usage of one request.

        The frame carries the per-call usage and cost plus the agent's running
        ``totals`` and ``context_tokens``. The accumulated usage supports one
        turn-level event; provider cache counts are emitted separately.
        """
        if not usage:
            return
        if getattr(self, "_termination_checker", None):
            self._termination_checker.count_tokens(usage)
        ledger = ledger_for(self)
        cost = ledger.add(usage, getattr(self, "llm", None))
        self.output_router.notify_activity(
            "token_usage",
            f"tokens: {usage.get('prompt_tokens', 0)} in, "
            f"{usage.get('completion_tokens', 0)} out",
            metadata={
                **usage,
                **cost,
                "totals": ledger.totals(),
                "context_tokens": ledger.context_tokens,
            },
        )
        accum = getattr(self, "_turn_usage_accum", None)
        if isinstance(accum, dict):
            for k in (
                "prompt_tokens",
                "completion_tokens",
                "cached_tokens",
                "total_tokens",
            ):
                accum[k] = accum.get(k, 0) + int(usage.get(k, 0) or 0)
            if usage.get("reasoning_tokens") is not None:
                accum["reasoning_tokens"] = accum.get("reasoning_tokens", 0) + int(
                    usage["reasoning_tokens"]
                )
            add_cost(accum, cost)

        cache_write = int(
            usage.get("cache_write_tokens", 0)
            or usage.get("cache_creation_input_tokens", 0)
            or 0
        )
        cache_read = int(
            usage.get("cached_tokens", 0)
            or usage.get("cache_read_input_tokens", 0)
            or 0
        )
        if cache_write or cache_read:
            prompt = int(usage.get("prompt_tokens", 0) or 0)
            ratio = (cache_read / prompt) if prompt else 0.0
            self.output_router.notify_activity(
                "cache_stats",
                f"cache: r={cache_read} w={cache_write}",
                metadata={
                    "agent": getattr(self.config, "name", ""),
                    "cache_write": cache_write,
                    "cache_read": cache_read,
                    "cache_hit_ratio": ratio,
                },
            )

    def _note_stop_asked(self, job_id: str) -> None:
        """Remember when a direct job was first asked to stop."""
        meta = getattr(self, "_direct_job_meta", {}).get(job_id)
        if meta is not None:
            meta["cancel_requested"] = True
            meta.setdefault("stop_asked_at", time.monotonic())

    def _cancel_handles(self, handles: dict[str, BackgroundifyHandle]) -> None:
        """Cancel all non-promoted handles (on interrupt)."""
        for job_id, handle in handles.items():
            if handle.promoted:
                logger.debug("Skipping promoted handle", job_id=job_id)
                continue
            if not handle.done:
                self._note_stop_asked(job_id)
                request_cancellation(handle.task)
                logger.debug("Cancelled direct handle", job_id=job_id)

    def _reset_output_state(self) -> None:
        """Reset output router and default output for a new iteration."""
        self.output_router.reset()
        if hasattr(self.output_router.default_output, "reset"):
            self.output_router.default_output.reset()

    async def _flush_output(self) -> None:
        """Flush buffered output and reset default output."""
        await self.output_router.flush()
        if hasattr(self.output_router.default_output, "reset"):
            self.output_router.default_output.reset()

    async def _start_subagent_async(self, event: SubAgentCallEvent) -> tuple[str, bool]:
        """Start a sub-agent and report whether the turn goes on without it.

        One that cannot start, or is hidden now, is a failed job the turn waits for.
        """
        if (refusal := self._call_refusal(event.name)) is not None:
            return self.subagent_manager.fail_start(event.name, refusal), False
        logger.info(
            "Starting sub-agent",
            subagent_type=event.name,
            task=event.args.get("task", "")[:50],
        )
        try:
            return await self.subagent_manager.spawn_from_event(event)
        except Exception as e:
            logger.error(
                "Sub-agent could not start", subagent_name=event.name, error=str(e)
            )
            error = str(e) or type(e).__name__
            return self.subagent_manager.fail_start(event.name, error), False

    def _record_job_spawn_turn(self, job_id: str, task: Any = None) -> None:
        """Record the spawn turn only while the job is actually tracked.

        A job that completed inside ``_start_tool_async`` /
        ``_start_subagent_async`` returns a done task: its entry would
        otherwise be written after the completion callback popped it,
        leaking a spawn-turn entry nothing will ever clean up."""
        if not hasattr(self, "_job_spawn_turn"):
            return
        startup = getattr(self, "_startup_output", None)
        if startup is not None:
            startup.job_started(job_id)
        executor = getattr(self, "executor", None)
        manager = getattr(self, "subagent_manager", None)
        tracked = (
            (executor is not None and job_id in getattr(executor, "_tasks", {}))
            or (manager is not None and job_id in getattr(manager, "_tasks", {}))
            or (task is not None and not task.done())
            or job_id in getattr(self, "_active_handles", {})
        )
        if tracked:
            self._job_spawn_turn[job_id] = getattr(self, "_turn_index", None)
        else:
            self._job_spawn_turn.pop(job_id, None)

    def _on_bg_complete(self, event: TriggerEvent) -> None:
        """Handle background tool/sub-agent completion."""
        job_id = getattr(event, "job_id", "")
        cleared = job_id in getattr(self, "_cleared_job_ids", set())
        if not self._running and not cleared:
            return
        self._end_call(job_id, event)
        is_subagent = job_id.startswith("agent_")
        context = event.context or {}
        error = context.get("error")
        exit_code = context.get("exit_code")
        try:
            failed_exit = exit_code is not None and int(exit_code) != 0
        except (TypeError, ValueError):
            failed_exit = False
        if failed_exit and not error:
            error = f"Tool exited with code {exit_code}"
        content = render_content_text(event.content)
        structured_result = (
            content_parts_to_dicts(event.content)
            if isinstance(event.content, list)
            else content
        )
        _, label = _make_job_label(job_id)
        activity_done, activity_error = (
            ("subagent_done", "subagent_error")
            if is_subagent
            else ("tool_done", "tool_error")
        )
        sa_meta = event.context.get("subagent_metadata", {}) if event.context else {}
        tools_used = sa_meta.get("tools_used", [])

        if error:
            interrupted = (
                bool(event.context.get("interrupted")) if event.context else False
            )
            cancelled = bool(event.context.get("cancelled")) if event.context else False
            final_state = failed_final_state(
                interrupted, cancelled, context.get("result_metadata")
            )
            self.output_router.notify_activity(
                activity_error,
                f"[{label}] {FINAL_STATE_LABELS[final_state]}{error}",
                metadata={
                    "job_id": job_id,
                    "subagent": sa_meta.get("subagent", ""),
                    "llm_name": sa_meta.get("llm_name", ""),
                    "model": sa_meta.get("model", ""),
                    "error": error,
                    "exit_code": exit_code,
                    "interrupted": interrupted,
                    "cancelled": cancelled,
                    "final_state": final_state,
                    "result": content if is_subagent else structured_result,
                    **_kept_change(context.get("result_metadata")),
                    "tools_used": tools_used,
                    "turns": sa_meta.get("turns", 0),
                    "duration": sa_meta.get("duration", 0),
                    "total_tokens": sa_meta.get("total_tokens", 0),
                    "prompt_tokens": sa_meta.get("prompt_tokens", 0),
                    "completion_tokens": sa_meta.get("completion_tokens", 0),
                    "cached_tokens": sa_meta.get("cached_tokens", 0),
                    **cost_fields(sa_meta),
                },
            )
        elif is_subagent:
            tools_summary = ", ".join(tools_used[:10]) if tools_used else "none"
            self.output_router.notify_activity(
                activity_done,
                f"[{label}] tools: {tools_summary}",
                metadata={
                    "job_id": job_id,
                    "subagent": sa_meta.get("subagent", ""),
                    "llm_name": sa_meta.get("llm_name", ""),
                    "model": sa_meta.get("model", ""),
                    "tools_used": tools_used,
                    "result": content,
                    "turns": sa_meta.get("turns", 0),
                    "duration": sa_meta.get("duration", 0),
                    "total_tokens": sa_meta.get("total_tokens", 0),
                    "prompt_tokens": sa_meta.get("prompt_tokens", 0),
                    "completion_tokens": sa_meta.get("completion_tokens", 0),
                    "cached_tokens": sa_meta.get("cached_tokens", 0),
                    **cost_fields(sa_meta),
                },
            )
        else:
            result_metadata = context.get("result_metadata", {})
            metadata = {
                "job_id": job_id,
                "result": structured_result,
                "output": event.content,
                "output_preview": content[:5000],
                "exit_code": exit_code,
                **_kept_change(result_metadata),
            }
            if isinstance(result_metadata, dict):
                canvas_preview = result_metadata.get("canvas_preview")
                if canvas_preview:
                    metadata["canvas_preview"] = canvas_preview
                session_metadata = result_metadata.get("session_metadata")
                if isinstance(session_metadata, dict):
                    metadata["tool_metadata"] = dict(session_metadata)
            self.output_router.notify_activity(
                activity_done,
                f"[{label}] DONE",
                metadata=metadata,
            )

        logger.info("Background job completed", job_id=job_id)
        # Stamp the spawn turn BEFORE the tracking pops: a notification
        # queued after its job finished (and after the spawn entry is gone)
        # must still carry the turn it belongs to so a clear flow sweeping
        # the discarded window can drop it.
        spawn_turn = (getattr(self, "_job_spawn_turn", {}) or {}).get(job_id)
        floor = getattr(self, "_clear_discard_floor", None)
        if spawn_turn is None and floor is not None:
            # A job that completed between submit and spawn-turn recording
            # has no entry: during a clear it can only belong to the turn
            # being discarded (the rerun has not started yet), so stamp the
            # current turn to keep the floor check meaningful.
            spawn_turn = getattr(self, "_turn_index", None)
        if spawn_turn is not None:
            if event.context is None:
                event.context = {}
            event.context["spawned_in_turn"] = spawn_turn
        if cleared:
            # A clear flow discarded this job's turn: its output must not
            # re-enter the conversation that is being rerun.
            self._clear_direct_job_tracking(job_id)
            return
        if floor is not None and spawn_turn is not None and spawn_turn >= floor:
            # The job finished while a clear flow holds the discard floor:
            # its turn is being discarded, so drop instead of enqueue.
            self._clear_direct_job_tracking(job_id)
            return
        if hasattr(self, "_job_spawn_turn"):
            self._job_spawn_turn.pop(job_id, None)
        if self._should_notify_controller_on_background_complete(job_id):
            stamp_pending_id(event)
            self._event_inbox.put(EventEnvelope(event))
        else:
            self._bg_controller_notify.pop(job_id, None)
