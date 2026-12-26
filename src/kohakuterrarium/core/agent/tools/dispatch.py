"""The calls of the model: started as jobs, followed to their end, told to the model."""

import asyncio
import json
from typing import Any

from kohakuterrarium.core.agent.tools.runtime_tools import AgentRuntimeToolsMixin
from kohakuterrarium.core.agent.tools.told import record_told
from kohakuterrarium.core.agent.turn.pre_dispatch import (
    run_pre_subagent_dispatch,
    run_pre_tool_dispatch,
)
from kohakuterrarium.core.asyncio_compat import request_cancellation
from kohakuterrarium.core.events import TriggerEvent
from kohakuterrarium.core.incoming.inbox import EventEnvelope
from kohakuterrarium.core.incoming.pending import stamp_pending_id
from kohakuterrarium.core.jobs.ending import Ending, ending_of
from kohakuterrarium.core.jobs.job import (
    AGENT_STOPPED,
    USER_STOPPED,
    JobResult,
    JobState,
)
from kohakuterrarium.core.jobs.label import make_job_label
from kohakuterrarium.core.loop.calls import ModelCall
from kohakuterrarium.core.memory.store import notes_of
from kohakuterrarium.core.tools.dispatch import (
    ToolDispatchBlocked,
    failed_tool_task,
    start_tool_task,
    starts_beside,
)
from kohakuterrarium.core.tools.results import (
    result_message,
    result_messages,
    running_message,
)
from kohakuterrarium.llm.message import Message
from kohakuterrarium.modules.plugin.base import PluginBlockError
from kohakuterrarium.modules.tool.base import BaseTool, ExecutionMode
from kohakuterrarium.parsing import SubAgentCallEvent, ToolCallEvent
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.wording.carried import says_yes

logger = get_logger(__name__)

# Seconds a stopped tool or sub-agent has to end before its call is answered without it.
STOP_WAIT_S = 5.0
# Seconds that calls of one answer keep their order once a message moved all of them on.
ORDER_AFTER_MESSAGE_S = 60.0


def _model_hears(config: Any) -> bool:
    """Whether the end of a call in the background is told to the model."""
    return bool(getattr(config, "notify_controller_on_background_complete", True))


