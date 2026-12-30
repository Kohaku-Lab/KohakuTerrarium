"""One run of a sub-agent: its own conversation with a model, on a few tools.

It speaks with its model through a ``Controller`` and runs its tools with an
``Executor``, both as a creature does. How a run lives is told in ``README.md``.
"""

import asyncio
import time
from collections.abc import Callable
from contextlib import aclosing
from pathlib import Path
from typing import Any

import karyo.creature.core as core

from kohakuterrarium.core.asyncio_compat import request_cancellation
from kohakuterrarium.core.budget import BudgetExhausted, IterationBudget
from kohakuterrarium.core.controller.command_answers import CommandAnswers
from kohakuterrarium.core.controller.controller import Controller, ControllerConfig
from kohakuterrarium.core.conversation.context_snapshot import ContextSnapshot
from kohakuterrarium.core.conversation.conversation import Conversation
from kohakuterrarium.core.events import EventType, TriggerEvent, create_user_input_event
from kohakuterrarium.core.given.waiting import converter_note
from kohakuterrarium.core.incoming.inbox import EventEnvelope, EventInbox
from kohakuterrarium.core.jobs.executor import Executor
from kohakuterrarium.core.known_files.handover import task_note, with_note
from kohakuterrarium.core.known_files.record import KnownFiles
from kohakuterrarium.core.loop.calls import ModelCall
from kohakuterrarium.core.loop.host import Heard, Loop, Request, Written
from kohakuterrarium.core.recovery.budget import (
    apply_context_repair,
    apply_emergency_drop,
    key_note,
    picture_note,
)
from kohakuterrarium.core.recovery.broken_answer import BrokenAnswers
from kohakuterrarium.core.recovery.outage import (
    GO_ON_TEXT,
    OutageDesk,
    Tries,
    may_go_on,
)
from kohakuterrarium.core.registry import Registry
from kohakuterrarium.core.spoken import SpokenText
from kohakuterrarium.core.tools.gate import router_renderers
from kohakuterrarium.core.tools.results import result_message, result_messages
from kohakuterrarium.llm.base import LLMProvider, fork_llm
from kohakuterrarium.llm.cost import (
    add_cost,
    call_cost,
    cost_fields,
    identity,
    no_cost,
)
from kohakuterrarium.llm.message import Message, create_message
from kohakuterrarium.llm.recovery.context_repair import ContextRepair
from kohakuterrarium.llm.usage import take_lost_usage
from kohakuterrarium.modules.plugin.base import PluginContext
from kohakuterrarium.modules.plugin.calls import StopTurn
from kohakuterrarium.modules.plugin.manager.manager import PluginManager
from kohakuterrarium.modules.subagent.calls import ChildCalls
from kohakuterrarium.modules.subagent.config import SubAgentConfig
from kohakuterrarium.modules.subagent.executor import ChildExecutor
from kohakuterrarium.modules.subagent.fork_policy import ForkToolPolicy
from kohakuterrarium.modules.subagent.result import SubAgentResult
from kohakuterrarium.modules.subagent.side import Side
from kohakuterrarium.modules.tool.doc_mode import DEFAULT_DOC_MODE, DOC_MODE_BRIEF
from kohakuterrarium.parsing import (
    AssistantImageEvent,
    CommandResultEvent,
    TextEvent,
    ToolCallEvent,
)
from kohakuterrarium.prompt.aggregator import (
    aggregate_system_prompt,
    works_in_folder,
)
from kohakuterrarium.prompt.framework_hints import system_line, working_folder_line
from kohakuterrarium.session.pearls.generated import keep_answered_picture
from kohakuterrarium.session.store.records.run_facts import (
    BY_CREATURE,
    BY_KT,
    BY_USER,
    WRITER,
)
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.limits import current_limits, under
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.timing.work_clock import within
from kohakuterrarium.utils.wording.carried import fault_text

refusal_of = deferred("kohakuterrarium.llm.recovery.refusal:refusal_of")
logger = get_logger(__name__)

_CALL_STOPPED = "The sub-agent was stopped before this call ended."
# Why its loop opens no turn.
NOT_BEGUN, OVER = "not begun", "over"
# The event by which the model reads the answers of commands.
FEEDBACK = "feedback"
_TOKENS = ("total_tokens", "prompt_tokens", "completion_tokens", "cached_tokens")


