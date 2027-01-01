"""What the outputs hear of calls, commands and usage."""

from dataclasses import replace
from typing import Any

from kohakuterrarium.core.agent.tools.metrics import emit_completion_metrics
from kohakuterrarium.core.controller.controller import Controller
from kohakuterrarium.core.jobs.ending import Ending, goes_on
from kohakuterrarium.core.jobs.job import JobStatus
from kohakuterrarium.core.jobs.label import make_job_label
from kohakuterrarium.core.loop.calls import ModelCall
from kohakuterrarium.core.token_ledger import ledger_for
from kohakuterrarium.llm.cost import add_cost
from kohakuterrarium.llm.usage import take_lost_usage
from kohakuterrarium.parsing import (
    CommandResultEvent,
    SubAgentCallEvent,
    ToolCallEvent,
)
from kohakuterrarium.session.history.told import OWED
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.logging import get_logger

without_typed = deferred("kohakuterrarium.utils.steps.typed:without_typed")

logger = get_logger(__name__)


def _provider_model(provider: object | None) -> str:
    """Read a provider's effective model across legacy and config-backed shapes."""
    if provider is None:
        return ""
    model = getattr(provider, "model", "") or ""
    if model:
        return str(model)
    config = getattr(provider, "config", None)
    return str(getattr(config, "model", "") or "")


class AgentRuntimeToolsMixin:
    """What is told of calls and of what the model used, and how sub-agents start."""

    def _end_quietly(self, job_id: str) -> None:
        """Keep the end of a background job that the creature stops out of its turns."""
        if (call := self.model_calls.get(job_id)) is not None:
            call.reports = False
        self._turn_dispatched_bg.discard(job_id)
        self._settle_wake.set()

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
        _, label = make_job_label(job_id)
        full_args, arg_parts = {}, []
        shown = without_typed(parse_event.name, parse_event.args or {})
        for k, v in (parse_event.args or {}).items():
            if k.startswith("_"):
                continue
            full_args[k] = v
            arg_parts.append(f"{k}={str(shown[k])[:40]}")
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

    def _notify_subagent_start(self, call: ModelCall, task: str) -> None:
        """Notify output of a sub-agent that was started with ``task``."""
        _, label = make_job_label(call.job_id)
        subagent = self.subagent_manager.get_live_subagent(call.job_id)
        provider = getattr(subagent, "llm", None)
        # With the line about its files, which the card then shows too.
        task = getattr(subagent, "task_text", "") or task
        self.output_router.notify_activity(
            "subagent_start",
            f"[{label}] {task[:60]}",
            metadata={
                "job_id": call.job_id,
                "task": task,
                "background": call.background,
                "subagent": call.name,
                "llm_name": getattr(provider, "_llm_identifier", "") or "",
                "model": _provider_model(provider),
                "tool_call_id": call.call_id or None,
            },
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

    def _reset_output_state(self) -> None:
        """Have the default output begin a new iteration."""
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

    def _job_status(self, job_id: str) -> JobStatus | None:
        """What is known of a tool or sub-agent that was started."""
        return self.executor.job_store.get_status(
            job_id
        ) or self.subagent_manager.get_status(job_id)

    def _goes_on(self, call: ModelCall) -> str:
        """What the model is told of a call that its turn no longer waits for."""
        return goes_on(
            call.name,
            call.job_id,
            self.executor.background_note(call.job_id),
            waits=self.executor.waits_for_user(call.job_id),
        )

    def _runner_of(self, call: ModelCall) -> Any:
        """Who runs the job of a call and keeps its result."""
        return self.subagent_manager if call.kind == "subagent" else self.executor

    def _tell_ended(self, call: ModelCall) -> None:
        """Tell everybody of the end of a call, the plugins with the next request."""
        self._note_ended(call)
        goes_back = call.reports and not self._is_discarded(call)
        owed = goes_back if call.background else not call.call_id
        self._tell_job_ended(call.ending, call.kind, call.name, owed=owed)

    def _tell_job_ended(
        self, ending: Ending, kind: str, name: str, *, owed: bool = False
    ) -> None:
        """Tell limits, outputs, the session log and the counters how a job ended.

        ``owed``: the model reads of it in a message that is still to come.
        """
        status, subagent = self._job_status(ending.job_id), kind == "subagent"
        runner = self.subagent_manager if subagent else self.executor
        kept = runner.get_result(ending.job_id)
        if self._termination_checker is not None:
            self._termination_checker.record_tool_result(kept or ending)
        if subagent:
            run = ending.run or (kept.facts() if kept is not None else {})
            ending = replace(
                ending, run={**run, "subagent": run.get("subagent") or name}
            )
        kind, line, data = ending.activity(subagent)
        if owed:
            data = {**data, OWED: True}
        self.output_router.notify_activity(kind, line, metadata=data)
        spent_ms = status.duration * 1000 if status is not None else 0.0
        emit_completion_metrics(subagent, name, ending.state, spent_ms)
