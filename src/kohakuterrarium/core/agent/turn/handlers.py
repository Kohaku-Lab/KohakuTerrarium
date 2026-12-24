"""Agent event handling, tool dispatch, and result collection."""

import asyncio
import json

from kohakuterrarium.errors import AgentNotRunningError
from kohakuterrarium.core.agent.turn.mid_turn import AgentMidTurnMixin
from kohakuterrarium.core.agent.turn.output_wiring import (
    AgentOutputWiringMixin,
    TurnEnding,
)
from kohakuterrarium.core.agent.turn.own_chat import answered_in_own_chat
from kohakuterrarium.core.agent.turn.pre_dispatch import (
    run_pre_subagent_dispatch,
    run_pre_tool_dispatch,
)
from kohakuterrarium.core.agent.turn.startup_output import output_turn
from kohakuterrarium.core.agent.tools.dispatch import (
    AgentToolsMixin,
    _make_job_label,
    _TurnResult,
)
from kohakuterrarium.core.agent.tools.told import record_told
from kohakuterrarium.core.tools.dispatch import (
    ToolDispatchBlocked,
    failed_tool_task,
    starts_beside,
    tool_background_handle,
)
from kohakuterrarium.core.jobs.backgroundify import BackgroundifyHandle, backgroundify
from kohakuterrarium.core.controller.controller import Controller
from kohakuterrarium.core.event_inbox import (
    EventEnvelope,
    TurnOutcome,
    keeps_own_turn,
)
from kohakuterrarium.core.events import (
    EventType,
    TriggerEvent,
    create_tool_complete_event,
)
from kohakuterrarium.core.memory.store import notes_of
from kohakuterrarium.core.outage import Tries, Woken, service_back_event
from kohakuterrarium.core.pending_input import stamp_pending_id
from kohakuterrarium.core.spoken import SpokenText
from kohakuterrarium.core.turn import ReplyCapture
from kohakuterrarium.llm.cost import cost_fields
from kohakuterrarium.llm.message import ASSISTANT_STATE_KEYS
from kohakuterrarium.modules.output.event import OutputEvent
from kohakuterrarium.modules.plugin.base import PluginBlockError
from kohakuterrarium.modules.tool.base import ExecutionMode
from kohakuterrarium.parsing import (
    AssistantImageEvent,
    CommandResultEvent,
    SubAgentCallEvent,
    TextEvent,
    ToolCallEvent,
)
from kohakuterrarium.session.pearls.generated import keep_generated
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.text import says_yes

_BG_PLACEHOLDER = (
    "Running in background — task delegated. Its result comes to you by itself: go "
    "on with other work or end your response."
)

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


def _add_round(said: SpokenText, answer: "_TurnResult", *, goes_on: bool) -> None:
    """Add one answer of the model, as a new message unless it ``goes_on``."""
    if not goes_on:
        said.part()
    for piece in answer.text_output:
        said.add(piece)


