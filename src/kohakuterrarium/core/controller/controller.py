"""One request to a model, from the conversation to the message of its answer."""

import asyncio
from contextlib import aclosing
from dataclasses import dataclass, field
from functools import partial
from typing import TYPE_CHECKING, Any, AsyncIterator, Awaitable, Callable

if TYPE_CHECKING:
    from kohakuterrarium.core.loop.host import Loop
    from kohakuterrarium.llm.base import ToolSchema

from kohakuterrarium.commands.base import Command, CommandResult
from kohakuterrarium.commands.read import (
    InfoCommand,
    JobsCommand,
    ReadCommand,
    WaitCommand,
)
from kohakuterrarium.core.compact.window import (
    answer_room,
    note_request,
    record_prompt_usage,
    sent_tokens,
)
from kohakuterrarium.core.controller.metrics import time_llm_call
from kohakuterrarium.core.controller.drafts import CallReports
from kohakuterrarium.core.controller.recovery import chat_with_recovery
from kohakuterrarium.core.controller.plugins import (
    register_controller_command,
    run_post_llm_call_chain,
)
from kohakuterrarium.core.controller.messages import (
    STOPPED,
    begin_assistant,
    end_assistant,
    incomplete_assistant,
    _merge_text_and_parts,
)
from kohakuterrarium.core.conversation.conversation import (
    Conversation,
    ConversationConfig,
)
from kohakuterrarium.core.events import EventType, TriggerEvent
from kohakuterrarium.core.controller.beside import message_marks
from kohakuterrarium.core.controller.context import (
    format_events_for_context,
    message_slips,
    split_results,
    tool_feedback_metadata,
)
from kohakuterrarium.core.given.reader import GivenFiles
from kohakuterrarium.core.given.unseen import without_pictures
from kohakuterrarium.core.jobs.executor import Executor
from kohakuterrarium.core.jobs.job import (
    JobResult,
    JobStatus,
    JobStore,
    not_named,
    still_running,
)
from kohakuterrarium.core.conversation.pinned import PinnedContext
from kohakuterrarium.core.conversation.mend import (
    call_names,
    is_empty_content,
    without_calls,
)
from kohakuterrarium.core.conversation.slips import beside_newest, slips_metadata
from kohakuterrarium.core.recovery.outage import may_go_on
from kohakuterrarium.core.registry import Registry
from kohakuterrarium.core.tools.gate import visible_catalog
from kohakuterrarium.core.tools.native_calls import read_native_calls
from kohakuterrarium.core.tools.output import materialize_image_part
from kohakuterrarium.core.tools.settle import body_arguments, settled_call
from kohakuterrarium.llm.base import LLMProvider
from kohakuterrarium.llm.media.played import as_taken, within_request
from kohakuterrarium.llm.message import (
    ContentPart,
    ImagePart,
    Message,
    TextPart,
    create_message,
    normalize_content_parts,
)
from kohakuterrarium.llm.senses import senses_of
from kohakuterrarium.llm.stream.calls import AnswerCalls
from kohakuterrarium.llm.stream.tool_progress import (
    ToolCallProgress,
    observe_tool_call_progress,
)
from kohakuterrarium.core.tools.schemas import (
    build_provider_native_tools,
    build_tool_schemas,
)
from kohakuterrarium.modules.tool.doc_mode import DEFAULT_DOC_MODE
from kohakuterrarium.modules.plugin.base import ToolVisibility
from kohakuterrarium.modules.tool.base import ToolInfo
from kohakuterrarium.parsing import (
    AssistantImageEvent,
    CommandEvent,
    CommandResultEvent,
    ParseEvent,
    ParserConfig,
    StreamParser,
    SubAgentCallEvent,
    TextEvent,
    ToolCallEvent,
)
from kohakuterrarium.parsing.format import BRACKET_FORMAT, XML_FORMAT
from kohakuterrarium.utils.timing.clock import elapsed
from kohakuterrarium.utils.limits import current_limits
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.wording.carried import fault_text

logger = get_logger(__name__)


