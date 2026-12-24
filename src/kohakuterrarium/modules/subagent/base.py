"""Run nested agents with isolated conversations and limited tool access."""

import asyncio
from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from kohakuterrarium.core.agent.turn.budget_recovery import (
    apply_context_repair,
    apply_emergency_drop,
    picture_note,
)
from kohakuterrarium.core.budget import (
    BudgetExhausted,
    IterationBudget,
)
from kohakuterrarium.core.compact.window import (
    context_head,
    record_prompt_usage,
    rescue_overflow,
)
from kohakuterrarium.core.conversation.conversation import Conversation
from kohakuterrarium.core.conversation.context_snapshot import ContextSnapshot
from kohakuterrarium.llm.media.reference import session_media_scope, store_media_scope
from kohakuterrarium.core.jobs.executor import Executor
from kohakuterrarium.core.jobs.job import USER_STOPPED
from kohakuterrarium.core.known_files.handover import task_note, with_note
from kohakuterrarium.core.metrics_hook import observe_usage
from kohakuterrarium.core.outage import GO_ON_TEXT, OutageDesk, Tries
from kohakuterrarium.core.registry import Registry
from kohakuterrarium.core.spoken import SpokenText
from kohakuterrarium.core.tools.native_calls import read_native_calls
from kohakuterrarium.core.tools.output import (
    cut_error,
    RECORDED_TOOLS,
    discard_raw_output_file,
    normalize_tool_output,
    render_content_text,
)
from kohakuterrarium.core.tools.text_arguments import body_arguments, decode_tool_call
from kohakuterrarium.llm.base import LLMProvider, fork_llm
from kohakuterrarium.llm.cost import add_cost, call_cost, no_cost
from kohakuterrarium.llm.message import ContentPart, ImagePart, TextPart
from kohakuterrarium.llm.recovery.context_repair import ContextRepair
from kohakuterrarium.llm.recovery.outage import passing_fault
from kohakuterrarium.llm.stream.closing import closed_after
from kohakuterrarium.llm.tools.build import build_tool_schemas
from kohakuterrarium.llm.usage import take_lost_usage
from kohakuterrarium.modules.plugin.base import (
    BasePlugin,
    PluginBlockError,
    PluginContext,
)
from kohakuterrarium.modules.plugin.calls import CallEnd, StopTurn
from kohakuterrarium.modules.plugin.manager.manager import PluginManager
from kohakuterrarium.modules.subagent.config import SubAgentConfig
from kohakuterrarium.modules.subagent.model_resolve import release_forked_llm
from kohakuterrarium.modules.subagent.result import (  # noqa: F401
    SUBAGENT_FRAMEWORK_HINTS,
    SubAgentJob,
    SubAgentResult,
    build_subagent_framework_hints,
)
from kohakuterrarium.modules.tool.base import BaseTool
from kohakuterrarium.modules.tool.media_policy import resolve_media_policy
from kohakuterrarium.parsing import ParserConfig, StreamParser, TextEvent, ToolCallEvent
from kohakuterrarium.parsing.format import BRACKET_FORMAT, XML_FORMAT, ToolCallFormat
from kohakuterrarium.prompt.aggregator import (
    aggregate_system_prompt,
    works_in_folder,
)
from kohakuterrarium.prompt.framework_hints import working_folder_line
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.limits import current_limits, under
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.text import fault_text
from kohakuterrarium.utils.work_clock import within

refusal_of = deferred("kohakuterrarium.llm.recovery.refusal:refusal_of")
logger = get_logger(__name__)


@dataclass
class _BrokenAnswer:
    """What a model had said when its service failed."""

    text: str
    output: list[str]