class AgentHandlersMixin(AgentMidTurnMixin, AgentToolsMixin, AgentOutputWiringMixin):
    """Mixin providing event handling and tool execution for the Agent class.

    Contains the core event processing loop, tool startup, result collection,
    and background job status management.
    """

    async def _restore_triggers(self, saved_triggers: list[dict]) -> None:
        """Re-create resumable triggers from saved state."""
        for saved in saved_triggers:
            trigger_id = saved.get("trigger_id", "")
            type_name = saved.get("type", "")
            module_path = saved.get("module", "")
            data = saved.get("data", {})

            if not type_name or not module_path:
                continue

            # Skip triggers that already exist (e.g. config-defined ones)
            if trigger_id and trigger_id in self.trigger_manager._triggers:
                continue

            try:
                cls = self._loader.load_class(module_path, type_name, "package")
                trigger = cls.from_resume_dict(data)

                # Wire registry/session for ChannelTrigger
                if hasattr(trigger, "_registry") and trigger._registry is None:
                    if self.environment is not None:
                        trigger._registry = self.environment.shared_channels
                    elif self.session is not None:
                        trigger._registry = self.session.channels

                await self.trigger_manager.add(trigger, trigger_id=trigger_id)
                logger.info(
                    "Trigger restored",
                    trigger_id=trigger_id,
                    trigger_type=type_name,
                )
            except Exception as e:
                logger.warning(
                    "Failed to restore trigger",
                    trigger_id=trigger_id,
                    trigger_type=type_name,
                    error=str(e),
                )

    async def _fire_startup_trigger(self) -> None:
        """Fire startup trigger if configured."""
        startup_trigger = self.config.startup_trigger
        if not startup_trigger:
            return
        if not isinstance(startup_trigger, dict):
            startup_trigger = {"prompt": str(startup_trigger)}

        logger.info("Firing startup trigger")
        event = TriggerEvent(
            type=EventType.STARTUP,
            content=startup_trigger.get("prompt", "Agent starting up."),
            context={"trigger": "startup"},
            prompt_override=startup_trigger.get("prompt"),
            stackable=False,
        )
        await self._process_event(event)

    async def _process_event(
        self, event: TriggerEvent, *, capture: ReplyCapture | None = None
    ) -> bool:
        """Queue ``event`` and wait for the turn it opens.

        Returns ``True`` when the event opened a turn, ``False`` when it joined
        a running one, waits out a pause, or was not accepted. The WS attach
        path uses ``False`` to leave the terminal frames to the running turn.

        ``capture`` receives the text of the turn this event opens or folds
        into, plus the completion turns of jobs those turns dispatch.
        """
        turn_end = self.post_event(event, capture=capture)
        if turn_end is None:
            return False
        outcome = await turn_end
        if (
            isinstance(capture, ReplyCapture)
            and getattr(outcome, "status", "") == "rejected"
        ):
            self._close_reply_capture(capture)
        return bool(getattr(outcome, "was_primary", True))

    def post_event(
        self, event: TriggerEvent, *, capture: ReplyCapture | None = None
    ) -> "asyncio.Future[TurnOutcome] | None":
        """Put ``event`` on the inbox before returning.

        The running turn takes it at its next round boundary, an idle agent
        wakes for it. The returned future resolves when the turn that took the
        event has ended; ``None`` means that nobody can wait for it: it joins the
        running turn, waits out a pause, or was not accepted.

        Raises:
            AgentNotRunningError: a user input for a strict agent that is stopped.
        """
        ctx = event.context or {}
        is_rerun = bool(ctx.get("rerun"))
        if not self._running:
            # A stopped agent must not report a dropped event as accepted.
            if event.type == "user_input" and getattr(self, "_strict", True):
                raise AgentNotRunningError(
                    f"Agent {self.config.name!r} is not running — "
                    "start() it before injecting input"
                )
            logger.debug("Dropping event, agent stopped", event_type=event.type)
            return None

        if getattr(self, "_paused", False):
            # A caller that waits for its turn is turned away instead of being
            # held for the length of the pause.
            if is_rerun or ctx.get("await_turn"):
                logger.info("Rejecting ingress while paused", event_type=event.type)
                return None
            stamp_pending_id(event)
            self._event_inbox.put(EventEnvelope(event))
            return None

        if (
            not is_rerun
            and not keeps_own_turn(event)
            and self._processing_lock.locked()
            and getattr(self, "_active_turn_open", True)
        ):
            stamp_pending_id(event)
            if capture is not None:
                self._attach_folded_capture(capture)
            self._event_inbox.put(EventEnvelope(event, capture=capture))
            if event.type == EventType.USER_INPUT:
                self.outage.user_spoke()
            logger.info(
                "Event folded into running turn",
                event_type=event.type,
                queued=len(self._event_inbox),
            )
            return None

        turn_end = asyncio.get_running_loop().create_future()
        env = EventEnvelope(event, future=turn_end, capture=capture)
        if isinstance(capture, ReplyCapture):
            self._track_reply_capture(capture)
            capture.mark_queued()
        if ctx.get("insert_front"):
            self._event_inbox.put_front([env])
        else:
            self._event_inbox.put(env)
        return turn_end

    def _prepare_processing_cycle(self, event: TriggerEvent) -> None:
        """Forget the turn before, as soon as ``event`` is claimed for a new one.

        A stop from then on is a stop of the new turn, however far it is.
        """
        self._interrupt_requested = False
        self.controller._interrupted = False
        self._clear_rerun_execution_error(event)
        self._events_told = False
        self._answered_events = 0
        self._last_turn_text = []
        self._turn_stopped = ""
        # Fresh turn — forget the previous turn's backgrounded jobs so the
        # output-wiring guard only defers on work THIS turn spawns.
        self._turn_dispatched_bg = set()
        # Text-mode background-dispatch acknowledgments, delivered via
        # the next feedback round (native mode uses role=tool instead).
        self._bg_dispatch_acks = {}
        # Framework commands at the end of the last message, waiting to be read.
        self._commands_answered = []
        self._command_answers_given = set()
        self.trigger_manager.set_context_all(event.context)
        if self._termination_checker:
            self._termination_checker.record_activity()
        # Reset per-turn token aggregator. ``_emit_token_usage`` adds
        # each LLM round's usage; ``_finalize_processing`` flushes a
        # single ``turn_token_usage`` event when the turn ends.
        if isinstance(getattr(self, "_turn_usage_accum", None), dict):
            self._turn_usage_accum.pop("reasoning_tokens", None)
            for k in self._turn_usage_accum:
                self._turn_usage_accum[k] = 0

    async def _run_controller_loop(
        self, controller: Controller, said: SpokenText
    ) -> None:
        """Inner loop: run LLM → dispatch tools → collect feedback → repeat."""
        if self._mcp_start is not None and not self._interrupt_requested:
            await self._mcp_start.wait()
        tries = self.outage.tries()
        # The text of an answer that broke off, while the next one goes on from it.
        begun: list[str] = []
        controller.round_begun_at = None
        while True:
            if self._interrupt_requested or not self._running:
                raise asyncio.CancelledError

            if await self._stopped_by_plugin(controller):
                break

            if self._tokens_used_up():
                await controller.take_pending_events()
                break

            self._reset_output_state()

            round_result = await self._run_single_turn(controller)
            if round_result.fault is not None:
                goes_on = await self._wait_for_service(controller, round_result, tries)
                _add_round(said, round_result, goes_on=bool(begun))
                begun = [*begun, *round_result.text_output] if goes_on else []
                continue
            tries.answered()
            _add_round(said, round_result, goes_on=bool(begun))
            # Track the final round's text separately for output-wiring
            # emission (REPLACE each iteration — we want only the last round).
            self._last_turn_text = [*begun, *round_result.text_output]
            begun = []

            # Emit token usage after each LLM turn (real-time update)
            self._emit_token_usage(controller)
            # Publish reasoning after each round, not just the final one:
            # tool-selection rounds have their own assistant messages.
            self._emit_assistant_reasoning(controller)

            # Check interrupt after LLM turn (before waiting for tools)
            if self._interrupt_requested:
                raise asyncio.CancelledError

            # Termination check
            if self._check_termination(
                round_result.text_output, unfinished=bool(round_result.handles)
            ):
                break

            # Flush before collecting results (TUI renders text first)
            await self._flush_output()

            # Collect feedback and decide whether to continue
            should_continue = await self._collect_and_push_feedback(
                controller,
                round_result.handles,
                round_result.handle_order,
                round_result.native_tool_call_ids,
                round_result.native_mode,
            )
            if not should_continue and not controller.has_pending_events():
                break

            # Mid-turn auto-compact: fire between loop iterations so
            # summarization can run while the agent continues. The
            # compact manager's single-flight gate suppresses duplicate
            # compact jobs while one is already in progress.
            self._maybe_trigger_compact(controller)

    async def _wait_for_service(
        self, controller: Controller, broken: "_TurnResult", tries: Tries
    ) -> bool:
        """Wait after a request that failed, and leave the next one prepared.

        Returns whether that goes on from the text of ``broken``. Raises the fault
        when waiting does not help or is over.
        """
        woken = await tries.again(broken.fault, controller.llm)
        if woken is None:
            raise broken.fault
        by_user = woken is Woken.USER
        told = controller.answer_broke_off and not by_user
        if told:
            await self._tell_service_back(controller)
        if broken.handles and await self._collect_and_push_feedback(
            controller,
            broken.handles,
            broken.handle_order,
            broken.native_tool_call_ids,
            broken.native_mode,
        ):
            return told
        if not broken.text_output:
            controller.round_begun_at = len(controller.conversation)
        said = await self._drain_mid_turn_pending_inputs(controller)
        if controller.answer_broke_off and not told and not said:
            await self._tell_service_back(controller)
        await controller.push_event(TriggerEvent(type="tool_complete", content=""))
        return not (by_user and said)

    async def _tell_service_back(self, controller: Controller) -> None:
        """Have the model read that its answer broke off and that it may go on."""
        told = [EventEnvelope(service_back_event())]
        self._join_claimed(told)
        await self._fold_claimed(controller, told, working=True)

    async def _run_single_turn(self, controller: Controller) -> "_TurnResult":
        """Run one LLM turn, dispatching tools and sub-agents as they appear.

        Returns a ``_TurnResult`` with collected job info and text output.
        """
        handles: dict[str, BackgroundifyHandle] = {}
        handle_order: list[str] = []
        round_text = SpokenText()
        native_mode = getattr(controller.config, "tool_format", None) == "native"
        native_tool_call_ids: dict[str, str] = {}

        fault: Exception | None = None
        self.executor.begin_answer()
        try:
            async for parse_event in controller.run_once():
                if self._interrupt_requested:
                    controller.keep_stopped_answer()
                    break

                if isinstance(parse_event, (ToolCallEvent, SubAgentCallEvent)):
                    round_text.part()
                if isinstance(parse_event, ToolCallEvent):
                    await self._dispatch_tool_event(
                        parse_event,
                        controller,
                        handles,
                        handle_order,
                        native_tool_call_ids,
                        native_mode,
                    )
                elif isinstance(parse_event, SubAgentCallEvent):
                    await self._dispatch_subagent_event(
                        parse_event,
                        controller,
                        handles,
                        handle_order,
                        native_tool_call_ids,
                        native_mode,
                    )
                elif isinstance(parse_event, CommandResultEvent):
                    self._notify_command_result(parse_event)
                    self._await_command_reading(parse_event)
                else:
                    if isinstance(parse_event, TextEvent):
                        round_text.add(parse_event.text)
                        if parse_event.text.strip():
                            self._commands_answered = []
                    await self.output_router.route(parse_event)
                    if isinstance(parse_event, AssistantImageEvent):
                        title = parse_event.revised_prompt or ""
                        await keep_generated(self, [parse_event.url], title)
        except asyncio.CancelledError:
            controller.keep_stopped_answer()
            raise
        except Exception as exc:
            if exc is not controller.model_fault:
                raise
            fault = exc

        return _TurnResult(
            handles=handles,
            handle_order=handle_order,
            text_output=round_text.parts,
            native_mode=native_mode,
            native_tool_call_ids=native_tool_call_ids,
            fault=fault,
        )

    def _await_command_reading(self, event: CommandResultEvent) -> None:
        """Note an answer for the model to read, unless this turn gave it before."""
        answer = (event.command, event.content or event.error or "")
        if answer[1] and answer not in self._command_answers_given:
            self._command_answers_given.add(answer)
            self._commands_answered.append(event.command)

    async def _dispatch_tool_event(
        self,
        parse_event: ToolCallEvent,
        controller: Controller,
        handles: dict[str, BackgroundifyHandle],
        handle_order: list[str],
        native_tool_call_ids: dict[str, str],
        native_mode: bool,
    ) -> None:
        """Handle a ToolCallEvent: wrap in backgroundify and track."""
        # Plugins may rewrite or veto the call before any execution is scheduled.
        vetoed = parse_event.fault or None
        try:
            if vetoed is None:
                parse_event = await run_pre_tool_dispatch(self, parse_event)
        except ToolDispatchBlocked as block:
            parse_event = block.event
            vetoed = f"[{block.plugin_name}] {block}"

        tool_call_id = parse_event.args.pop("_tool_call_id", None)
        run_bg = says_yes(parse_event.args.pop("run_in_background", False))
        if vetoed is not None or not self.config.background_jobs:
            run_bg = False
        tool = self.executor.get_tool(parse_event.name)
        # Such a call stays in its turn until it has started, then moves itself.
        beside = bool(run_bg) and starts_beside(tool)
        if beside:
            run_bg = False

        # Nothing below yields before the start is announced, so the session log
        # queues the call ahead of the tool's first step.
        await self._flush_output()
        job_id, task, is_direct = (
            await self._start_tool_async(parse_event, beside=beside)
            if vetoed is None
            else failed_tool_task(parse_event.name, vetoed)
        )
        self._record_job_spawn_turn(job_id, task)
        if (notes := notes_of(self)) is not None:
            notes.tool_used(parse_event.name)
        self._open_call(job_id, "tool", parse_event.name, parse_event.args)
        # A tool the executor submitted as background (is_direct=False at
        # submit time) gets its completion delivered by the executor's own
        # ``_on_complete`` callback. The backgroundify handle below must
        # NOT also fire ``_on_backgroundify_complete`` for it — that double
        # completion runs the controller an extra turn (B-fat2-core-1).
        # A *direct* tool promoted mid-flight (``run_bg`` or ``promote()``
        # during the wait) was submitted is_direct=True, so the executor
        # stays silent and the handle is the only completion path.
        executor_delivers_completion = not is_direct
        notify_controller_on_background_complete = True
        if tool is not None and hasattr(tool, "config"):
            notify_controller_on_background_complete = bool(
                getattr(
                    tool.config,
                    "notify_controller_on_background_complete",
                    True,
                )
            )
        self._bg_controller_notify[job_id] = notify_controller_on_background_complete

        # Three-level decision for execution mode
        if not is_direct:
            pass  # Tool declared BACKGROUND, respect it
        elif run_bg:
            is_direct = False

        # Wrap in backgroundify handle
        handle = tool_background_handle(
            task,
            job_id,
            not executor_delivers_completion,
            run_bg,
            self._on_backgroundify_complete,
        )

        if tool_call_id:
            native_tool_call_ids[job_id] = tool_call_id

        word = None
        if handle.promoted:
            self.executor.let_go(job_id)
            if not executor_delivers_completion:
                self._active_handles[job_id] = handle
            # A deliverable background tool defers this turn's output wire
            # until it reports back. STATEFUL (persistent, multi-turn) tools
            # and notify=False (fire-and-forget) tools do NOT — they would
            # strand the wire (they never drive a completion turn).
            if notify_controller_on_background_complete and (
                tool is None or tool.execution_mode != ExecutionMode.STATEFUL
            ):
                self._expect_background_report(job_id)
            # Already background — add placeholder
            if tool_call_id:
                word = controller.conversation.append(
                    "tool",
                    f"[{parse_event.name}] {_BG_PLACEHOLDER}",
                    tool_call_id=tool_call_id,
                    name=parse_event.name,
                    metadata={"job_id": job_id, "tool_result_phase": "pending"},
                )
            else:
                # Text mode has no role=tool slot — deliver the same
                # acknowledgment through the feedback round instead of
                # leaving the model with no dispatch confirmation.
                self._bg_dispatch_acks[job_id] = (
                    f"[{parse_event.name} → {job_id}] {_BG_PLACEHOLDER}"
                )
        else:
            # Direct — track for gathering (promotable mid-wait)
            handles[job_id] = handle
            handle_order.append(job_id)
            self._active_handles[job_id] = handle
            self._register_direct_job(
                job_id,
                kind="tool",
                name=parse_event.name,
                tool_call_id=tool_call_id,
                notify_controller_on_background_complete=notify_controller_on_background_complete,
            )

        logger.debug(
            "Tool started",
            tool_name=parse_event.name,
            job_id=job_id,
            direct=is_direct,
        )

        self._notify_tool_start(
            parse_event, job_id, is_direct, tool_call_id=tool_call_id
        )
        if word is not None:
            record_told(self, word, running=[job_id])

    async def _dispatch_subagent_event(
        self,
        parse_event: SubAgentCallEvent,
        controller: Controller,
        handles: dict[str, BackgroundifyHandle] | None = None,
        handle_order: list[str] | None = None,
        native_tool_call_ids: dict[str, str] | None = None,
        native_mode: bool = False,
    ) -> None:
        """Handle a SubAgentCallEvent: wrap in backgroundify and track."""
        if not self.config.background_jobs:
            parse_event.args["run_in_background"] = False
        vetoed = parse_event.fault or None
        try:
            if vetoed is None:
                parse_event = await run_pre_subagent_dispatch(self, parse_event)
        except PluginBlockError as block:
            vetoed = str(block) or "blocked by a plugin"
        sa_tool_call_id = parse_event.args.pop("_tool_call_id", None)
        full_task = parse_event.args.get("task", "")
        if not isinstance(full_task, str):
            full_task = "" if full_task is None else json.dumps(full_task)
            parse_event.args["task"] = full_task
        # Announced below without yielding, as for a tool.
        await self._flush_output()
        job_id, is_bg = (
            await self._start_subagent_async(parse_event)
            if vetoed is None
            else (self.subagent_manager.fail_start(parse_event.name, vetoed), False)
        )
        self._record_job_spawn_turn(job_id, None)
        self._open_call(job_id, "subagent", parse_event.name, parse_event.args)
        cfg = self.subagent_manager._configs.get(parse_event.name)
        notify_controller_on_background_complete = True
        if cfg is not None:
            notify_controller_on_background_complete = bool(
                getattr(cfg, "notify_controller_on_background_complete", True)
            )
        self._bg_controller_notify[job_id] = notify_controller_on_background_complete

        sa_task = self.subagent_manager._tasks.get(job_id)
        handle = (
            backgroundify(
                sa_task,
                job_id,
                on_bg_complete=self._on_backgroundify_complete,
                background_init=is_bg,
            )
            if sa_task
            else None
        )

        word = None
        if handle and handle.promoted:
            self._active_handles[job_id] = handle
            # A deliverable background sub-agent defers this turn's output
            # wire until it reports. notify=False ones do NOT — deferring on
            # them would strand the wire.
            if notify_controller_on_background_complete:
                self._expect_background_report(job_id)
            if sa_tool_call_id:
                word = controller.conversation.append(
                    "tool",
                    f"[{parse_event.name}] {_BG_PLACEHOLDER}",
                    tool_call_id=sa_tool_call_id,
                    name=parse_event.name,
                    metadata={"job_id": job_id, "tool_result_phase": "pending"},
                )
            else:
                self._bg_dispatch_acks[job_id] = (
                    f"[{parse_event.name} → {job_id}] {_BG_PLACEHOLDER}"
                )
        elif handle and handles is not None and handle_order is not None:
            handles[job_id] = handle
            handle_order.append(job_id)
            self._active_handles[job_id] = handle
            self._register_direct_job(
                job_id,
                kind="subagent",
                name=parse_event.name,
                tool_call_id=sa_tool_call_id,
                notify_controller_on_background_complete=notify_controller_on_background_complete,
            )
            if sa_tool_call_id and native_tool_call_ids is not None:
                native_tool_call_ids[job_id] = sa_tool_call_id

        _, label = _make_job_label(job_id)
        subagent = self.subagent_manager.get_live_subagent(job_id)
        provider = getattr(subagent, "llm", None)
        # With the line about its files, which the card then shows too.
        full_task = getattr(subagent, "task_text", "") or full_task
        self.output_router.notify_activity(
            "subagent_start",
            f"[{label}] {full_task[:60]}",
            metadata={
                "job_id": job_id,
                "task": full_task,
                "background": is_bg,
                "subagent": parse_event.name,
                "llm_name": getattr(provider, "_llm_identifier", "") or "",
                "model": _provider_model(provider),
            },
        )
        if word is not None:
            record_told(self, word, running=[job_id])

    async def _collect_and_push_feedback(
        self,
        controller: Controller,
        handles: dict[str, BackgroundifyHandle],
        handle_order: list[str],
        native_tool_call_ids: dict[str, str],
        native_mode: bool,
    ) -> bool:
        """Collect tool results via backgroundify handles, push to controller."""
        feedback_parts: list[str] = []

        # Output feedback (tells model what was sent to named outputs)
        output_feedback = self.output_router.get_output_feedback()
        if output_feedback:
            feedback_parts.append(output_feedback)

        if self._commands_answered:
            names = ", ".join(dict.fromkeys(self._commands_answered))
            feedback_parts.append(
                f"[{names}: the result is in your last message, after the command.]"
            )
            self._commands_answered = []

        # Text-mode background-dispatch acks (native mode already put
        # the placeholder in the conversation as the tool result).
        # Consumed further down ONLY if a feedback round happens anyway
        # — an ack must never force an extra LLM round: if the turn is
        # ending, the model already stopped, which is the ack's goal.
        acks, self._bg_dispatch_acks = self._bg_dispatch_acks, {}

        # Wait for handles (direct tools + sub-agents)
        native_results_added = False
        had_promotions = False
        jobs: list[str] = []
        running: list[str] = []
        if handles:
            logger.info("Waiting for %d direct task(s)", len(handles))
            results, had_promotions = await self._wait_handles(
                handles, handle_order, controller, native_tool_call_ids, native_mode
            )
            if results:
                if native_mode and native_tool_call_ids:
                    self._add_native_results_to_conversation(
                        controller, handle_order, results, native_tool_call_ids
                    )
                    native_results_added = True
                else:
                    text = self._format_text_results(handle_order, results)
                    if text:
                        feedback_parts.append(text)
                        jobs = [job_id for job_id in handle_order if job_id in results]

        # A direct job promoted to background mid-wait also defers this
        # turn's output wire (deliverable — promoted directs are ordinary
        # tools/sub-agents that report back). Record it so the guard sees it.
        if had_promotions:
            for jid, promoted_handle in handles.items():
                if getattr(
                    promoted_handle, "promoted", False
                ) and self._bg_controller_notify.get(jid, True):
                    self._expect_background_report(jid)

        # If promotions happened, the controller must continue so the model
        # sees the placeholder and can proceed working on other tasks.
        if had_promotions:
            if native_mode:
                # Placeholder already added to conversation as role="tool"
                native_results_added = True
            else:
                # Text mode: add feedback text about promoted tasks
                notes = [
                    f"\n{jid}:{note}"
                    for jid, handle in handles.items()
                    if handle.promoted and (note := self.executor.background_note(jid))
                ]
                running = [jid for jid, handle in handles.items() if handle.promoted]
                feedback_parts.append(
                    "[Tasks are still running in the background. No final results "
                    "are available yet. Continue only with independent work."
                    f"{''.join(notes)}]"
                )

        # Drain mid-turn buffered user_input/trigger events AFTER tool
        # results are appended (so the native assistant.tool_calls →
        # role=tool pairing stays intact) and BEFORE the next LLM round
        # so the model sees the new input.
        if not feedback_parts and not native_results_added:
            # The turn ends here unless another message joins it.
            active_run = getattr(self, "_active_event_run", None)
            self._answered_events = len(active_run or ())
        injected_count = await self._drain_mid_turn_pending_inputs(controller)
        if injected_count:
            native_results_added = True

        # No feedback means we're done. Pending acks alone do NOT
        # continue the loop — the turn ending is exactly the "stop
        # outputting" the ack asks for; the running-jobs context covers
        # the next turn.
        if not feedback_parts and not native_results_added:
            logger.debug("No feedback, exiting process loop")
            return False

        # A feedback round is happening anyway — let the acks ride
        # along so the model knows the dispatch succeeded.
        if acks:
            feedback_parts.extend(acks.values())
            running += acks

        # Push feedback to controller for next turn
        if native_results_added and not feedback_parts:
            logger.debug("Results/promotions in conversation, continuing")
            await controller.push_event(TriggerEvent(type="tool_complete", content=""))
        elif feedback_parts:
            combined = "\n\n".join(feedback_parts)
            feedback_event = create_tool_complete_event(
                job_id="batch",
                content=combined,
                exit_code=0,
                error=None,
                jobs=jobs,
                running=running,
            )
            logger.debug("Pushing feedback to controller, continuing")
            await controller.push_event(feedback_event)

        return True

    def _emit_assistant_reasoning(self, controller: Controller) -> None:
        """Publish the latest LLM round's reasoning to output consumers."""
        fields = (
            getattr(getattr(controller, "llm", None), "last_assistant_extra_fields", {})
            or {}
        )
        reasoning_metadata = {}
        for key in ASSISTANT_STATE_KEYS:
            value = fields.get(key)
            if value not in (None, "", [], {}):
                reasoning_metadata[key] = value
        if reasoning_metadata:
            turn_index, branch_id, _ = output_turn(self)
            reasoning_metadata["turn_index"] = turn_index
            reasoning_metadata["branch_id"] = branch_id
            self.output_router.notify_activity(
                "assistant_reasoning",
                f"turn {turn_index} assistant reasoning",
                metadata=reasoning_metadata,
            )

    async def _finalize_processing(
        self, event: TriggerEvent, ending: TurnEnding
    ) -> None:
        """Tell everybody who waits for it that the turn ``event`` opened is over.

        The same for every turn, however it ended. A step that breaks keeps none of
        the later ones from being taken; the first fault is raised after the last.
        """
        fault = None
        for step in (
            self._tell_outcome,
            self._tell_end,
            self._let_go_of_turn,
            self._emit_output_wiring,
        ):
            try:
                await step(event, ending)
            except Exception as exc:
                fault = fault or exc
        if fault is not None:
            raise fault

    async def _tell_outcome(self, event: TriggerEvent, ending: TurnEnding) -> None:
        """Show what the turn said and what it used."""
        await self._flush_output()

        # Channel-triggered event notification
        trigger_channel = event.context.get("channel") if event.context else None
        trigger_sender = event.context.get("sender") if event.context else None
        round_output = ending.said.strip()
        answered = []
        if "".join(self._last_turn_text).strip() and not ending.stopped:
            answered = answered_in_own_chat(self)
        if round_output and ((trigger_channel and trigger_sender) or answered):
            self.output_router.notify_activity(
                "processing_complete",
                f"Processed message from {trigger_channel or 'a channel'}",
                metadata={
                    "trigger_channel": trigger_channel or "",
                    "trigger_sender": trigger_sender or "",
                    "output_preview": round_output[:500],
                    "answered": answered,
                },
            )

        # Emit usage before processing_end so readers can bind it to this turn.
        accum = getattr(self, "_turn_usage_accum", None)
        if isinstance(accum, dict) and any(accum.values()):
            turn_index, _, _ = output_turn(self)
            turn_usage = {
                "turn_index": turn_index,
                "prompt_tokens": accum.get("prompt_tokens", 0),
                "completion_tokens": accum.get("completion_tokens", 0),
                "cached_tokens": accum.get("cached_tokens", 0),
                "total_tokens": accum.get("total_tokens", 0),
            }
            if "reasoning_tokens" in accum:
                turn_usage["reasoning_tokens"] = accum["reasoning_tokens"]
            turn_usage.update(cost_fields(accum))
            self.output_router.notify_activity(
                "turn_token_usage",
                (
                    f"turn {turn_index}: "
                    f"{accum.get('prompt_tokens', 0)} in, "
                    f"{accum.get('completion_tokens', 0)} out"
                ),
                metadata=turn_usage,
            )

    async def _tell_end(self, event: TriggerEvent, ending: TurnEnding) -> None:
        """Tell the plugins, then the outputs, that the turn is over."""
        if self.plugins is not None:
            await self.plugins.notify(
                "on_turn_end",
                event=event,
                interrupted=bool(event.context.get("interrupted_by_user")),
            )
        await self.output_router.emit(OutputEvent(type="processing_end"))

    async def _let_go_of_turn(self, event: TriggerEvent, ending: TurnEnding) -> None:
        """Clear up behind the turn; the wires then find a creature at rest."""
        self.output_router.clear_all()
        controller = self.controller
        if controller.is_ephemeral:
            controller.flush()
            for meta in self._direct_job_meta.values():
                meta["conversation_flushed"] = True
        self._maybe_trigger_compact(controller)

    def _maybe_trigger_compact(self, controller: Controller) -> None:
        """Fire auto-compact if the last LLM call hit the threshold.

        Called both mid-loop (between turns within a single user
        request) and at turn end. The compact manager's single-flight
        dispatch gate ensures later attempts are ignored immediately
        while one compact job is already running.
        """
        if self.compact_manager is None:
            return
        last_usage = getattr(controller, "_last_usage", {}) or {}
        prompt_tokens = last_usage.get("prompt_tokens", 0)
        if self.compact_manager.should_compact(prompt_tokens):
            self.compact_manager.trigger_compact()