def _schema_allowed(
    name: str, subagent_names: set[str], visibility: ToolVisibility
) -> bool:
    """Check one schema name against the applicable visibility category."""
    if name not in subagent_names:
        return visibility.allows_tool(name)
    allowed = visibility.allowed_subagents
    return allowed is None or name in allowed


@dataclass
class ControllerConfig:
    """Configure controller context, batching, retention, and tool parsing."""

    system_prompt: str = "You are a helpful assistant."
    include_job_status: bool = True
    include_tools_list: bool = True
    # Elide stale tool results only when the prompt is near the compact
    # threshold; with ample context the controller keeps full results so it
    # can reference what it read without re-running tools.
    elide_tool_results: bool = True
    max_messages: int = 50
    ephemeral: bool = False
    known_outputs: set[str] = field(default_factory=set)
    tool_format: str | None = None
    # Compaction can separate native calls from results; providers must not see
    # either half of such an orphaned exchange.
    tool_doc_mode: str = DEFAULT_DOC_MODE
    background_jobs: bool = True


@dataclass
class ControllerContext:
    """Expose controller runtime state to commands and handlers.

    The bootstrap layer supplies ``skills_registry`` and ``agent_path`` after
    construction because command documentation depends on the fully built agent.
    """

    controller: "Controller"
    job_store: JobStore
    registry: Registry
    skills_registry: Any | None = None
    agent_path: Any | None = None

    def get_job_status(self, job_id: str) -> JobStatus | None:
        """Get job status."""
        return self.job_store.get_status(job_id)

    def get_job_result(self, job_id: str) -> JobResult | None:
        """Get job result."""
        if self.controller.executor:
            return self.controller.executor.get_result(job_id)
        return self.job_store.get_result(job_id)

    def get_tool_info(self, tool_name: str) -> ToolInfo | None:
        """Get tool info."""
        return self.registry.get_tool_info(tool_name)