def _words_in(events: list[TriggerEvent]) -> int:
    """How many of ``events`` are messages of the user."""
    return sum(event.type == EventType.USER_INPUT for event in events)


def _signed(messages: list[Message], events: list[TriggerEvent]) -> list[Message]:
    """The ``messages`` that say ``events``, with who wrote them: the last is that of the
    user where the user said something, the others are KT's."""
    signed = _by_kt(messages)
    if signed and _words_in(events):
        signed[-1] = signed[-1].with_metadata(**{WRITER: BY_USER})
    return signed


def _by_kt(messages: list[Message]) -> list[Message]:
    return [
        one.with_metadata(**{WRITER: BY_KT}) if one.role == "user" else one
        for one in messages
    ]


class SubAgent:
    """A nested agent that works on one task and returns one result.

    ``host`` is the executor of its creature, ``policy`` what the creature's plugins
    say to its calls and ``side`` the user's conversation it belongs to, if any.
    ``store`` gives the session of the creature.
    """

    def __init__(
        self,
        config: SubAgentConfig,
        parent_registry: Registry,
        llm: LLMProvider,
        agent_path: Path | None = None,
        tool_format: str | None = None,
        plugin_manager: PluginManager | None = None,
        compact_manager: Any = None,
        snapshot: ContextSnapshot | None = None,
        *,
        side: Side | None = None,
        host: Executor | None = None,
        policy: ForkToolPolicy | None = None,
        known_files: KnownFiles | None = None,
        store: Callable[[], Any] = lambda: None,
    ):
        self.config = config
        self.llm = llm
        self.agent_path = agent_path
        self.plugins = plugin_manager
        self.compact_manager: Any = None
        # Makes one for a model that turns out to have a small context.
        self.new_compact_manager: Callable[[LLMProvider], Any] = lambda llm: None
        self.snapshot = snapshot
        self.side = side
        self.task_text = ""
        self.limits = current_limits()
        self.registry, self._missing_tools = self._own_tools(parent_registry)
        self._store = store

        # Told how each call starts and ends, and what the tokens add up to.
        self.on_tool_activity: Callable[..., None] | None = None
        # Told when something was said or done that is worth to be kept.
        self.on_checkpoint: Callable[[], None] | None = None
        # Hears a line for the user about this run, a dict like that of a ``file_note``.
        self.on_note: Callable[[dict[str, Any]], None] | None = None
        # A shared budget coordinates parent and child iteration limits when configured.
        self.iteration_budget: IterationBudget | None = None
        # Why it was asked to stop: empty when the user did, None when nobody has.
        self.stop_reason: str | None = None

        # Everything its own conversation and its creature's named.
        self.known_files = KnownFiles(
            lambda: self.conversation.get_messages(),
            lambda: None if self.executor.hands else self.executor.working_folder,
            known_files,
        )
        self.executor = ChildExecutor(
            config.name,
            host,
            plugins=plugin_manager,
            policy=policy,
            known_files=self.known_files,
            forked=snapshot is not None,
        )
        for name in self.registry.list_tools():
            self.executor.register_tool(self.registry.get_tool(name))
        self._host_agent = getattr(host, "_agent", None)
        self.controller = self._make_controller(tool_format or "bracket")
        self._use_compact_manager(compact_manager)
        self.loop = Loop(self, self.conversation, moves_on_message=False)
        self.loop.hold(NOT_BEGUN)
        self.controller.loop = self.loop
        self._inbox = EventInbox()
        self._inbox.use(self.loop)
        self.calls = ChildCalls(
            self.controller,
            self.executor,
            plugin_manager,
            self.plugin_context,
            self._tell,
        )
        self._wire_recovery()

        self._tries: Tries | None = None
        self._broken_answers = BrokenAnswers()
        self._new_model: Callable[[], LLMProvider | None] = lambda: None
        self._told_folder = ""
        self._said = SpokenText()
        self._command_answers = CommandAnswers()
        self._spent: dict[str, Any] = {**dict.fromkeys(_TOKENS, 0), **no_cost()}
        self._turns = 0
        self._began_at: float | None = None
        self._took: float | None = None
        self._listens = True
        # What the user said that is not in the conversation yet, and how much of it the
        # next messages there hold.
        self.unread: list[str] = []
        self._read = 0
        # Whether anything but results of its calls came since its last request.
        self._was_told = False
        # Whether its last answer has called something.
        self._called = False
        # What ends the run besides an answer without calls, and what its open calls say.
        self._ending: SubAgentResult | None = None
        self._call_stopped = _CALL_STOPPED

    # ── what it is made of ──────────────────────────────────────────

    def _own_tools(self, parent: Registry) -> tuple[Registry, list[str]]:
        """The tools of the config, and those of them that it does not get: the creature
        does not have them, or the user turned them off."""
        own, missing, off = Registry(), [], []
        own.hands = hands = parent.hands
        for name in self.config.tools:
            if tool := parent.get_tool(name):
                if hands is not None and not hands.runs(tool):
                    off.append(name)
                elif parent.is_tool_enabled(name):
                    own.register_tool(tool, origin=parent.get_origin(name))
                else:
                    off.append(name)
            elif name not in parent.left_out:
                missing.append(name)
        if missing:
            logger.warning(
                "Tools of a sub-agent not found",
                subagent=self.config.name,
                tools=missing,
            )
        return own, missing + off

    def _make_controller(self, tool_format: str) -> Controller:
        controller = Controller(
            self.llm,
            ControllerConfig(
                system_prompt="",
                include_job_status=False,
                include_tools_list=False,
                max_messages=0,
                tool_format=tool_format,
                tool_doc_mode=self._tool_doc_mode(),
                background_jobs=False,
            ),
            self.executor,
            self.registry,
        )
        creature = self._host_agent
        controller.conversation = Conversation()
        controller._context.agent_path = self.agent_path
        controller.plugins = self.plugins
        controller.known_files = self.known_files
        controller.shown_on = getattr(creature, "output_router", None)
        controller.make_file_reader = getattr(
            getattr(creature, "controller", None), "make_file_reader", None
        )
        if self.snapshot is not None:
            source = self.snapshot.provenance.get("session_path")
            controller.media_session_path = source
        return controller

    def _use_compact_manager(self, manager: Any) -> None:
        self.compact_manager = manager
        if manager is None:
            return
        manager._controller = self.controller
        manager._agent_name = self.config.name
        manager._plugins = self.plugins
        manager.on_used = self._add_spent
        self.controller.fit_context = manager.ensure_fits

    async def _learn_room(self) -> None:
        """Work for the context that the server of the model gives it now."""
        if callable(learn := getattr(self.llm, "learn_room", None)):
            await learn()
        if self.compact_manager is not None:
            self.compact_manager.follow_room(self.llm)
        elif (manager := self.new_compact_manager(self.llm)) is not None:
            self._use_compact_manager(manager)
            self._wire_recovery()

    @property
    def conversation(self) -> Conversation:
        return self.controller.conversation

    @property
    def audience(self) -> str:
        """Who reads the result: the ``controller`` of the creature or the ``user``."""
        return "controller" if self.side is None else "user"

    @property
    def inherited_message_count(self) -> int:
        """How many messages at the start are the creature's."""
        if self.side is not None and self.side.inherited is not None:
            return self.side.inherited
        return self.snapshot.count if self.snapshot else 0

    @property
    def is_running(self) -> bool:
        """Whether a message still reaches the model."""
        return self._listens

    def runs_on(self) -> dict[str, str]:
        """Its name and its model, as displays and records have them."""
        return {
            "subagent": self.config.name,
            "llm_name": getattr(self.llm, "_llm_identifier", "") or "",
            "model": identity(self.llm)[1],
        }

    def plugin_context(self) -> PluginContext:
        return PluginContext(
            agent_name=self.config.name,
            working_dir=self.executor.working_folder,
            model=identity(self.llm)[1],
            _host_agent=self,
        )

    # ── what others do with it ──────────────────────────────────────

    def push_message(self, content: str) -> bool:
        """Give the model a message with its next request; false when none comes any more.

        A line below it explains the names in it that lead to no file.
        """
        if not self._listens:
            return False
        if content:
            content = with_note(content, task_note(content, self.known_files))
            self.unread.append(content)
            self.post_event(create_user_input_event(content))
        return True

    def post_event(self, event: TriggerEvent) -> None:
        """Have the model read ``event`` with its next request."""
        self._inbox.put(EventEnvelope(event))

    def wait_at(
        self, desk: OutageDesk | None, new_model: Callable[[], LLMProvider | None]
    ) -> None:
        """Wait for silent services at the ``desk`` of the creature it works for.

        ``new_model`` gives its model anew when the creature's was changed.
        """
        self._new_model = new_model
        self._tries = desk.tries(self.config.name) if desk is not None else None

    async def take_late_messages(self) -> None:
        """Put what came too late for the last answer into the conversation."""
        late = self._inbox.envelopes()
        self._inbox.take_out(late)
        events = [env.event for env in late]
        said = _signed(self.controller.messages_of(events), events)
        self._read = _words_in(events)
        with self.conversation.one_change():
            for message in said:
                self.conversation.append_message(message)

    def words_are_read(self) -> None:
        """What the user said is in the conversation, as far as it was taken into it."""
        del self.unread[: self._read]
        self._read = 0

    def build_result(
        self,
        error: str | None = None,
        *,
        interrupted: bool = False,
        cancelled: bool = False,
        **metadata: Any,
    ) -> SubAgentResult:
        """The result of the run as it stands, with all it said and spent so far."""
        spent = dict(self._spent)
        tokens = {name: spent.pop(name) for name in _TOKENS}
        used = {"tools_used": list(self.calls.used), **self.runs_on()}
        return SubAgentResult(
            output=self._said.text.strip(),
            success=error is None,
            error=error,
            interrupted=interrupted,
            cancelled=cancelled,
            turns=self._turns,
            duration=self._duration(),
            cost=spent,
            metadata={**used, **metadata},
            **tokens,
        )

    def _duration(self) -> float:
        if self._took is not None:
            return self._took
        return time.monotonic() - self._began_at if self._began_at else 0.0

    # ── the run ─────────────────────────────────────────────────────

    async def run(self, task: str) -> SubAgentResult:
        """Work on ``task`` until the model has no more calls, a limit or a fault.

        Only a cancellation is raised, once every open call has ended.
        """
        self._began_at = time.monotonic()
        limit = self.config.timeout
        try:
            work = self._work(task)
            return await (within(work, limit) if limit > 0 else work)
        except asyncio.TimeoutError:
            logger.warning("Sub-agent timed out", subagent=self.config.name)
            return self.build_result(f"Timed out after {limit}s")
        finally:
            self._listens = False
            self._took = time.monotonic() - self._began_at
            self.executor.job_store.discard_outputs()

    async def _work(self, task: str) -> SubAgentResult:
        """The turn of the run; a stop or a fault in it leaves no call open."""
        try:
            self._begin(task)
            await self._learn_room()
            self.loop.let_go(NOT_BEGUN)
            if not self.loop.in_turn:
                self.loop.step(core.AskAgain())
            await self.loop.until_quiet()
        except asyncio.CancelledError:
            if self.stop_reason is not None:
                self._call_stopped = self.stop_reason
            self.loop.hold(OVER)
            self.loop.step(core.StopTurn())
            while self.loop.in_turn or self.loop.calls:
                try:
                    await self.loop.until_quiet()
                except asyncio.CancelledError:
                    continue
            raise
        except Exception as e:
            logger.error("Sub-agent failed", subagent=self.config.name, error=str(e))
            return self.build_result(self._why(e))
        return self._ending or self.build_result()

    def _why(self, exc: Exception) -> str:
        refusal = refusal_of(exc, self.llm)
        why = refusal.plain() if refusal is not None else fault_text(exc)
        back = self._tries.returns_at(exc) if self._tries is not None else None
        return f"{why}\nThe service answers again at {back}." if back else why

    def _begin(self, task: str) -> None:
        """Write what the model reads first: its instructions and the task."""
        self.task_text = task
        snapshot = self.snapshot
        self.controller.conversation = (
            snapshot.conversation() if snapshot else Conversation()
        )
        with under(self.limits):
            prompt = self._system_prompt()
        folder = self._new_folder()
        if snapshot is None:
            self.conversation.append("system", prompt)
            task = with_note(task, folder and f"[{folder}]")
        elif self.side is None or self.side.turn == 1:
            self._append(BY_KT, f"[Private context fork instructions]\n{prompt}")
        if self.side is None or not self.side.goes_on:
            self._append(BY_CREATURE if self.side is None else BY_USER, task)
        # The tools stay what they are, as the prompt does; a hidden one is refused.
        tools = self.controller.live_tool_schemas()
        self.controller.request_tools = lambda: tools
        self._checkpoint()

    def _append(self, writer: str, text: str) -> None:
        """Say ``text`` to the model, with who wrote it."""
        self.conversation.append("user", text, metadata={WRITER: writer})

    def _tool_doc_mode(self) -> str:
        """How much is said of each tool: as for the creature, but never with a word to
        look up what the sub-agent has no ``info`` for."""
        config = getattr(self._host_agent, "config", None)
        mode = getattr(config, "tool_doc_mode", DEFAULT_DOC_MODE)
        if mode == DOC_MODE_BRIEF and self.registry.get_tool("info") is None:
            return DEFAULT_DOC_MODE
        return mode

    def _system_prompt(self) -> str:
        prompt = aggregate_system_prompt(
            self.config.load_prompt(self.agent_path),
            self.registry,
            tool_format=self.controller.config.tool_format,
            tool_doc_mode=self.controller.config.tool_doc_mode,
            runtime_plugins=self.plugins,
            plugin_context=self.plugin_context(),
            visibility=self.controller.tool_visibility(),
            renderers=router_renderers(self.controller.shown_on),
            background_jobs=False,
        )
        if self._missing_tools:
            names = ", ".join(f"`{name}`" for name in self._missing_tools)
            prompt += (
                "\n\n## Unavailable Tools\n\n"
                f"The following tools were requested but are not available: {names}\n"
                "Do NOT attempt to call these tools. Work with what is available."
            )
        return prompt

    async def _stopped_before_request(self) -> StopTurn | None:
        """Ask its plugins and those of its creature whether the model may be asked."""
        of_creature = getattr(self._host_agent, "plugins", None)
        for plugins in (self.plugins, of_creature):
            if plugins is not None and (stop := await plugins.before_request()):
                return stop
        return None

    def _stopped(self, stop: StopTurn) -> SubAgentResult:
        said = f"Stopped: {stop.reason}; work may be incomplete."
        if self.side is not None:
            said = stop.reason
        return self.build_result(said, limit_reached="stopped", stop_parts=stop.parts)

    def _new_folder(self) -> str:
        """The line about the working folder when the model has not heard of it."""
        hands = self.executor.hands
        folder = hands.folder if hands else str(self.executor.working_folder)
        if folder == self._told_folder:
            return ""
        first, self._told_folder = not self._told_folder, folder
        if first and self.snapshot is not None:
            return ""
        if not works_in_folder(self.registry, self.registry.list_tools()):
            return ""
        place = getattr(self._host_agent, "place_note", "") if hands else system_line()
        return f"{working_folder_line(folder)} {place}".rstrip()

    def _budget_is_spent(self) -> SubAgentResult | None:
        """Take one iteration of the budget, or the result of a run without any left."""
        budget = self.iteration_budget
        try:
            if budget is not None:
                budget.consume(1)
        except BudgetExhausted as exc:
            return self.build_result(
                f"BudgetExhausted: {exc}",
                budget_exhausted=True,
                budget=budget.snapshot(),
            )
        return None

    # ── one answer of the model ─────────────────────────────────────

    async def write_messages(self, heard: Heard) -> Written:
        """The messages for what came since the last request."""
        read = [env.event for env in heard.events if env.internal]
        others = [env.event for env in heard.events if not env.internal]
        messages = result_messages(heard.ended)
        for event in read:
            messages.append(create_message("user", event.content))
        messages = _by_kt(messages)
        if others:
            self._was_told = True
            messages += _signed(self.controller.messages_of(others), others)
            self._read = _words_in(others)
        return Written(messages, [])

    async def ask_model(self, request: Request) -> None:
        """One request, unless the run has to end here.

        What was said is kept, also of an answer that broke off, and the calls it
        wrote out in full before that run.
        """
        try:
            self._checkpoint()
            if (ending := await self._ends_here()) is not None:
                self._ending = ending
                self.loop.hold(OVER)
                request.not_asked()
                return
            self._turns += 1
            self._said.part()
            await self._answer(request)
        except Exception as exc:
            logger.error("Sub-agent failed", subagent=self.config.name, error=str(exc))
            self._fail(exc)
            request.failed(self.controller.answer)

    async def _ends_here(self) -> SubAgentResult | None:
        """The result of a run that may not ask its model once more."""
        told, self._was_told = self._was_told, False
        stop = await self.calls.stopped_by_plugin()
        if stop is not None and not told:
            return self._stopped(stop)
        if 0 < self.config.max_turns <= self._turns:
            return self.build_result(
                f"Sub-agent reached its turn limit ({self.config.max_turns}); "
                "work may be incomplete.",
                limit_reached="max_turns",
            )
        if folder := self._new_folder():
            self._append(BY_KT, f"[{folder}]")
        if (spent := self._budget_is_spent()) is not None:
            return spent
        stop = await self._stopped_before_request()
        return self._stopped(stop) if stop is not None else None

    async def _answer(self, request: Request) -> None:
        """Send the conversation; its calls start as soon as they are written."""
        controller = self.controller
        controller.session_store = self._store()
        controller.on_said = request.said
        self.executor.begin_answer()
        self._called = False
        # The words of the answer; None stands for a call between them.
        words: list[str | None] = []
        try:
            async with aclosing(controller.run_once()) as events:
                async for event in events:
                    if isinstance(event, ToolCallEvent):
                        words.append(None)
                        wrote = event.raw
                        self._called = True
                        request.called(await self.calls.start(event), wrote)
                    elif isinstance(event, TextEvent):
                        words.append(event.text)
                        self._command_answers.spoke(event.text)
                    elif isinstance(event, CommandResultEvent):
                        self._command_answers.heard(event)
                    elif isinstance(event, AssistantImageEvent):
                        words += [None, await self._picture(event)]
            if self.on_note is not None and (note := converter_note(controller)):
                self.on_note({**note, "subagent": self.config.name})
            if controller.rewritten_answer is not None:
                words = [controller.words_of(controller.rewritten_answer)]
            self._count(controller._last_usage)
        except Exception as exc:
            if exc is not controller.model_fault:
                raise
            waits = self._tries is not None or self._called
            passes = waits and await may_go_on(self.llm, exc)
            if not (passes or self._broken_answers.may_go_on(exc)):
                raise
            request.failed(controller.answer, may_pass=True)
            return
        finally:
            for lost in take_lost_usage(self.llm):
                self._count(lost)
            for piece in words:
                self._said.part() if piece is None else self._said.add(piece)
        if self._tries is not None:
            self._tries.answered()
        text = "".join(piece for piece in words if piece)
        lost = self._broken_answers.answered(text, called=self._called)
        for to_read in filter(None, (lost, self._command_answers.take())):
            event = TriggerEvent(FEEDBACK, content=to_read)
            self._inbox.put(EventEnvelope(event, internal=True))
        request.done(controller.answer)
        self._checkpoint()

    async def wait_for_service(self) -> str:
        """Wait until the service may be asked again.

        With results of calls to read the model is asked at once, and so it is when it
        reads that its call or thought was cut.
        """
        fault = self.controller.model_fault
        if self._broken_answers.may_go_on(fault):
            self._append(BY_KT, self._broken_answers.tell(fault))
            return "time"
        if self._called:
            return "time"
        if self._tries is None or not await self._tries.again(fault, self.llm):
            self._fail(fault)
            return "gave_up"
        if self.controller.answer is not None:
            self._append(BY_KT, GO_ON_TEXT)
        await self._follow_model()
        return "time"

    def _fail(self, exc: Exception) -> None:
        """End the run because of ``exc``; its open calls are stopped."""
        self._ending = self.build_result(self._why(exc))
        self.loop.hold(OVER)
        for call in self.loop.calls:
            self.calls.stop(call, _CALL_STOPPED)

    def stopped_answer(self, text: str, call_ids: list[str]) -> Message | None:
        """What stays of an answer that was cut short."""
        return self.controller.stopped_answer(text, call_ids)

    # ── what its loop tells it ──────────────────────────────────────

    def stop_asking(self, task: "asyncio.Task[None]") -> None:
        request_cancellation(task)

    def stop_call(self, call: ModelCall) -> None:
        self.calls.stop(call, self._call_stopped)

    def call_ended(self, call: ModelCall, goes_on: bool) -> Message | None:
        """The answer to a call that its service has a name for."""
        return result_message(call) if call.call_id else None

    def queue_changed(self) -> None:
        """No message reaches the model any more once its only turn is over."""
        if NOT_BEGUN not in self.loop.holds and not self.loop.in_turn:
            self._listens = False

    async def end_turn(self, how: str) -> None:
        """The result is made by whoever waits for the run."""

    def turn_began(self) -> None: ...

    def let_go_of_turn(self, how: str) -> None: ...

    def event_settled(self, event: Any, how: str) -> None: ...

    async def _picture(self, picture: AssistantImageEvent) -> str:
        """The words that show a picture of the answer; empty when nothing keeps it."""
        if self._host_agent is None or picture.url.startswith("data:"):
            return ""
        await keep_answered_picture(self._host_agent, picture)
        about = " ".join((picture.revised_prompt or "").split())
        return f"![{about}]({picture.url})"

    async def _follow_model(self) -> None:
        """Go on with the model that the creature was switched to meanwhile."""
        new = self._new_model()
        if new is None:
            return
        self.llm = self.controller.llm = new
        if (manager := self.compact_manager) is not None:
            await manager.cancel()
            manager.use_model(fork_llm(new), getattr(new, "_profile_max_context", 0))
        self._wire_recovery()
        await self._learn_room()

    def _wire_recovery(self) -> None:
        """Keep the conversation in step with what the provider changes in a refused request."""
        if hasattr(self.llm, "on_context_repair"):
            self.llm.on_context_repair(self._repair_content)
        if hasattr(self.llm, "on_key_change"):
            self.llm.on_key_change(self._tell_key)
        # A provider shared with another host already reports to that host.
        if getattr(self.llm, "_emergency_drop_callbacks", None) != []:
            return
        self.llm.on_emergency_drop(
            lambda messages: apply_emergency_drop(self.conversation, messages)
        )
        if self.compact_manager is not None:
            self.llm._overflow_rescue = self.compact_manager.rescue_overflow

    def _tell_key(self, news: dict[str, Any]) -> None:
        if self.on_note is not None:
            self.on_note({**key_note(self.llm, news), "subagent": self.config.name})

    def _repair_content(self, repair: ContextRepair) -> None:
        changed = apply_context_repair(self.conversation, repair)
        if changed and repair.kind == "strip_media" and self.on_note is not None:
            note = picture_note(self.llm, changed, repair.reason)
            if self.side is not None:
                note["side"] = True
            self.on_note({**note, "subagent": self.config.name})

    # ── what others are told ────────────────────────────────────────

    def _checkpoint(self) -> None:
        if self.on_checkpoint is not None:
            self.on_checkpoint()

    def _tell(
        self, kind: str, tool: str, detail: str, extra: dict[str, Any] | None = None
    ) -> None:
        if self.on_tool_activity is not None:
            self.on_tool_activity(kind, tool, detail, extra)

    async def whole_cost(self) -> dict[str, float]:
        """What this run has cost so far, in the shape of ``llm.cost``."""
        return cost_fields(self._spent) or no_cost()

    def _count(self, used: dict[str, Any]) -> None:
        """Add what a request used, with its price, to what this run spent."""
        if used:
            self._add_spent({**used, **call_cost(self.llm, used)})

    def _add_spent(self, used: dict[str, Any]) -> None:
        spent = self._spent
        for name in _TOKENS:
            spent[name] += used.get(name) or 0
        if not used.get("total_tokens"):
            asked, answered = used.get("prompt_tokens"), used.get("completion_tokens")
            spent["total_tokens"] += (asked or 0) + (answered or 0)
        add_cost(spent, used)
        if spent["total_tokens"]:
            asked, answered = spent["prompt_tokens"], spent["completion_tokens"]
            detail = f"tokens: {asked} in, {answered} out"
            self._tell("token_update", "", detail, dict(spent))


__all__ = ["SubAgent"]