class AgentToolsMixin(AgentRuntimeToolsMixin):
    """Start the calls of the model, stop them, and say how they ended."""

    def _init_calls_state(self) -> None:
        # Every call of the model whose end nobody has heard yet, by its job.
        self.model_calls: dict[str, ModelCall] = {}
        # While an answer is made anew: what the calls from this turn on end with is
        # told to nobody, for their turns are gone.
        self._discards_from: int | None = None

    # ── the start ───────────────────────────────────────────────────

    async def _start_call(self, event: ToolCallEvent | SubAgentCallEvent) -> ModelCall:
        """Start what the model called, and show that."""
        if isinstance(event, SubAgentCallEvent):
            return await self._start_subagent(event)
        return await self._start_tool(event)

    async def _start_tool(self, event: ToolCallEvent) -> ModelCall:
        # Plugins may rewrite or veto the call before any execution is scheduled.
        vetoed = event.fault or None
        try:
            if vetoed is None:
                event = await run_pre_tool_dispatch(self, event)
        except ToolDispatchBlocked as block:
            event = block.event
            vetoed = f"[{block.plugin_name}] {block}"
        if vetoed is None:
            # A tool that the model may not use now is a job that has failed.
            vetoed = self._call_refusal(event.name)
        call_id = event.args.pop("_tool_call_id", None)
        wants_background = says_yes(event.args.pop("run_in_background", False))
        tool = self.executor.get_tool(event.name)
        may = vetoed is None and self.config.background_jobs
        # Such a call stays in its turn until it has started, then moves itself.
        beside = wants_background and may and starts_beside(tool)
        # A tool that declares another mode is in the background without being asked.
        declared = isinstance(tool, BaseTool) and (
            tool.execution_mode != ExecutionMode.DIRECT
        )
        background = may and (declared or (wants_background and not beside))

        # Nothing below yields before the start is announced, so the session log
        # queues the call ahead of the tool's first step.
        await self._flush_output()
        if vetoed is None:
            self.registry.ask_for(event.name)
            job_id, task = await start_tool_task(self.executor, event, beside=beside)
        else:
            job_id, task = failed_tool_task(event.name, vetoed)
        if (notes := notes_of(self)) is not None:
            notes.tool_used(event.name)
        call = ModelCall(
            job_id,
            "tool",
            event.name,
            task,
            call_id or "",
            reports=_model_hears(getattr(tool, "config", None)),
            background=background,
        )
        # The end of a stateful tool, which lives over many turns, is waited for by none.
        waited = getattr(tool, "execution_mode", None) != ExecutionMode.STATEFUL
        self._follow_call(call, event.args, waited=waited)
        logger.debug(
            "Tool started", tool_name=event.name, job_id=job_id, direct=not background
        )
        self._notify_tool_start(event, job_id, not background, tool_call_id=call_id)
        return call

    async def _start_subagent(self, event: SubAgentCallEvent) -> ModelCall:
        if not self.config.background_jobs:
            event.args["run_in_background"] = False
        vetoed = event.fault or None
        try:
            if vetoed is None:
                event = await run_pre_subagent_dispatch(self, event)
        except PluginBlockError as block:
            vetoed = str(block) or "blocked by a plugin"
        call_id = event.args.pop("_tool_call_id", None)
        task = event.args.get("task", "")
        if not isinstance(task, str):
            task = "" if task is None else json.dumps(task)
            event.args["task"] = task
        # Announced below without yielding, as for a tool.
        await self._flush_output()
        job_id, background = (
            await self._start_subagent_async(event)
            if vetoed is None
            else (self.subagent_manager.fail_start(event.name, vetoed), False)
        )
        call = ModelCall(
            job_id,
            "subagent",
            event.name,
            self.subagent_manager.get_task(job_id),
            call_id or "",
            reports=_model_hears(self.subagent_manager.get_config(event.name)),
            background=background,
        )
        self._follow_call(call, event.args)
        self._notify_subagent_start(call, task)
        return call

    def _follow_call(
        self, call: ModelCall, args: dict[str, Any], *, waited: bool = True
    ) -> None:
        """Know ``call`` until it has ended.

        One in the background defers this turn's output wire until it reports, unless it
        is not ``waited`` for or nobody hears of its end.
        """
        call.args = {key: one for key, one in args.items() if not key.startswith("_")}
        call.turn_index = self._turn_index
        self.model_calls[call.job_id] = call
        self._turn_worked = True
        self._startup_output.job_started(call.job_id)
        call.waited = waited
        if call.background:
            self.executor.let_go(call.job_id)
            self._goes_to_background(call)

    def _goes_to_background(self, call: ModelCall) -> None:
        call.word = self._goes_on(call)
        if call.is_owed:
            self._turn_dispatched_bg.add(call.job_id)

    # ── the way to its end ──────────────────────────────────────────

    def stop_call(self, call: ModelCall) -> None:
        """Ask the job of ``call`` to end; one that does not is left behind after a while."""
        if call.kind == "subagent":
            self.subagent_manager.request_cancel(call.job_id)
        else:
            request_cancellation(call.task)
        if not call.background:
            self.executor.let_go_later(call.job_id, STOP_WAIT_S)

    def call_moved(self, call: ModelCall, still_blocks: bool) -> None:
        """Announce a call at the moment it moves to the background."""
        # `git add` still ends before the `git commit` behind it.
        self.executor.let_go_later(call.job_id, ORDER_AFTER_MESSAGE_S)
        self._goes_to_background(call)
        logger.info("Task moved to the background", job_id=call.job_id)
        if self.plugins:
            asyncio.create_task(
                self.plugins.notify(
                    "on_task_promoted", job_id=call.job_id, tool_name=call.name
                )
            )
        self.output_router.notify_activity(
            "task_promoted",
            f"[{make_job_label(call.job_id)[1]}] Moved to background",
            metadata={"job_id": call.job_id},
        )

    def told_running(self, call: ModelCall) -> Message | None:
        """The answer to a call that goes on in the background.

        A text format has none: what it reads goes along with the next round.
        """
        if not call.call_id:
            return None
        message = running_message(call)
        record_told(self, message, running=[call.job_id])
        return message

    # ── the end ─────────────────────────────────────────────────────

    def call_ended(self, call: ModelCall, goes_on: bool) -> Message | None:
        """Tell of the end of ``call``; one that no turn waits for comes as an event."""
        if call.ending is not None:
            # The stop of the creature has told of it.
            self.model_calls.pop(call.job_id, None)
            return None
        discarded = self._is_discarded(call)
        call.ending = self._left_behind(call) if goes_on else self._ending_of(call)
        self._settle_wake.set()
        try:
            if call.background and not (self._running or discarded):
                return None
            self._tell_ended(call)
        finally:
            self.model_calls.pop(call.job_id, None)
        if call.background:
            if call.reports and not discarded:
                self._report(call)
            return None
        if call.call_id:
            return result_message(call)
        turn = self.running_turn
        if turn is None and self.controller.is_ephemeral:
            return None
        if turn is None or turn.stopping or turn.failure:
            # No round follows that would tell it with the others.
            return self.results_in_text([call])[0]
        return None

    def results_in_text(self, calls: list[ModelCall]) -> list[Message]:
        """The message by which the model reads how calls in its text have ended."""
        messages = result_messages(calls)
        for message in messages:
            record_told(self, message, jobs=[call.job_id for call in calls])
        return messages

    def _ending_of(self, call: ModelCall) -> Ending:
        task = call.task
        if not task.cancelled():
            result = task.exception() or task.result()
        else:
            runner = self._runner_of(call)
            result = runner.get_result(call.job_id)
            if result is None:
                # It was stopped before it began.
                stopped = USER_STOPPED if self._running else AGENT_STOPPED
                result = JobResult(call.job_id, error=stopped, cancelled=True)
                runner.job_store.update_status(
                    call.job_id, state=JobState.CANCELLED, error=stopped
                )
                runner.job_store.store_result(result)
        ending = ending_of(call.job_id, result)
        # It was not the call that somebody stopped, but the turn around it.
        by_turn = ending.stopped and call.stopped_with_turn
        return ending.interrupted() if by_turn else ending

    def _left_behind(self, call: ModelCall) -> Ending:
        """The end of a stopped call that has not ended.

        The job stays a running one. Its store keeps what it still returns.
        """
        job_id = call.job_id
        logger.warning("Stopped job does not end", job_id=job_id)
        status = self._job_status(job_id)
        if status is not None:
            status.answered = True
        call.task.add_done_callback(
            lambda _: logger.info(
                "Stopped job has ended",
                job_id=job_id,
                state=status.state.value if status is not None else "",
            )
        )
        error = f"{USER_STOPPED} It has not ended yet and may still run."
        return Ending(job_id, "interrupted", error)

    def _is_discarded(self, call: ModelCall) -> bool:
        """Whether an answer is being made anew in place of the turn that called."""
        floor = self._discards_from
        return floor is not None and (call.turn_index or 0) >= floor

    def _report(self, call: ModelCall) -> None:
        """Queue the end of a call that went on in the background."""
        event: TriggerEvent = call.ending.event()
        event.context["spawned_in_turn"] = call.turn_index
        logger.info("Background job completed", job_id=call.job_id)
        stamp_pending_id(event)
        self._event_inbox.put(EventEnvelope(event))


__all__ = ["AgentToolsMixin", "ORDER_AFTER_MESSAGE_S", "STOP_WAIT_S"]