class SubAgent:
    """Run a nested controller whose tools and output routing are constrained."""

    def __init__(
        self,
        config: SubAgentConfig,
        parent_registry: Registry,
        llm: LLMProvider,
        agent_path: Any = None,
        tool_format: str | None = None,
        plugin_manager: PluginManager | None = None,
        compact_manager: Any = None,
        snapshot: ContextSnapshot | None = None,
        audience: str = "controller",
        continuation: bool = False,
    ):
        self.config = config
        self._snapshot = snapshot
        self._audience = audience
        self._continuation = continuation
        self._task_text = ""
        self._inherited_message_count = len(snapshot.messages) if snapshot else 0
        self.parent_registry = parent_registry
        self.llm = llm
        self.agent_path = agent_path
        self.tool_format = tool_format
        self.plugins = plugin_manager
        self._plugin_manager = plugin_manager
        self.compact_manager = compact_manager
        if self.compact_manager is not None:
            self.compact_manager._controller = self
            self.compact_manager.on_used = self._count_tokens
            self.compact_manager._llm = self.compact_manager._llm or self.llm
            self.compact_manager._agent_name = config.name

        self.on_tool_activity: Any = None
        self.on_checkpoint: Any = None
        # Hears a line for the user about this run, a dict like that of a ``file_note``.
        self.on_note: Callable[[dict[str, Any]], None] | None = None
        self._fork_policy: Any = None
        self._usage_offset: dict[str, int] = {}

        self._build_tool_context: Any = None
        # Where its tools work now; the parent may move while it runs.
        self.working_folder: Callable[[], Any] = lambda: None
        self._told_folder: str = ""
        # Everything its own conversation and its parent's named.
        self.known_files: Any = None

        self._session_store: Any = None
        self._parent_name: str = ""
        self._run_index: int = 0
        self._job_id: str = ""

        # A shared budget coordinates parent and child iteration limits when configured.
        self.iteration_budget: IterationBudget | None = None

        self.limits = current_limits()
        self.registry = self._create_limited_registry()

        self.executor = Executor()
        for tool_name in self.registry.list_tools():
            tool = self.registry.get_tool(tool_name)
            if tool:
                self.executor.register_tool(tool)

        self.conversation = Conversation()

        self._measured_prompt: Any = None
        self._wire_recovery()

        # Messages are admitted between turns without changing task completion semantics.
        self._inbox: asyncio.Queue = asyncio.Queue()
        self._tries: Tries | None = None
        self._new_model: Callable[[], LLMProvider | None] = lambda: None
        self._broken_answer: _BrokenAnswer | None = None

        self._total_tokens = 0
        self._prompt_tokens = 0
        self._completion_tokens = 0
        self._cached_tokens = 0
        self._cost = no_cost()

        self._is_native = tool_format == "native"
        parser_tool_format = self._resolve_parser_format(tool_format)

        self._parser_config = ParserConfig(
            known_tools=self.registry.callable_names(),
            tool_format=parser_tool_format,
            content_arg_map=body_arguments(self.registry),
        )
        self._parser = StreamParser(self._parser_config)

        self._running = False
        self._ended_calls: list[CallEnd] = []
        self._cancelled = False
        self.cancel_reason = ""
        self._tools_used: list[str] = []
        self._saved = False
        self._start_time: datetime | None = None
        self._turns = 0

        logger.debug(
            "SubAgent created",
            subagent_name=config.name,
            tools=config.tools,
            tool_format=tool_format or "bracket",
        )

    def _wire_recovery(self) -> None:
        """Keep the conversation in step with what the provider changes in a refused request."""
        if hasattr(self.llm, "on_context_repair"):
            self.llm.on_context_repair(self._repair_content)
        # A provider shared with another host already reports to that host.
        if getattr(self.llm, "_emergency_drop_callbacks", None) != []:
            return
        self.llm.on_emergency_drop(
            lambda messages: apply_emergency_drop(self.conversation, messages)
        )
        manager = self.compact_manager
        if manager is not None:
            self.llm._overflow_rescue = lambda: rescue_overflow(manager, self)

    def _repair_content(self, repair: ContextRepair) -> None:
        changed = apply_context_repair(self.conversation, repair)
        if changed and repair.kind == "strip_media" and self.on_note is not None:
            note = picture_note(self.llm, changed, repair.reason)
            if self._audience == "user":
                note["side"] = True
            self.on_note({**note, "subagent": self.config.name})

    @staticmethod
    def _resolve_parser_format(tool_format: str | None) -> ToolCallFormat:
        """Resolve a tool_format string to a ToolCallFormat instance."""
        match tool_format:
            case "xml":
                return XML_FORMAT
            case "native" | None | "bracket":
                return BRACKET_FORMAT
            case _:
                return BRACKET_FORMAT

    def _create_limited_registry(self) -> Registry:
        """Create registry with only allowed tools."""
        limited = Registry()
        self._missing_tools: list[str] = []

        for tool_name in self.config.tools:
            tool = self.parent_registry.get_tool(tool_name)
            if tool:
                limited.register_tool(
                    tool, origin=self.parent_registry.get_origin(tool_name)
                )
            elif tool_name not in self.parent_registry.left_out:
                self._missing_tools.append(tool_name)
                logger.warning(
                    "Tool not found in parent registry",
                    tool_name=tool_name,
                    subagent=self.config.name,
                )

        return limited

    def _apply_tool_visibility(self, schemas: Any) -> Any:
        """Apply plugin tool-visibility restrictions to native schemas."""
        if self.plugins is None:
            return schemas
        visibility = self.plugins.collect_tool_visibility()
        if visibility is None:
            return schemas
        return [schema for schema in schemas if visibility.allows_tool(schema.name)]

    def _build_system_prompt(self) -> str:
        """Build complete system prompt through the shared aggregator."""
        with under(self.limits):
            return self._compose_prompt()

    def _compose_prompt(self) -> str:
        base_prompt = self.config.load_prompt(self.agent_path)
        plugin_ctx = PluginContext(
            agent_name=self.config.name,
            working_dir=self.agent_path,
            model=getattr(self.llm, "model", ""),
            _host_agent=self,
        )
        result = aggregate_system_prompt(
            base_prompt=base_prompt,
            registry=self.registry,
            include_tools=True,
            include_hints=True,
            tool_format=self.tool_format or "bracket",
            runtime_plugins=self._plugin_manager,
            plugin_context=plugin_ctx,
        )
        if self._missing_tools:
            missing_note = (
                "## Unavailable Tools\n\n"
                "The following tools were requested but are not available: "
                + ", ".join(f"`{t}`" for t in self._missing_tools)
                + "\nDo NOT attempt to call these tools. Work with what is available."
            )
            result = f"{result}\n\n{missing_note}"

        logger.info(
            "Sub-agent system prompt built",
            subagent_name=self.config.name,
            tool_count=len(self.registry.list_tools()),
            prompt_length=len(result),
        )
        return result

    @property
    def task_text(self) -> str:
        """The task as the sub-agent reads it."""
        return self._task_text

    async def run(self, task: str) -> SubAgentResult:
        """Execute the sub-agent with a task."""
        self._running = True
        self._cancelled = False
        self.cancel_reason = ""
        self._saved = False
        self._start_time = datetime.now()
        self._turns = 0
        self._total_tokens = 0
        self._prompt_tokens = 0
        self._completion_tokens = 0
        self._cached_tokens = 0
        self._cost = no_cost()

        try:
            if self.config.timeout > 0:
                return await within(self._run_internal(task), self.config.timeout)
            else:
                return await self._run_internal(task)
        except asyncio.TimeoutError:
            logger.warning(
                "Sub-agent timed out",
                subagent_name=self.config.name,
                timeout=self.config.timeout,
            )
            return SubAgentResult(
                success=False,
                error=f"Timed out after {self.config.timeout}s",
                turns=self._turns,
                duration=self._calculate_duration(),
                total_tokens=self._total_tokens,
                prompt_tokens=self._prompt_tokens,
                completion_tokens=self._completion_tokens,
                cached_tokens=self._cached_tokens,
                cost=dict(self._cost),
            )
        except Exception as e:
            logger.error(
                "Sub-agent error",
                subagent_name=self.config.name,
                error=str(e),
            )
            refusal = refusal_of(e, self.llm)
            why = refusal.plain() if refusal is not None else str(e)
            returns_at = self._tries.returns_at(e) if self._tries is not None else None
            later = (
                f"\nThe service answers again at {returns_at}." if returns_at else ""
            )
            return SubAgentResult(
                success=False,
                error=f"{why}{later}",
                turns=self._turns,
                duration=self._calculate_duration(),
                total_tokens=self._total_tokens,
                prompt_tokens=self._prompt_tokens,
                completion_tokens=self._completion_tokens,
                cached_tokens=self._cached_tokens,
                cost=dict(self._cost),
            )
        finally:
            self._running = False
            self.executor.job_store.discard_outputs()

    async def _run_internal(self, task: str) -> SubAgentResult:
        """Internal run logic. Runs conversation loop with tool execution."""
        self._setup_conversation(task)
        if self.on_checkpoint:
            self.on_checkpoint()

        native_tool_schemas = None
        if self._is_native:
            native_tool_schemas = self._apply_tool_visibility(
                build_tool_schemas(self.registry)
            )

        said = SpokenText()
        tools_used = self._tools_used = []

        while self.config.max_turns == 0 or self._turns < self.config.max_turns:
            if self._cancelled:
                return self._build_partial_result(
                    self.cancel_reason or USER_STOPPED,
                    interrupted=True,
                )
            # Admit live messages before spending the next model call.
            self._drain_inbox_into_conversation()
            if folder := self._new_folder():
                self.conversation.append("user", f"[{folder}]")
            # Budget exhaustion must be visible to the parent as a failed result.
            if self.iteration_budget is not None:
                exhausted = self._charge_budget_or_fail(tools_used)
                if exhausted is not None:
                    return exhausted

            self._turns += 1
            logger.debug(
                "Sub-agent turn started",
                subagent_name=self.config.name,
                turn=self._turns,
            )

            with self._media_scope():
                tool_calls, turn_output = await self._ask_model(native_tool_schemas)
            said.part()
            for piece in turn_output:
                said.add(piece)
            if self.on_checkpoint:
                self.on_checkpoint()

            if self._cancelled:
                return self._build_partial_result(
                    self.cancel_reason or USER_STOPPED,
                    interrupted=True,
                )

            if tool_calls:
                tools_used.extend(tc.name for tc in tool_calls)
                tool_results = await self._execute_and_report_tools(tool_calls)
                self._append_tool_results(tool_calls, tool_results)
                stop = await self._stopped_by_plugin()
                if stop is not None and not self._inbox_has_pending():
                    return self._build_result(
                        said.text,
                        tools_used,
                        error=f"Stopped: {stop.reason}; work may be incomplete.",
                        limit_reached="stopped",
                    )
                continue

            # A message arriving during the turn requires one more response cycle.
            if self._inbox_has_pending():
                continue
            logger.info(
                "Sub-agent no tools called, finishing",
                subagent_name=self.config.name,
            )
            break
        else:
            return self._build_result(
                said.text,
                tools_used,
                error=f"Sub-agent reached its turn limit ({self.config.max_turns}); work may be incomplete.",
                limit_reached="max_turns",
            )

        return self._build_result(said.text, tools_used)

    def _setup_conversation(self, task: str) -> None:
        """Initialize conversation with system prompt and task."""
        self._task_text = task
        self.conversation = (
            self._snapshot.conversation() if self._snapshot else Conversation()
        )
        system_prompt = self._build_system_prompt()
        if self._snapshot:
            if not self._continuation:
                self.conversation.append(
                    "user", "[Private context fork instructions]\n" + system_prompt
                )
        else:
            self.conversation.append("system", system_prompt)
        folder = "" if self._snapshot else self._new_folder()
        self.conversation.append("user", with_note(task, folder and f"[{folder}]"))

    def _new_folder(self) -> str:
        """The line about the working folder when the model has not heard of it."""
        folder = str(self.working_folder() or "")
        if not folder or folder == self._told_folder:
            return ""
        first, self._told_folder = not self._told_folder, folder
        if first and self._snapshot is not None:
            return ""
        if not works_in_folder(self.registry, self.registry.list_tools()):
            return ""
        return working_folder_line(folder)

    async def _ask_model(
        self, native_tool_schemas: Any
    ) -> tuple[list[ToolCallEvent], list[str]]:
        """One model turn, which waits while the model's service does not answer."""
        said: list[str] = []
        while not self._cancelled:
            try:
                try:
                    turn = await self._run_single_turn(native_tool_schemas)
                finally:
                    self._count_lost()
                tool_calls, output = turn
            except Exception as exc:
                broken, self._broken_answer = self._broken_answer, None
                if broken is None or self._tries is None:
                    raise
                if await self._tries.again(exc, self.llm) is None:
                    raise
                if broken.text.strip():
                    self.conversation.append("assistant", broken.text)
                    self.conversation.append("user", GO_ON_TEXT)
                    said += broken.output
                self._drain_inbox_into_conversation()
                await self._follow_model()
                continue
            if self._tries is not None:
                self._tries.answered()
            return tool_calls, [*said, *output]
        return [], said

    async def _follow_model(self) -> None:
        """Go on with the model that the creature was switched to meanwhile."""
        new = self._new_model()
        if new is None:
            return
        old, self.llm = self.llm, new
        manager = self.compact_manager
        if manager is not None and manager._llm is not None:
            if manager._llm is not old:
                await release_forked_llm(manager._llm)
            manager._llm = fork_llm(new)
        if self._snapshot is not None:
            await old.close()
        else:
            await release_forked_llm(old)
        self._wire_recovery()

    async def _run_single_turn(
        self, native_tool_schemas: Any
    ) -> tuple[list[ToolCallEvent], list[str]]:
        """Run one model turn and return tool calls with emitted text parts."""
        if self.compact_manager is not None:
            await self.compact_manager.ensure_fits()
        prompt_head = context_head(self.conversation)
        messages = self.conversation.to_messages(
            slips=True, known_names=self.registry.known_names()
        )
        if self.plugins:
            messages = await self.plugins.run_pre_hooks(
                "pre_llm_call",
                messages,
                model=getattr(self.llm, "model", ""),
                tools=native_tool_schemas if self._is_native else None,
            )
        if self._is_native and native_tool_schemas:
            tool_calls, output = await self._run_native_turn(
                messages,
                native_tool_schemas,
            )
        else:
            tool_calls, output = await self._run_text_turn(messages)
        record_prompt_usage(
            self,
            prompt_head,
            self.conversation.get_last_message(),
            getattr(self.llm, "last_usage", None),
        )
        output = await self._run_post_llm_plugins(messages, output)
        return tool_calls, output

    def _media_scope(self) -> AbstractContextManager[None]:
        """Bind images to the session they were copied from, else the parent's own."""
        if self._snapshot and (path := self._snapshot.provenance.get("session_path")):
            return session_media_scope(path)
        return store_media_scope(self._session_store)

    async def _run_native_turn(
        self, messages: list[dict], tool_schemas: Any
    ) -> tuple[list[ToolCallEvent], list[str]]:
        """Run one native-mode LLM turn."""
        assistant_content = ""
        output_parts: list[str] = []
        tool_calls: list[ToolCallEvent] = []

        stream = self.llm.chat(messages, stream=True, tools=tool_schemas or None)
        try:
            async with closed_after(stream):
                async for chunk in stream:
                    if self._cancelled:
                        break
                    assistant_content += chunk
                    if chunk:
                        output_parts.append(chunk)
        except Exception:
            self._broken_answer = _BrokenAnswer(assistant_content, output_parts)
            raise

        native_calls = (
            self.llm.last_tool_calls if hasattr(self.llm, "last_tool_calls") else []
        )

        calls, extra_fields = read_native_calls(
            native_calls,
            self.conversation,
            self.registry,
            getattr(self.llm, "last_assistant_extra_fields", {}) or {},
        )
        for call in calls:
            name, args = self.registry.current_call(
                call.name, {**call.args, "_tool_call_id": call.id}
            )
            tool_calls.append(
                ToolCallEvent(
                    name=name, args=args, raw=call.arguments, fault=call.fault
                )
            )
            logger.info(
                "Sub-agent native tool call",
                subagent_name=self.config.name,
                tool_name=call.name,
            )
        announced = [call.announced() for call in calls]
        self.conversation.append(
            "assistant",
            assistant_content,
            extra_fields=extra_fields,
            **({"tool_calls": announced} if announced else {}),
        )

        self._log_turn_preview(assistant_content)
        self._accumulate_tokens()
        return tool_calls, output_parts

    async def _run_text_turn(
        self, messages: list[dict]
    ) -> tuple[list[ToolCallEvent], list[str]]:
        """Run one custom-format LLM turn with stream parsing."""
        self._parser = StreamParser(self._parser_config)
        assistant_content = ""
        output_parts: list[str] = []
        tool_calls: list[ToolCallEvent] = []

        try:
            async with closed_after(self.llm.chat(messages, stream=True)) as stream:
                async for chunk in stream:
                    if self._cancelled:
                        break
                    assistant_content += chunk
                    for event in self._parser.feed(chunk):
                        if isinstance(event, ToolCallEvent):
                            tool_calls.append(decode_tool_call(event, self.registry))
                        elif isinstance(event, TextEvent):
                            output_parts.append(event.text)
        except Exception as exc:
            # Calls that were written out in full are run; the next request waits.
            if not tool_calls or passing_fault(exc) is None:
                self._broken_answer = _BrokenAnswer(assistant_content, output_parts)
                raise

        for event in self._parser.flush():
            if isinstance(event, ToolCallEvent):
                tool_calls.append(decode_tool_call(event, self.registry))
            elif isinstance(event, TextEvent):
                output_parts.append(event.text)

        self.conversation.append(
            "assistant",
            assistant_content,
            extra_fields=getattr(self.llm, "last_assistant_extra_fields", {}) or {},
        )
        self._log_turn_preview(assistant_content)
        self._accumulate_tokens()
        return tool_calls, output_parts

    async def _run_post_llm_plugins(
        self,
        messages: list[dict],
        output_parts: list[str],
    ) -> list[str]:
        """Run sub-agent post_llm_call hooks after the assistant message lands."""
        if not self.plugins:
            return output_parts
        current = "".join(output_parts)
        usage = getattr(self.llm, "last_usage", {}) or {}
        base_method = getattr(BasePlugin, "post_llm_call", None)
        for plugin in self.plugins._applicable_plugins():
            method = getattr(type(plugin), "post_llm_call", None)
            if method is None or method is base_method:
                continue
            try:
                rewritten = await plugin.post_llm_call(
                    messages,
                    current,
                    usage,
                    model=getattr(self.llm, "model", ""),
                )
            except Exception as exc:
                logger.warning(
                    "Sub-agent post_llm_call failed",
                    plugin_name=getattr(plugin, "name", "?"),
                    error=str(exc),
                    exc_info=True,
                )
                continue
            if isinstance(rewritten, str) and rewritten != current:
                current = rewritten
                last = self.conversation.get_last_assistant_message()
                if last is not None:
                    last.content = current
        return [current] if current else []

    def _accumulate_tokens(self) -> None:
        """Accumulate token usage from the last LLM call."""
        usage = getattr(self.llm, "last_usage", None)
        if usage and isinstance(usage, dict):
            self._count_request(usage)
        self._report_tokens()

    def _count_lost(self) -> None:
        """Count what a request that was stopped, broke off or gave nothing used."""
        if not (lost := take_lost_usage(self.llm)):
            return
        for usage in lost:
            self._count_request(usage)
        self._report_tokens()

    def _count_request(self, usage: dict[str, Any]) -> None:
        observe_usage(self.llm, usage)
        self._count_tokens({**usage, **call_cost(self.llm, usage)})

    def _report_tokens(self) -> None:
        # Compaction remains opt-in; token totals are still reported to the parent.
        if self.on_tool_activity and self._total_tokens > 0:
            self.on_tool_activity(
                "token_update",
                "",
                f"tokens: {self._prompt_tokens} in, {self._completion_tokens} out",
                {
                    "prompt_tokens": self._prompt_tokens,
                    "completion_tokens": self._completion_tokens,
                    "total_tokens": self._total_tokens,
                    "cached_tokens": self._cached_tokens,
                    **self._cost,
                },
            )

    def _count_tokens(self, used: dict[str, Any]) -> None:
        """Add tokens, with the cost they carry, to those of this run."""
        asked, answered = used.get("prompt_tokens", 0), used.get("completion_tokens", 0)
        self._prompt_tokens += asked
        self._completion_tokens += answered
        self._total_tokens += used.get("total_tokens") or asked + answered
        self._cached_tokens += used.get("cached_tokens", 0)
        add_cost(self._cost, used)

    def _log_turn_preview(self, assistant_content: str) -> None:
        """Log a preview of the LLM response for debugging."""
        preview = assistant_content[:200].replace("\n", " ")
        logger.debug(
            "Sub-agent LLM response",
            subagent_name=self.config.name,
            turn=self._turns,
            preview=preview + ("..." if len(assistant_content) > 200 else ""),
        )

    async def _execute_and_report_tools(
        self, tool_calls: list[ToolCallEvent]
    ) -> list[str | list[ContentPart]]:
        """Execute tools, notifying parent of start/done via callback."""
        logger.info(
            "Sub-agent executing tools",
            subagent_name=self.config.name,
            tool_count=len(tool_calls),
            tools=[tc.name for tc in tool_calls],
        )

        if self.on_tool_activity:
            for tc in tool_calls:
                tc_args = {k: v for k, v in tc.args.items() if not k.startswith("_")}
                args_preview = ""
                if tc_args:
                    parts = [f"{k}={str(v)[:80]}" for k, v in tc_args.items()]
                    args_preview = " ".join(parts)[:120]
                self.on_tool_activity("tool_start", tc.name, args_preview)

        return await self._execute_tools(tool_calls)

    def _report_ended(
        self, call: ToolCallEvent, content: Any, change: dict[str, Any] | None
    ) -> None:
        """Tell the parent how one call ended and what it changed in a file."""
        if not self.on_tool_activity:
            return
        result = render_content_text(content)
        prefix = f"[{call.name}]"
        extra = [{"change": change}] if change else []
        if not result.startswith(prefix):
            self.on_tool_activity("tool_done", call.name, "")
        elif result.startswith(f"{prefix} Error:"):
            error_msg = result.split("Error:", 1)[-1].strip()[:100]
            self.on_tool_activity("tool_error", call.name, error_msg, *extra)
        else:
            preview = result[len(prefix) :].strip()[:100]
            self.on_tool_activity("tool_done", call.name, preview, *extra)

    def _append_tool_results(
        self,
        tool_calls: list[ToolCallEvent],
        tool_results: list[str | list[ContentPart]],
    ) -> None:
        """Add tool results to conversation in the appropriate format."""
        if self._is_native:
            media: list[ContentPart] = []
            for tc, content in zip(tool_calls, tool_results):
                tool_call_id = tc.args.get("_tool_call_id", "")
                if not content:
                    content = "(no output)"
                if tool_call_id:
                    if isinstance(content, list):
                        attachments = [
                            part for part in content if isinstance(part, ImagePart)
                        ]
                        if attachments:
                            media.extend(
                                [
                                    TextPart(
                                        text=f"Tool media from [{tc.name}] ({tool_call_id}):"
                                    ),
                                    *attachments,
                                ]
                            )
                        content = render_content_text(content) or "(no output)"
                    self.conversation.append(
                        "tool",
                        content,
                        tool_call_id=tool_call_id,
                        name=tc.name,
                    )
            if media:
                self.conversation.append("user", media)
        elif tool_results:
            if all(isinstance(result, str) for result in tool_results):
                self.conversation.append("user", "\n\n".join(tool_results))
            else:
                parts: list[ContentPart] = []
                for index, result in enumerate(tool_results):
                    if index:
                        parts.append(TextPart(text="\n\n"))
                    parts.extend(
                        [TextPart(text=result)] if isinstance(result, str) else result
                    )
                self.conversation.append("user", parts)

    def keep(self, result: SubAgentResult) -> None:
        """Save a run that ended early, with the conversation it has so far."""
        if not self._saved and self.conversation.get_messages():
            self._save_run(result.output, self._tools_used, result.error, None)

    def _save_run(
        self,
        final_output: str,
        tools_used: list[str],
        error: str | None,
        limit_reached: str | None,
    ) -> None:
        """Write the conversation and what is known of the run to the session."""
        if self._session_store:
            try:
                self._session_store.save_subagent(
                    parent=self._parent_name,
                    name=self.config.name,
                    run=self._run_index,
                    meta={
                        "job_id": self._job_id,
                        "task": self._task_text,
                        "audience": self._audience,
                        "inherited_message_count": self._inherited_message_count,
                        "source": self._snapshot.provenance if self._snapshot else None,
                        "turns": self._turns,
                        "tools_used": tools_used,
                        "success": error is None,
                        "error": error,
                        "limit_reached": limit_reached,
                        "duration": self._calculate_duration(),
                        "output_preview": final_output[:500],
                    },
                    conv_json=self.conversation.to_json(),
                )
                self._saved = True
            except Exception as e:
                logger.warning(
                    "Failed to save sub-agent conversation",
                    subagent=self.config.name,
                    error=str(e),
                    exc_info=True,
                )

    def _build_result(
        self,
        said: str,
        tools_used: list[str],
        *,
        error: str | None = None,
        limit_reached: str | None = None,
    ) -> SubAgentResult:
        """Build the final SubAgentResult, saving conversation if possible."""
        final_output = said.strip()
        metadata = {"tools_used": tools_used}
        if limit_reached:
            metadata["limit_reached"] = limit_reached

        self._save_run(final_output, tools_used, error, limit_reached)
        return SubAgentResult(
            output=final_output,
            success=error is None,
            error=error,
            turns=self._turns,
            duration=self._calculate_duration(),
            total_tokens=self._total_tokens,
            prompt_tokens=self._prompt_tokens,
            completion_tokens=self._completion_tokens,
            cached_tokens=self._cached_tokens,
            cost=dict(self._cost),
            metadata=metadata,
        )

    def _note_call(
        self, call: ToolCallEvent, error: str = "", *, ran: bool = True
    ) -> None:
        if self.plugins is None:
            return
        args = {k: v for k, v in call.args.items() if not k.startswith("_")}
        self._ended_calls.append(
            CallEnd("tool", call.name, args, ran, not error, error)
        )

    async def _stopped_by_plugin(self) -> StopTurn | None:
        """Report the finished calls; a plugin may end the run."""
        ended, self._ended_calls = self._ended_calls, []
        stop: StopTurn | None = None
        for call in ended:
            stop = await self.plugins.call_ended(call) or stop
        return stop

    async def _execute_tools(
        self, tool_calls: list[ToolCallEvent]
    ) -> list[str | list[ContentPart]]:
        """Execute tool calls and return one formatted result per call.

        Each is reported as it ends: a stop later in the round loses none of them.
        """
        results: list[str | list[ContentPart]] = []
        for tool_call in tool_calls:
            content, change = await self._execute_tool(tool_call)
            results.append(content)
            self._report_ended(tool_call, content, change)
        return results

    async def _execute_tool(
        self, tool_call: ToolCallEvent
    ) -> tuple[str | list[ContentPart], dict[str, Any] | None]:
        """The formatted result of one call, and what it changed in a file."""
        change: dict[str, Any] | None = None
        if tool_call.fault:
            self._note_call(tool_call, tool_call.fault, ran=False)
            return f"[{tool_call.name}] Error: {tool_call.fault}", change
        tool = self.registry.get_tool(tool_call.name)
        if tool is None:
            logger.warning(
                "Sub-agent tool not available",
                subagent_name=self.config.name,
                tool_name=tool_call.name,
            )
            content = f"[{tool_call.name}] Error: Tool not available"
            self._note_call(tool_call, "Tool not available", ran=False)
            return content, change

        args_preview = str(tool_call.args)[:100]
        logger.debug(
            "Sub-agent tool start",
            subagent_name=self.config.name,
            tool_name=tool_call.name,
            tool_args=args_preview,
        )

        try:
            context = self._build_tool_context() if self._build_tool_context else None
            if context is not None:
                context.subagent = self.config.name
                context.known_files = self.known_files
                if context.session is not None:
                    context.session.scratchpad.notes.tool_used(tool_call.name)
            # Per-call wrapping prevents child hooks from leaking onto shared tools.
            exec_fn = (
                self._fork_policy.wrap(
                    tool.execute, tool_name=tool_call.name, tool=tool
                )
                if self._fork_policy is not None
                else tool.execute
            )
            if self.plugins is not None:
                exec_fn = self.plugins.wrap_method(
                    "pre_tool_execute",
                    "post_tool_execute",
                    exec_fn,
                    input_kwarg="args",
                    extra_kwargs={"tool_name": tool_call.name, "tool": tool},
                )
            try:
                result = await exec_fn(tool_call.args, context=context)
            except PluginBlockError as block:
                content = f"[{tool_call.name}] Error: {str(block)}"
                self._note_call(tool_call, str(block) or "blocked", ran=False)
                logger.info(
                    "Sub-agent tool blocked by plugin",
                    subagent_name=self.config.name,
                    tool_name=tool_call.name,
                )
                return content, change
            # Preserve compatibility with tools predating the ToolResult contract.
            if isinstance(result, str):
                max_output = tool.config.max_output if isinstance(tool, BaseTool) else 0
                normalized = normalize_tool_output(
                    result,
                    max_output=max_output,
                    tool_name=tool_call.name,
                )
                content = f"[{tool_call.name}]\n{normalized.text}"
                self._note_call(tool_call)
                return content, change
            max_output = tool.config.max_output if isinstance(tool, BaseTool) else 0
            result_metadata = (
                result.metadata if isinstance(result.metadata, dict) else {}
            )
            change = result_metadata.get("change")
            normalized = normalize_tool_output(
                result.output,
                max_output=max_output,
                tool_name=tool_call.name,
                saved_to=result_metadata.get("raw_output_path"),
                media_policy=resolve_media_policy(tool, result_metadata),
            )
            if tool_call.name in RECORDED_TOOLS and (
                not result.success or not normalized.metadata.get("truncated")
            ):
                discard_raw_output_file(result_metadata)
            self._note_call(
                tool_call,
                "" if result.success else result.error or "failed",
                ran=not result_metadata.get("refused"),
            )
            if result.success:
                text_output = normalized.text
                output = normalized.output
                prefix = f"[{tool_call.name}]\n"
                if isinstance(output, list) and any(
                    isinstance(part, ImagePart) for part in output
                ):
                    parts = [
                        (
                            part
                            if isinstance(part, (TextPart, ImagePart))
                            else TextPart(text=render_content_text([part]))
                        )
                        for part in output
                    ]
                    content = [TextPart(text=prefix), *parts]
                else:
                    content = prefix + (text_output or "(no output)")
                logger.debug(
                    "Sub-agent tool success",
                    subagent_name=self.config.name,
                    tool_name=tool_call.name,
                    output_preview=(text_output or "")[:100].replace("\n", " "),
                )
            else:
                error = cut_error(result.error or "Unknown error", max_output)
                content = f"[{tool_call.name}] Error: {error}"
                logger.warning(
                    "Sub-agent tool failed",
                    subagent_name=self.config.name,
                    tool_name=tool_call.name,
                    error=error,
                )
        except (Exception, SystemExit) as e:
            limit = tool.config.max_output if isinstance(tool, BaseTool) else 0
            fault = cut_error(fault_text(e), limit)
            content = f"[{tool_call.name}] Error: {fault}"
            self._note_call(tool_call, fault)
            logger.error(
                "Sub-agent tool exception",
                subagent_name=self.config.name,
                tool_name=tool_call.name,
                error=fault,
            )

        return content, change

    def _calculate_duration(self) -> float:
        """Calculate elapsed time."""
        if self._start_time:
            return (datetime.now() - self._start_time).total_seconds()
        return 0.0

    def _build_partial_result(
        self,
        error: str,
        *,
        interrupted: bool = False,
        cancelled: bool = False,
    ) -> SubAgentResult:
        """Build a failed result without dropping tokens spent so far."""
        return SubAgentResult(
            success=False,
            error=error,
            interrupted=interrupted,
            cancelled=cancelled,
            turns=self._turns,
            duration=self._calculate_duration(),
            total_tokens=self._total_tokens,
            prompt_tokens=self._prompt_tokens,
            completion_tokens=self._completion_tokens,
            cached_tokens=self._cached_tokens,
            cost=dict(self._cost),
            metadata={"tools_used": list(self._tools_used)},
        )

    def _charge_budget_or_fail(self, tools_used: list[str]) -> SubAgentResult | None:
        """Consume one shared iteration or return a budget-exhausted result."""
        budget = self.iteration_budget
        if budget is None:
            return None
        try:
            budget.consume(1)
            return None
        except BudgetExhausted as exc:
            logger.info(
                "Sub-agent hit shared iteration budget",
                subagent_name=self.config.name,
                turn=self._turns,
                remaining=budget.remaining,
                total=budget.total,
            )
            return SubAgentResult(
                success=False,
                error=f"BudgetExhausted: {exc}",
                turns=self._turns,
                duration=self._calculate_duration(),
                total_tokens=self._total_tokens,
                prompt_tokens=self._prompt_tokens,
                completion_tokens=self._completion_tokens,
                cached_tokens=self._cached_tokens,
                cost=dict(self._cost),
                metadata={
                    "tools_used": tools_used,
                    "budget_exhausted": True,
                    "budget": budget.snapshot(),
                },
            )

    def push_message(self, content: str) -> None:
        """Queue a live user message, with a line about known files it names."""
        if content:
            content = with_note(content, task_note(content, self.known_files))
            self._inbox.put_nowait({"role": "user", "content": content})
            if self._tries is not None:
                self._tries.wake()

    def wait_at(
        self, desk: OutageDesk | None, new_model: Callable[[], LLMProvider | None]
    ) -> None:
        """Wait for silent services at the ``desk`` of the creature it works for.

        ``new_model`` gives its model anew when the creature's was changed.
        """
        self._new_model = new_model
        self._tries = desk.tries(self.config.name) if desk is not None else None

    def _drain_inbox_into_conversation(self) -> int:
        """Append queued inbox messages as user turns and return their count."""
        count = 0
        while True:
            try:
                message = self._inbox.get_nowait()
            except asyncio.QueueEmpty:
                break
            content = (
                message.get("content", "")
                if isinstance(message, dict)
                else str(message)
            )
            if content:
                self.conversation.append("user", content)
                count += 1
        return count

    def _inbox_has_pending(self) -> bool:
        return not self._inbox.empty()

    def cancel(self, reason: str = "") -> None:
        """Request cancellation. Checked during LLM streaming and between turns.

        ``reason`` is what its result says when the user did not ask for it.
        """
        if not self._cancelled:
            self.cancel_reason = reason
        self._cancelled = True
        self._running = False
        if self._tries is not None:
            self._tries.wake()
        logger.info("Sub-agent cancel requested", subagent_name=self.config.name)

    @property
    def is_running(self) -> bool:
        """Check if sub-agent is currently running."""
        return self._running