class Controller:
    """Has a model answer the conversation, and writes the messages it reads."""

    def __init__(
        self,
        llm: LLMProvider,
        config: ControllerConfig | None = None,
        executor: Executor | None = None,
        registry: Registry | None = None,
    ):
        """Initialize the controller with optional shared execution state."""
        self.llm = llm
        # The model of the last request: ``llm`` may be another one before it has answered.
        self.asked_llm = llm
        self.config = config or ControllerConfig()
        self.executor = executor
        self.registry = registry or Registry()
        self.limits = current_limits()

        # Conversation history (with limits from config)
        conv_config = ConversationConfig(
            max_messages=self.config.max_messages,
            keep_system=True,
        )
        # The loop of the agent, whose turns change the conversation.
        self.loop: "Loop | None" = None
        self._conversation = Conversation(conv_config)
        self.pinned = PinnedContext()

        # Token usage tracking
        self._last_usage: dict[str, int] = {}
        # The jobs the conversation lists as running, and the message before that list.
        self._jobs_told: set[str] = set()
        self._jobs_told_after: Any = None

        # The parent agent attaches this after construction so generated binary
        # content shares the graph's session lifecycle.
        self.session_store: Any = None

        self.given = GivenFiles(self)

        # Parser state is rebuilt lazily because tools and sub-agents may be
        # registered after controller construction.
        self._parser_config: ParserConfig | None = None
        self._parser: StreamParser | None = None

        # The agent injects optional collaborators after all modules are built.
        self.plugins: Any = None

        # Makes what reads an attached file for a creature that has no read tool.
        self.make_file_reader: Callable[[], Any] | None = None

        # Post-LLM rewrites use the same router as streamed output so attached
        # consumers observe a coherent assistant turn.
        self.output_router: Any = None
        # Whose displays decide which tools have a place to show; that router when None.
        self.shown_on: Any = None
        # What plugins made of the last answer; None when they left it as it was.
        self.rewritten_answer: str | None = None
        # The session whose pictures the messages name; the own one when None.
        self.media_session_path: str | None = None
        # Called before each LLM request so deferred prompt refreshes land between calls.
        self.before_llm_request: Callable[[], Awaitable[None]] | None = None
        # Opens a request at the ``SilenceDesk`` of the creature, given the provider.
        self.asks: Callable[[Any], Any] | None = None
        # Called once the messages of a request are settled, after any compaction.
        self.before_send: Callable[[], None] | None = None
        # Hears of each message with the ends of jobs that joins the conversation.
        self.record_told: Callable[..., None] | None = None
        # The tool list of the next request; without it, that of the visible catalog.
        self.request_tools: Callable[[], list[ToolSchema]] | None = None
        # Awaited before each LLM request so a context over the window is compacted.
        self.fit_context: Callable[[], Awaitable[None]] | None = None
        # The tool list of the request that is under way.
        self._sent_tools: list[ToolSchema] = []
        # Makes that request anew, for a model that refused a recording in it.
        self._remake: Callable[[], Awaitable[list[dict[str, Any]]]] | None = None
        # The estimated size of the last request to a model whose server told its context.
        self.sent_tokens = 0
        # When it went out and to which model, on a clock that nobody sets.
        self.elapsed: Callable[[], float] = elapsed
        self.sent_at: float | None = None
        self.sent_to: Any = None
        # The marks of the messages that request had, see ``message_marks``.
        self.sent_marks: list[int] = []
        # The tools in it that run at the provider.
        self.sent_native: list[Any] = []
        self._measured_prompt: Any = None
        # The answer to the last request, or what stays of one that broke off.
        self.answer: Message | None = None
        # What a stop left of an answer, until the outputs have heard of it.
        self._cut_answer = ""
        # Not set while the session knows an answer that the conversation has not.
        self.answer_stands = asyncio.Event()
        self.answer_stands.set()
        # Hears each piece of the text of an answer as it comes.
        self.on_said: Callable[[str], None] = lambda piece: None

        # Injections remain pending until the next round so every pre-LLM hook
        # receives the same augmented message list.
        self._pending_injections: list[dict] = []
        # The error that ended the last model request, if one did.
        self.model_fault: Exception | None = None
        # Whether the turn has to repeat it at once, for its provider may not.
        self.repeat_is_due = False
        # The length of the conversation when a request without any answer is sent
        # again as it was: its round has begun already.
        self.round_begun_at: int | None = None

        # Job store (shared with executor if provided)
        if executor:
            self.job_store = executor.job_store
        else:
            self.job_store = JobStore()

        # Commands
        self._commands: dict[str, Command] = {
            "read_job": ReadCommand(),
            "info": InfoCommand(),
            "jobs": JobsCommand(),
            "wait": WaitCommand(),
        }

        # Context for commands
        self._context = ControllerContext(
            controller=self,
            job_store=self.job_store,
            registry=self.registry,
        )

        # Setup system prompt
        self._setup_system_prompt()

    def _settled(self, event: Any) -> Any:
        """A call of the model as its tool takes it."""
        folder = self.executor.working_folder if self.executor else None
        return settled_call(event, self.registry, folder)

    def _get_parser(self) -> StreamParser:
        """Build a parser from the registry's current callable surface."""
        known_tools = self.registry.callable_names()
        known_subagents = set(self.registry.list_subagents())

        # Resolve tool format for parser
        fmt = self.config.tool_format
        tool_format = BRACKET_FORMAT  # default
        if fmt == "xml":
            tool_format = XML_FORMAT

        self._parser_config = ParserConfig(
            known_tools=known_tools,
            known_subagents=known_subagents,
            known_outputs=self.config.known_outputs,
            tool_format=tool_format,
            known_commands=set(self._commands.keys()),
            content_arg_map=body_arguments(self.registry),
        )
        return StreamParser(self._parser_config)

    def words_of(self, answer: str) -> str:
        """``answer`` without the calls and commands that a text format writes in it."""
        if self._is_native_mode:
            return answer
        parser = self._get_parser()
        events = [*parser.feed(answer), *parser.flush()]
        return "".join(event.text for event in events if isinstance(event, TextEvent))

    @property
    def _is_native_mode(self) -> bool:
        """Check if using native API tool calling."""
        return self.config.tool_format == "native"

    def tool_visibility(self) -> ToolVisibility | None:
        """Collect plugin restrictions and renderer availability for this request."""
        return visible_catalog(
            self.registry,
            getattr(self, "plugins", None),
            self.shown_on or getattr(self, "output_router", None),
        )

    def registered_tool_schemas(self) -> "list[ToolSchema]":
        """The schemas of every registered tool and sub-agent, hidden ones included."""
        visibility = self.tool_visibility()
        return build_tool_schemas(
            self.registry,
            tool_doc_mode=self.config.tool_doc_mode,
            background_jobs=self.config.background_jobs,
            hidden=visibility.hidden_tools if visibility else frozenset(),
        )

    def live_tool_schemas(self) -> "list[ToolSchema]":
        """The schemas of what the model may call now; empty for a text format."""
        return self._get_native_tool_schemas() if self._is_native_mode else []

    def _request_schemas(self) -> "list[ToolSchema]":
        """The schemas the next request carries; empty for a text format."""
        if self.request_tools is not None:
            return self.request_tools()
        return self.live_tool_schemas()

    def renew_request_tools(self) -> None:
        """Give the request under way the tools of a prompt built anew."""
        self._sent_tools[:] = self._request_schemas()

    def _get_native_tool_schemas(self) -> "list[ToolSchema]":
        """Build callable schemas, applying the visible tool catalog."""
        schemas = self.registered_tool_schemas()
        visibility = self.tool_visibility()
        if visibility is None:
            return schemas
        subagent_names = set(self.registry.list_subagents())
        return [
            schema
            for schema in schemas
            if _schema_allowed(schema.name, subagent_names, visibility)
        ]

    def _get_provider_native_tools(self) -> list:
        """Collect tools the active provider should translate into
        wire-format built-in tool specs. See
        :func:`build_provider_native_tools`."""
        tools = build_provider_native_tools(self.registry)
        visibility = self.tool_visibility()
        if visibility is None:
            return tools
        return [tool for tool in tools if visibility.allows_tool(tool.tool_name)]

    def _setup_system_prompt(self) -> None:
        """Setup initial system prompt."""
        prompt_parts = [self.config.system_prompt]

        # Add tool list
        if self.config.include_tools_list:
            tools_prompt = self.registry.get_tools_prompt()
            if tools_prompt:
                prompt_parts.append(tools_prompt)

        # Join and add to conversation
        full_prompt = "\n\n".join(prompt_parts)
        self.conversation.append("system", full_prompt)

    def _build_turn_context(
        self, events: list[TriggerEvent]
    ) -> tuple[str | list[ContentPart], str]:
        """Build user content; combined_text is only for empty-input detection."""
        job = self._job_list(events) if self.config.include_job_status else ""
        content = format_events_for_context(events)
        if isinstance(content, str):
            combined = "\n\n".join([job, content] if job else [content])
            return combined, combined
        parts: list[ContentPart] = ([TextPart(text=job)] if job else []) + list(content)
        combined = "\n\n".join(p.text for p in parts if isinstance(p, TextPart))
        return parts, combined

    def _job_list(self, events: list[TriggerEvent]) -> str:
        """The running jobs, where the conversation does not name each of them yet.

        Whoever says something new gets the list as it is then, without those that
        a result behind the newest answer names.
        """
        jobs = self.job_store.under_way()
        running = {job.job_id for job in jobs}
        messages = self.conversation.get_messages()
        kept = any(one.is_same(self._jobs_told_after) for one in reversed(messages))
        if (
            running <= self._jobs_told
            and kept
            and all(event.type == EventType.TOOL_COMPLETE for event in events)
        ):
            return ""
        self._jobs_told = running
        self._jobs_told_after = messages[-1] if messages else None
        return still_running(not_named(jobs, messages))

    def _chat_with_recovery(
        self, messages: list[dict], **kwargs: Any
    ) -> AsyncIterator[str]:
        """Bind this controller's output router and limits to its model request."""
        self.asked_llm = self.llm
        kwargs["limits"] = self.limits
        kwargs["media_session_path"] = self.media_session_path or getattr(
            self.session_store, "path", None
        )
        kwargs.setdefault("reports", CallReports(self.output_router, self.registry))
        kwargs["remake"] = self._remake
        kwargs["asks"] = self.asks and partial(self.asks, self.llm)
        return chat_with_recovery(self.llm, self.output_router, messages, **kwargs)

    def stopped_answer(self, text: str, call_ids: list[str]) -> Message | None:
        """What stays of an answer that was cut short after ``text`` and the calls of
        ``call_ids``; None when that is nothing."""
        if self.model_fault is not None:
            return self.answer
        if (answer := self.answer) is not None:
            left = [name for name in call_names(answer) if name not in call_ids]
            return without_calls(answer, left) if left else answer
        self._cut_answer = text.strip() and text
        return create_message("assistant", text) if self._cut_answer else None

    async def tell_cut_answer(self) -> None:
        """Tell the outputs of an answer that a stop cut short, in the words that the
        conversation keeps of it."""
        if text := self._cut_answer:
            self._cut_answer = ""
            self.answer = create_message("assistant", text, metadata={STOPPED: True})
            await self._tell_answer()

    async def _tell_answer(self) -> None:
        if self.output_router is not None:
            self.answer_stands.clear()
        await end_assistant(self)

    async def _note_fault(
        self, content: str, exc: Exception, *, called: bool = False
    ) -> None:
        """Keep what an answer said, and that it ``called``, before it failed with ``exc``."""
        self.model_fault = exc
        goes_on = await may_go_on(self.llm, exc)
        self.answer = incomplete_assistant(content, exc, called=called, goes_on=goes_on)
        await self._tell_answer()

    async def _run_native_completion(
        self, messages: list[dict], tool_schemas: "list[ToolSchema]"
    ) -> AsyncIterator[ParseEvent]:
        """
        Run LLM in native tool-calling mode.

        Streams text chunks as TextEvents, makes the message of the answer
        with its native tool calls, and yields ToolCallEvent/SubAgentCallEvent
        for each of them.
        """
        assistant_content = ""

        self.sent_native = provider_native_tools = self._get_provider_native_tools()

        with time_llm_call(self.llm):
            try:
                async with aclosing(
                    self._chat_with_recovery(
                        messages,
                        stream=True,
                        tools=tool_schemas or None,
                        provider_native_tools=provider_native_tools or None,
                    )
                ) as stream:
                    async for chunk in stream:
                        assistant_content += chunk
                        if chunk:
                            self.on_said(chunk)
                            yield TextEvent(text=chunk)
            except Exception as exc:
                await self._note_fault(assistant_content, exc)
                raise
        self._log_token_usage()

        # Materialize binary output before recording it so the conversation
        # remains small and later readers use stable session URLs.
        structured_parts = self._collect_structured_assistant_parts()
        for part in structured_parts:
            if isinstance(part, ImagePart):
                yield AssistantImageEvent(
                    url=part.url,
                    detail=part.detail,
                    source_type=part.source_type,
                    source_name=part.source_name,
                    revised_prompt=getattr(part, "revised_prompt", None),
                )

        # Extract native tool calls from LLM response
        native_calls = (
            self.llm.last_tool_calls if hasattr(self.llm, "last_tool_calls") else []
        )

        # Some providers require opaque reasoning state to round-trip on the
        # next request, including completions that contain no tool call.
        extra_fields = getattr(self.llm, "last_assistant_extra_fields", {}) or {}
        final_content = _merge_text_and_parts(assistant_content, structured_parts)
        pending_native_events: list[ParseEvent] = []

        calls, extra_fields = read_native_calls(
            native_calls, self.conversation, self.registry, extra_fields
        )
        known_subagents = set(self.registry.list_subagents())
        for call in calls:
            logger.info(
                "Native tool call",
                tool_name=call.name,
                tool_args=call.arguments[:100],
            )
            kind = SubAgentCallEvent if call.name in known_subagents else ToolCallEvent
            event = kind(
                name=call.name,
                args={**call.args, "_tool_call_id": call.id},
                raw=call.arguments,
                fault=call.fault,
            )
            pending_native_events.append(self._settled(event))
        self.answer = create_message(
            "assistant",
            normalize_content_parts(final_content),
            extra_fields=extra_fields,
            tool_calls=[call.announced() for call in calls] or None,
        )
        for event in pending_native_events:
            yield event

    def _collect_structured_assistant_parts(self) -> list[ContentPart]:
        """Materialize structured content captured by the provider.

        Inline images move into session artifacts and receive stable served URLs;
        providers without structured output produce an empty list.
        """
        source = getattr(self.llm, "last_assistant_content_parts", None)
        if source is None:
            return []
        materialized: list[ContentPart] = []
        for part in source:
            if isinstance(part, ImagePart):
                rewritten = materialize_image_part(
                    part,
                    getattr(self, "session_store", None),
                    subdir="generated_images",
                    stem_hint=part.source_name,
                    elide_without_store=False,
                )
                materialized.append(
                    rewritten if isinstance(rewritten, ImagePart) else part
                )
            else:
                materialized.append(part)
        return materialized

    async def _run_text_completion(
        self, messages: list[dict]
    ) -> AsyncIterator[ParseEvent]:
        """
        Run LLM in custom text format mode.

        Creates a stream parser, feeds chunks through it, handles
        CommandEvents inline (yielding CommandResultEvent), and yields
        all other ParseEvents. Flushes the parser at end of stream.

        After this generator completes, self._last_assistant_content
        holds the full assistant text for conversation append.
        """
        self._parser = self._get_parser()
        reports = CallReports(self.output_router, self.registry)
        progress, calls = ToolCallProgress(), 0
        of_answer = AnswerCalls()
        assistant_content = ""

        self.sent_native = provider_native_tools = self._get_provider_native_tools()

        with time_llm_call(self.llm):
            try:
                async with aclosing(
                    self._chat_with_recovery(
                        messages,
                        stream=True,
                        provider_native_tools=provider_native_tools or None,
                        reports=reports,
                        calls=of_answer,
                    )
                ) as stream:
                    async for chunk in stream:
                        assistant_content += chunk
                        self.on_said(chunk)

                        for event in self._parser.feed(chunk):
                            if isinstance(event, CommandEvent):
                                text, result_event = await self._execute_command_inline(
                                    event
                                )
                                assistant_content += text
                                self.on_said(text)
                                yield result_event
                            elif isinstance(event, ToolCallEvent):
                                calls += 1
                                reports.finish()
                                of_answer.begun = True
                                yield self._settled(event)
                            elif isinstance(event, SubAgentCallEvent):
                                of_answer.begun = True
                                yield self._settled(event)
                            else:
                                yield event
                        await self._report_open_call(reports, progress, calls)
            except Exception as exc:
                for event in self._parser.flush():
                    if isinstance(event, TextEvent):
                        yield event
                self.repeat_is_due = of_answer.repeat_is_due
                await self._note_fault(assistant_content, exc, called=of_answer.begun)
                raise
            # Flush remaining parser state
            for event in self._parser.flush():
                if isinstance(event, CommandEvent):
                    text, result_event = await self._execute_command_inline(event)
                    assistant_content += text
                    self.on_said(text)
                    yield result_event
                elif isinstance(event, ToolCallEvent | SubAgentCallEvent):
                    yield self._settled(event)
                else:
                    yield event

        self._last_assistant_content = assistant_content

    async def _report_open_call(
        self, reports: CallReports, progress: ToolCallProgress, index: int
    ) -> None:
        """Show what the call the parser is inside of has written so far."""
        name, size = self._parser.open_tool()
        if name and reports.wants_text(name):
            with observe_tool_call_progress(reports.report, reports.wants_text):
                await progress.update(index, name, size, self._parser.open_arguments)

    async def _execute_command_inline(
        self, event: CommandEvent
    ) -> tuple[str, CommandResultEvent]:
        """
        Execute a command event inline during text completion.

        Returns:
            Tuple of (text to append to assistant_content,
            CommandResultEvent to yield to caller).
        """
        result = await self._handle_command(event)
        if result.content:
            return (
                f"\n{result.content}\n",
                CommandResultEvent(command=event.command, content=result.content),
            )
        elif result.error:
            return (
                f"\n[Command Error: {result.error}]\n",
                CommandResultEvent(command=event.command, error=result.error),
            )
        return ("", CommandResultEvent(command=event.command))

    def _log_token_usage(self) -> None:
        """Extract and log token usage from the last LLM completion."""
        usage = self.llm.last_usage if hasattr(self.llm, "last_usage") else {}
        self._last_usage = {}
        if usage:
            self._last_usage = usage
            logger.info(
                "Token usage",
                prompt_tokens=usage.get("prompt_tokens", 0),
                completion_tokens=usage.get("completion_tokens", 0),
                total_tokens=usage.get("total_tokens", 0),
            )

    async def _request(
        self, injected: list[Any], tool_schemas: "list[ToolSchema]"
    ) -> list[dict[str, Any]]:
        """The messages to send, with what plugins and others add to this request."""
        messages = beside_newest(await self.request_messages(), injected)
        if not self.plugins:
            return messages
        return await self.plugins.run_pre_hooks(
            "pre_llm_call",
            messages,
            model=getattr(self.llm, "model", ""),
            tools=tool_schemas if self._is_native_mode else None,
        )

    async def request_messages(self) -> list[dict[str, Any]]:
        """The conversation as the present model gets it: with its pins, texts that fit
        its context, and each given file, picture and recording as that or as what stands
        for it. The results of its answer get the room that this leaves."""
        await self.given.fit(self.conversation)
        if self.executor is not None:
            self.executor.answer_room = answer_room(self)
        messages = self.pinned.apply(
            self.conversation.to_messages(
                slips=True, known_names=self.registry.known_names()
            )
        )
        messages = await self.given.resolved(messages)
        senses = senses_of(self.llm)
        messages = as_taken(messages, senses.played, pictures=senses.pictures)
        messages = within_request(messages)
        if senses.pictures:
            return messages
        return await asyncio.to_thread(without_pictures, messages, self.session_store)

    async def run_once(self) -> AsyncIterator[ParseEvent]:
        """
        Have the model answer the conversation as it stands.

        Yields:
            ParseEvents as they are detected in the LLM output. ``answer`` has the
            message then, which is not in the conversation yet.
        """
        self.model_fault = self.answer = self.rewritten_answer = None
        self._cut_answer = ""
        self.repeat_is_due = False
        if self.before_llm_request is not None:
            await self.before_llm_request()
        await self.given.settle(self.conversation)
        if self.fit_context is not None:
            await self.fit_context()
        if self.before_send is not None:
            self.before_send()
        note_request(self)
        # They belong to this request only, so they stand beside its newest message.
        injected, self._pending_injections = self._pending_injections, []
        tool_schemas = self._sent_tools = list(self._request_schemas())
        self._remake = partial(self._request, injected, tool_schemas)
        messages = await self._remake()
        self.sent_marks = message_marks(messages)

        self.sent_tokens = sent_tokens(self.llm, messages, tool_schemas)
        logger.info("Generating response...")
        self._last_usage = {}

        await begin_assistant(self)

        if self._is_native_mode:
            native = self._run_native_completion(messages, tool_schemas)
            async with aclosing(native) as events:
                async for event in events:
                    yield event
        else:
            try:
                async with aclosing(self._run_text_completion(messages)) as events:
                    async for event in events:
                        yield event
            finally:
                self._log_token_usage()
            structured = self._collect_structured_assistant_parts()
            for part in structured:
                if isinstance(part, ImagePart):
                    yield AssistantImageEvent(
                        url=part.url,
                        detail=part.detail,
                        source_type=part.source_type,
                        source_name=part.source_name,
                        revised_prompt=getattr(part, "revised_prompt", None),
                    )
            said = _merge_text_and_parts(self._last_assistant_content, structured)
            self.answer = create_message(
                "assistant",
                normalize_content_parts(said),
                extra_fields=(
                    getattr(self.llm, "last_assistant_extra_fields", {}) or {}
                ),
            )

        record_prompt_usage(self, self.answer, self._last_usage)

        if self.plugins:
            await run_post_llm_call_chain(self, messages)
        await self._tell_answer()

    @property
    def conversation(self) -> Conversation:
        """What the model reads; a running turn goes on with one that is set here."""
        return self._conversation

    @conversation.setter
    def conversation(self, conversation: Conversation) -> None:
        watcher = self._conversation.watcher
        self._conversation.watch(None)
        self._conversation = conversation
        conversation.watch(watcher)
        if self.loop is not None:
            self.loop.join(conversation)

    def messages_of(
        self, events: list[TriggerEvent], origin: dict[str, Any] | None = None
    ) -> list[Message]:
        """The messages by which the model reads ``events``: one for all that are said
        together, and one ahead of it for the results of jobs that came with them.

        None for events that say nothing: the model goes on from what is there, as for
        an answer that is made anew. ``origin`` is the turn and branch it is written on.
        """
        results, others = split_results(events)
        # Results that came with something else are a message of their own.
        said = format_events_for_context(others) if results and others else ""
        apart = not is_empty_content(said)
        user_content, combined_text = self._build_turn_context(
            results if apart else events
        )
        # An empty user message would corrupt provider turn ordering.
        says_nothing = (
            isinstance(user_content, str)
            and not combined_text.strip()
            and (self._is_native_mode or all(e.type == "tool_complete" for e in events))
        ) or any(
            e.type == "user_input"
            and e.context.get("rerun")
            and not e.context.get("edited")
            for e in events
        )
        if says_nothing:
            return []
        written = []
        if apart:
            told = create_message(
                "user",
                normalize_content_parts(user_content),
                metadata={"origin_known": False, **tool_feedback_metadata(results)},
            )
            self._record_results(told, results, ahead=True)
            written.append(told)
            events, user_content = others, said
        metadata = slips_metadata(message_slips(events, user_content))
        # Pure tool-feedback rounds are tagged so their results can
        # be elided once the round is no longer the latest.
        if all(e.type == EventType.TOOL_COMPLETE for e in events):
            metadata |= tool_feedback_metadata(events)
        metadata |= origin or {}
        message = create_message(
            "user", normalize_content_parts(user_content), metadata=metadata
        )
        if results and not apart:
            self._record_results(message, results)
        return [*written, message]

    def _record_results(
        self, message: Message, results: list[TriggerEvent], *, ahead: bool = False
    ) -> None:
        if self.record_told is None:
            return
        # The results of one round of calls in the text come as one event.
        named = [event.context for event in results if "jobs" in event.context]
        jobs = [e.job_id for e in results if e.job_id and "jobs" not in e.context]
        self.record_told(
            message,
            jobs=[*jobs, *(job for one in named for job in one["jobs"])],
            running=[job for one in named for job in one.get("running", ())],
            ahead=ahead,
        )

    def register_command(
        self, command_name: str, cmd: Command, override: bool = False
    ) -> None:
        """Register a ``##name##`` controller command."""
        register_controller_command(self, command_name, cmd, override=override)

    async def _handle_command(self, event: CommandEvent) -> CommandResult:
        """Handle a framework command."""
        command = self._commands.get(event.command)
        if command is None:
            logger.warning("Unknown command", command=event.command)
            return CommandResult(error=f"Unknown command: {event.command}")

        logger.info("Executing command: %s", event.command)
        try:
            result = await command.execute(event.args, self._context)
        except Exception as exc:
            logger.warning("Command failed", command=event.command, exc_info=True)
            return CommandResult(error=fault_text(exc))
        logger.debug(
            "Command result", command=event.command, has_content=bool(result.content)
        )
        return result

    def get_job_status(self, job_id: str) -> JobStatus | None:
        """Get job status."""
        return self.job_store.get_status(job_id)

    def flush(self) -> None:
        """
        Clear conversation history (keep system prompt only).

        Used in ephemeral mode after completing an interaction.
        """
        self.conversation.clear(keep_system=True)
        logger.debug("Controller flushed (ephemeral mode)")

    @property
    def is_ephemeral(self) -> bool:
        """Check if controller is in ephemeral mode."""
        return self.config.ephemeral
