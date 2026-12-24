"""Exercise sub-agent turns, tool results, budgets, and failure handling."""

import asyncio
import json
from pathlib import Path

import pytest

from kohakuterrarium import tool as kt_tool
from kohakuterrarium.core.budget import IterationBudget
from kohakuterrarium.core.conversation.context_snapshot import ContextSnapshot
from kohakuterrarium.core.outage import OutageDesk
from kohakuterrarium.core.registry import Registry
from kohakuterrarium.llm.media.reference import current_media_session_path
from kohakuterrarium.llm.recovery.context_repair import ContextRepair
from kohakuterrarium.llm.message import FilePart, ImagePart, TextPart
from kohakuterrarium.modules.plugin.base import BasePlugin, ToolVisibility
from kohakuterrarium.modules.plugin.manager.manager import PluginManager
from kohakuterrarium.modules.subagent.base import SubAgent
from kohakuterrarium.modules.subagent.config import SubAgentConfig
from kohakuterrarium.modules.subagent.manager import SubAgentManager
from kohakuterrarium.modules.subagent.runtime_builders import build_compact_manager
from kohakuterrarium.modules.tool.base import BaseTool, ToolConfig, ToolResult
from kohakuterrarium.modules.tool.media_policy import MediaPolicy
from kohakuterrarium.modules.tool.origin import ToolOrigin
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.testing.llm import ScriptedLLM
from kohakuterrarium.utils.work_clock import waiting_for_person
from tests.helpers.waiting import wait_until


class _EchoTool(BaseTool):
    """Records every call; returns the text it was given."""

    def __init__(self):
        super().__init__()
        self.calls: list[dict] = []

    @property
    def tool_name(self) -> str:
        return "echo"

    @property
    def description(self) -> str:
        return "echo the text arg"

    async def _execute(self, args, **kwargs):
        self.calls.append(args)
        return ToolResult(output=f"echoed: {args.get('text', '')}")


class _FailTool(BaseTool):
    @property
    def tool_name(self) -> str:
        return "failtool"

    @property
    def description(self) -> str:
        return "always fails"

    async def _execute(self, args, **kwargs):
        return ToolResult(error="tool blew up")


def _registry(*tools):
    reg = Registry()
    for tool in tools:
        reg.register_tool(tool)
    return reg


def _bracket_call(name, **args):
    arg_lines = "".join(f"@@{k}={v}\n" for k, v in args.items())
    return f"[/{name}]\n{arg_lines}[{name}/]"


def _snapshot(**provenance):
    return ContextSnapshot("[]", json.dumps(provenance))


class TestBasicRun:
    async def test_no_tool_call_finishes_in_one_turn(self):
        llm = ScriptedLLM(["All done — no tools needed."])
        sa = SubAgent(SubAgentConfig(name="x", max_turns=3), _registry(), llm)
        result = await sa.run("do the thing")
        assert result.success is True
        assert result.turns == 1
        assert result.output == "All done — no tools needed."

    async def test_tool_call_executed_then_loop_continues(self):
        echo = _EchoTool()
        # Turn 1 emits a tool call; turn 2 finishes plain.
        llm = ScriptedLLM(
            [
                _bracket_call("echo", text="hello"),
                "Tool ran, finishing up.",
            ]
        )
        sa = SubAgent(
            SubAgentConfig(name="x", tools=["echo"], max_turns=5),
            _registry(echo),
            llm,
            tool_format="bracket",
        )
        result = await sa.run("use the echo tool")
        assert result.success is True
        # The tool was actually executed with the parsed args.
        assert echo.calls == [{"text": "hello"}]
        assert result.metadata["tools_used"] == ["echo"]
        assert result.turns == 2

    async def test_list_argument_of_a_text_call_arrives_as_a_list(self):
        class _RowsTool(_EchoTool):
            def get_parameters_schema(self):
                return {"type": "object", "properties": {"rows": {"type": "array"}}}

        echo = _RowsTool()
        llm = ScriptedLLM([_bracket_call("echo", rows="[1, 2]"), "Done."])
        sa = SubAgent(
            SubAgentConfig(name="x", tools=["echo"], max_turns=5),
            _registry(echo),
            llm,
            tool_format="bracket",
        )
        await sa.run("add the rows")
        assert echo.calls == [{"rows": [1, 2]}]

    async def test_failing_tool_still_completes_run(self):
        # A tool returning an error result does NOT crash the run — the
        # error is fed back to the model as a tool result.
        llm = ScriptedLLM(
            [
                _bracket_call("failtool"),
                "Saw the failure, stopping.",
            ]
        )
        sa = SubAgent(
            SubAgentConfig(name="x", tools=["failtool"], max_turns=5),
            _registry(_FailTool()),
            llm,
            tool_format="bracket",
        )
        result = await sa.run("call the failing tool")
        # The run itself succeeds even though the tool failed.
        assert result.success is True
        assert "failtool" in result.metadata["tools_used"]


class TestContextRepairHook:
    def test_provider_repair_rewrites_this_subagents_conversation(self):
        class _RepairingLLM(ScriptedLLM):
            def __init__(self):
                super().__init__(["ok"])
                self.callbacks = []

            def on_context_repair(self, callback):
                self.callbacks.append(callback)

        llm = _RepairingLLM()
        sa = SubAgent(SubAgentConfig(name="x"), _registry(), llm)
        sa.conversation.append(
            "user", [TextPart(text="see"), ImagePart(url="data:image/png;base64,AA")]
        )
        assert len(llm.callbacks) == 1
        llm.callbacks[0](ContextRepair("strip_media", "newest", "invalid image"))
        content = sa.conversation.to_messages()[0]["content"]
        assert [p["type"] for p in content] == ["text", "text"]
        assert "invalid image" in content[1]["text"]


class TestLimits:
    async def test_max_turns_caps_the_loop(self):
        # The LLM keeps emitting tool calls; max_turns=2 caps it.
        echo = _EchoTool()
        llm = ScriptedLLM([_bracket_call("echo", text="loop") for _ in range(10)])
        sa = SubAgent(
            SubAgentConfig(name="x", tools=["echo"], max_turns=2),
            _registry(echo),
            llm,
            tool_format="bracket",
        )
        result = await sa.run("loop forever")
        assert result.turns == 2
        assert result.success is False
        assert "turn limit" in result.error
        assert result.metadata["limit_reached"] == "max_turns"

    def test_limited_registry_keeps_parent_origins_but_not_off_switches(self):
        echo = _EchoTool()
        parent = Registry()
        parent.register_tool(echo, origin=ToolOrigin("plugin", "kit"))
        parent.set_tool_enabled("echo", False)
        sa = SubAgent(
            SubAgentConfig(name="x", tools=["echo"]), parent, ScriptedLLM(["ok"])
        )
        assert sa.registry.get_origin("echo") == ToolOrigin("plugin", "kit")
        assert sa.registry.is_tool_enabled("echo") is True

    async def test_missing_tool_recorded_and_noted_in_prompt(self):
        # A tool requested in config but absent from the parent registry
        # is tracked and surfaced; the sub-agent still runs.
        llm = ScriptedLLM(["finished"])
        sa = SubAgent(
            SubAgentConfig(name="x", tools=["ghost_tool"]),
            _registry(),
            llm,
        )
        assert sa._missing_tools == ["ghost_tool"]
        prompt = sa._build_system_prompt()
        assert "Unavailable Tools" in prompt
        assert "ghost_tool" in prompt


class TestCancellation:
    async def test_cancel_during_stream_returns_interrupted_result(self):
        # The sub-agent cancels itself mid-stream; the run loop must exit
        # at the post-turn checkpoint with an interrupted result.
        class _SelfCancellingLLM:
            model = "x"

            def __init__(self, subagent_ref):
                self._sa = subagent_ref

            async def chat(self, messages, *, stream=True, **kwargs):
                yield "partial output "
                # Cancel happens between chunks — the loop checkpoint sees it.
                self._sa[0].cancel()
                yield "more"

        holder: list = []
        sa = SubAgent(
            SubAgentConfig(name="x", max_turns=3),
            _registry(),
            _SelfCancellingLLM(holder),
        )
        holder.append(sa)
        result = await sa.run("task")
        assert result.success is False
        assert result.interrupted is True
        assert result.error == "User manually interrupted this job."

    @pytest.mark.parametrize("tool_format", ["native", "bracket"])
    @pytest.mark.parametrize("how", ["timeout", "stop"])
    async def test_what_it_had_said_is_in_the_result(self, how, tool_format, tmp_path):
        written = asyncio.Event()

        class _HalfLLM:
            model = "x"

            async def chat(self, messages, *, stream=True, **kwargs):
                yield "Half an answer"
                written.set()
                await asyncio.Event().wait()

        manager = SubAgentManager(_registry(), _HalfLLM(), tool_format=tool_format)
        limit = 0.05 if how == "timeout" else 0
        manager.register(SubAgentConfig(name="x", timeout=limit))
        job = await manager.spawn("x", "task")
        await asyncio.wait_for(written.wait(), 10)
        if how == "stop":
            await manager.cancel(job)
        result = await manager.wait_for(job, timeout=10)
        assert not result.success and result.output == "Half an answer"
        kept = manager.get_subagent_conversation(job)[-1]
        assert (kept["role"], kept["content"]) == ("assistant", "Half an answer")

    def test_cancel_sets_flags(self):
        llm = ScriptedLLM(["x"])
        sa = SubAgent(SubAgentConfig(name="x"), _registry(), llm)
        sa.cancel()
        assert sa._cancelled is True
        assert sa.is_running is False


class TestBudget:
    async def test_exhausted_budget_returns_failed_result(self):
        # A zero-remaining budget fails the run before the first LLM call.
        llm = ScriptedLLM(["never reached"])
        sa = SubAgent(SubAgentConfig(name="x", max_turns=5), _registry(), llm)
        sa.iteration_budget = IterationBudget(remaining=0, total=3)
        result = await sa.run("task")
        assert result.success is False
        assert "BudgetExhausted" in result.error
        assert result.metadata["budget_exhausted"] is True

    async def test_budget_consumed_per_turn(self):
        # Each turn charges one unit; a budget of 1 allows exactly one turn.
        echo = _EchoTool()
        llm = ScriptedLLM([_bracket_call("echo", text="x") for _ in range(5)])
        sa = SubAgent(
            SubAgentConfig(name="x", tools=["echo"], max_turns=10),
            _registry(echo),
            llm,
            tool_format="bracket",
        )
        sa.iteration_budget = IterationBudget(remaining=1, total=1)
        result = await sa.run("loop")
        # One turn ran, then the budget exhausted on the second.
        assert result.success is False
        assert "BudgetExhausted" in result.error
        assert sa._turns == 1


class TestErrorHandling:
    async def test_llm_exception_becomes_failed_result(self):
        # An LLM that raises mid-stream must not propagate — run() catches
        # it and returns a failed SubAgentResult.
        class _BoomLLM:
            model = "boom"

            async def chat(self, messages, *, stream=True, **kwargs):
                raise RuntimeError("provider exploded")
                yield  # pragma: no cover

        sa = SubAgent(SubAgentConfig(name="x", max_turns=2), _registry(), _BoomLLM())
        result = await sa.run("task")
        assert result.success is False
        assert "provider exploded" in result.error

    async def test_timeout_returns_failed_result(self):
        # A sub-agent with a tiny timeout against a slow LLM times out
        # cleanly instead of hanging or raising.
        class _SlowLLM:
            model = "slow"

            async def chat(self, messages, *, stream=True, **kwargs):
                await asyncio.sleep(5)
                yield "too late"

        sa = SubAgent(
            SubAgentConfig(name="x", max_turns=2, timeout=0.1),
            _registry(),
            _SlowLLM(),
        )
        result = await sa.run("task")
        assert result.success is False
        assert "Timed out" in result.error

    @pytest.mark.parametrize("attended", [True, False])
    async def test_timeout_leaves_out_a_tools_question_somebody_can_answer(
        self, attended
    ):
        class _AskingTool(_EchoTool):
            async def _execute(self, args, **kwargs):
                with waiting_for_person(attended):
                    await asyncio.sleep(1.5)
                return ToolResult(output="allowed")

        sa = SubAgent(
            SubAgentConfig(name="x", tools=["echo"], max_turns=3, timeout=1),
            _registry(_AskingTool()),
            ScriptedLLM([_bracket_call("echo", text="hi"), "finished"]),
            tool_format="bracket",
        )
        result = await sa.run("task")
        assert result.success is attended
        if attended:
            assert result.output == "finished"
        else:
            assert "Timed out" in result.error


class _NativeToolCall:
    """Stand-in for a provider native tool call object."""

    def __init__(self, call_id, name, arguments):
        self.id = call_id
        self.name = name
        self.arguments = arguments

    def parsed_arguments(self):
        import json

        return json.loads(self.arguments)


class _NativeLLM:
    """Native-mode LLM: first turn emits a tool call, second finishes."""

    model = "native-model"

    def __init__(self):
        self._turn = 0
        self.last_tool_calls: list = []
        self.last_usage = {
            "prompt_tokens": 10,
            "completion_tokens": 5,
            "total_tokens": 15,
            "cached_tokens": 3,
        }

    async def chat(self, messages, *, stream=True, tools=None, **kwargs):
        self._turn += 1
        if self._turn == 1:
            self.last_tool_calls = [
                _NativeToolCall("call-1", "echo", '{"text": "native-hi"}')
            ]
            yield ""
        else:
            self.last_tool_calls = []
            yield "native run complete"


class TestRenamedTool:
    @pytest.mark.parametrize("mode", ["native", "bracket"])
    async def test_the_former_name_works_in_a_config_and_in_a_call(self, mode):
        class Renamed(_EchoTool):
            tool_name = "search_history"

        class Calling(ScriptedLLM):
            async def chat(self, messages, **kwargs):
                first = self.call_count == 0 and mode == "native"
                self.last_tool_calls = (
                    [_NativeToolCall("c1", "search_memory", '{"text": "hi"}')]
                    if first
                    else []
                )
                async for chunk in super().chat(messages, **kwargs):
                    yield chunk

        tool = Renamed()
        text = "" if mode == "native" else _bracket_call("search_memory", text="hi")
        result = await SubAgent(
            SubAgentConfig(name="x", tools=["search_memory"], max_turns=3),
            _registry(tool),
            Calling([text, "finished"]),
            tool_format=mode,
        ).run("task")
        assert result.success and result.output == "finished"
        assert [call["text"] for call in tool.calls] == ["hi"]


class TestNativeMode:
    @pytest.mark.parametrize("mode", ["native", "bracket"])
    @pytest.mark.parametrize(
        "url", ["file:///synthetic/page.png", "data:image/png;base64,c3ludGhldGlj"]
    )
    async def test_multimodal_results_reach_llm_without_flattening(self, mode, url):
        image = ImagePart(
            url=url, detail="high", source_type="file", source_name="page.png"
        )
        file = FilePart(path="/synthetic/video.mp4", name="video.mp4", mime="video/mp4")

        class MediaTool(_EchoTool):
            media_policy = MediaPolicy(persist=False, pinned=False)

            async def _execute(self, args, **kwargs):
                if args["text"] == "image":
                    return ToolResult(output=[TextPart(text="x" * 100), image, file])
                return await super()._execute(args, **kwargs)

        class MediaLLM(ScriptedLLM):
            async def chat(self, messages, **kwargs):
                self.last_tool_calls = (
                    [
                        _NativeToolCall(
                            f"call-{text}", "echo", json.dumps({"text": text})
                        )
                        for text in ("before", "image", "after")
                    ]
                    if self.call_count == 0
                    else []
                )
                async for chunk in super().chat(messages, **kwargs):
                    yield chunk

        calls = "".join(
            _bracket_call("echo", text=text) for text in ("before", "image", "after")
        )
        llm = MediaLLM(["" if mode == "native" else calls, "done"])
        tool = MediaTool()
        tool.config.max_output = 32
        sa = SubAgent(
            SubAgentConfig(name="x", tools=["echo"]),
            _registry(tool),
            llm,
            tool_format=mode,
        )
        activities = []
        sa.on_tool_activity = lambda *args: activities.append(args)

        result = await sa.run("inspect synthetic media references")

        assert result.success and result.output == "done"
        assert llm.call_count == 2
        delivered = llm.call_log[1]
        if mode == "native":
            messages = [m for m in delivered if m["role"] == "tool"]
            assert [m["tool_call_id"] for m in messages] == [
                "call-before",
                "call-image",
                "call-after",
            ]
            assert messages[0]["content"] == "[echo]\nechoed: before"
            assert messages[2]["content"] == "[echo]\nechoed: after"
            assert isinstance(messages[1]["content"], str)
            assert [m["role"] for m in delivered[-4:]] == ["tool"] * 3 + ["user"]
            parts = delivered[-1]["content"]
            assert "call-image" in parts[0]["text"]
        else:
            parts = delivered[-1]["content"]
        assert isinstance(parts, list)
        assert all(part["type"] in {"text", "image_url"} for part in parts)
        assert [part for part in parts if part["type"] == "image_url"] == [
            image.to_dict()
        ]
        text = "".join(part["text"] for part in parts if part["type"] == "text")
        if mode == "native":
            text = messages[1]["content"]
        assert "video.mp4" in text
        assert "x" * 32 in text and "x" * 100 not in text
        assert "tool output truncated to 32 bytes" in text
        if mode == "bracket":
            assert (
                text.index("echoed: before")
                < text.index("x" * 32)
                < text.index("echoed: after")
            )
        assert [activity[0] for activity in activities] == ["tool_start"] * 3 + [
            "tool_done"
        ] * 3
        assert "c3ludGhldGlj" not in str(activities)
        assert sa.conversation.get_image_count() == 1

    async def test_native_turn_executes_tool_and_accumulates_tokens(self):
        echo = _EchoTool()
        sa = SubAgent(
            SubAgentConfig(name="x", tools=["echo"], max_turns=5),
            _registry(echo),
            _NativeLLM(),
            tool_format="native",
        )
        result = await sa.run("native task")
        assert result.success is True
        # The native tool call was parsed and executed.
        assert echo.calls == [{"text": "native-hi", "_tool_call_id": "call-1"}]
        # Token usage from last_usage is accumulated across turns.
        assert result.total_tokens == 30  # 15 per turn × 2 turns
        assert result.cached_tokens == 6

    async def test_native_tool_output_honors_configured_byte_cap(self):
        class _LargeOutputTool(BaseTool):
            def __init__(self):
                super().__init__(ToolConfig(max_output=32))

            @property
            def tool_name(self):
                return "large"

            @property
            def description(self):
                return "return a large result"

            async def _execute(self, args, **kwargs):
                return ToolResult(output="x" * 100)

        class _LargeOutputLLM(_NativeLLM):
            async def chat(self, messages, *, stream=True, tools=None, **kwargs):
                self._turn += 1
                if self._turn == 1:
                    self.last_tool_calls = [
                        _NativeToolCall("call-large", "large", "{}")
                    ]
                    yield ""
                else:
                    self.last_tool_calls = []
                    yield "done"

        sa = SubAgent(
            SubAgentConfig(name="x", tools=["large"], max_turns=5),
            _registry(_LargeOutputTool()),
            _LargeOutputLLM(),
            tool_format="native",
        )

        result = await sa.run("get the large output")

        assert result.success is True
        tool_message = next(
            message
            for message in sa.conversation.to_messages()
            if message.get("role") == "tool"
        )
        assert tool_message["content"].startswith("[large]\n" + "x" * 32)
        assert "tool output truncated to 32 bytes" in tool_message["content"]
        assert "68 bytes omitted" in tool_message["content"]
        assert "x" * 100 not in tool_message["content"]

    async def test_text_tool_output_honors_configured_byte_cap(self):
        class _LargeOutputTool(BaseTool):
            def __init__(self):
                super().__init__(ToolConfig(max_output=32))

            @property
            def tool_name(self):
                return "large"

            @property
            def description(self):
                return "return a large result"

            async def _execute(self, args, **kwargs):
                return ToolResult(output="x" * 100)

        llm = ScriptedLLM([_bracket_call("large"), "done"])
        sa = SubAgent(
            SubAgentConfig(name="x", tools=["large"], max_turns=5),
            _registry(_LargeOutputTool()),
            llm,
            tool_format="bracket",
        )

        result = await sa.run("get the large output")

        assert result.success is True
        user_message = sa.conversation.to_messages()[-2]
        assert user_message["role"] == "user"
        assert user_message["content"].startswith("[large]\n" + "x" * 32)
        assert "tool output truncated to 32 bytes" in user_message["content"]
        assert "68 bytes omitted" in user_message["content"]
        assert "x" * 100 not in user_message["content"]

    async def test_bash_raw_output_cleanup_matches_truncation(self, tmp_path):
        class _BashLikeTool(BaseTool):
            def __init__(self, output, raw_path, error=None):
                super().__init__(ToolConfig(max_output=32))
                self._output = output
                self._raw_path = raw_path
                self._error = error

            @property
            def tool_name(self):
                return "bash"

            @property
            def description(self):
                return "return shell output"

            async def _execute(self, args, **kwargs):
                return ToolResult(
                    output=self._output,
                    error=self._error,
                    metadata={"raw_output_path": str(self._raw_path)},
                )

        class _BashOutputLLM(_NativeLLM):
            async def chat(self, messages, *, stream=True, tools=None, **kwargs):
                self._turn += 1
                if self._turn == 1:
                    self.last_tool_calls = [
                        _NativeToolCall("call-bash", "bash", '{"command": "x"}')
                    ]
                    yield ""
                else:
                    self.last_tool_calls = []
                    yield "done"

        raw_path = tmp_path / "full-output.log"
        raw_path.write_text("small", encoding="utf-8")
        sa = SubAgent(
            SubAgentConfig(name="x", tools=["bash"], max_turns=5),
            _registry(_BashLikeTool("small", raw_path)),
            _BashOutputLLM(),
            tool_format="native",
        )
        result = await sa.run("run a small command")
        assert result.success is True
        assert raw_path.exists() is False

        raw_path.write_text("x" * 100, encoding="utf-8")
        sa = SubAgent(
            SubAgentConfig(name="x", tools=["bash"], max_turns=5),
            _registry(_BashLikeTool("x" * 100, raw_path)),
            _BashOutputLLM(),
            tool_format="native",
        )
        result = await sa.run("run a large command")
        assert result.success is True
        assert raw_path.exists() is True
        tool_message = next(
            message
            for message in sa.conversation.to_messages()
            if message.get("role") == "tool"
        )
        assert f"Full output saved to {raw_path.as_posix()}" in tool_message["content"]

        raw_path.write_text("failed", encoding="utf-8")
        sa = SubAgent(
            SubAgentConfig(name="x", tools=["bash"], max_turns=5),
            _registry(_BashLikeTool("failed", raw_path, error="boom")),
            _BashOutputLLM(),
            tool_format="native",
        )
        result = await sa.run("run a failing command")
        assert result.success is True
        assert raw_path.exists() is False
        tool_message = next(
            message
            for message in sa.conversation.to_messages()
            if message.get("role") == "tool"
        )
        assert "boom" in tool_message["content"]
        assert "failed" in tool_message["content"]

        raw_path.write_text("x" * 100, encoding="utf-8")
        sa = SubAgent(
            SubAgentConfig(name="x", tools=["bash"], max_turns=5),
            _registry(_BashLikeTool("x" * 100, raw_path, error="boom")),
            _BashOutputLLM(),
            tool_format="native",
        )
        result = await sa.run("run a large failing command")
        assert result.success is True
        assert raw_path.exists() is True
        tool_message = next(
            message
            for message in sa.conversation.to_messages()
            if message.get("role") == "tool"
        )
        assert "boom" in tool_message["content"]
        assert raw_path.as_posix() in tool_message["content"]

    async def test_legacy_string_tool_output_honors_configured_byte_cap(self):
        class _LegacyStringTool(BaseTool):
            def __init__(self):
                super().__init__(ToolConfig(max_output=32))

            @property
            def tool_name(self):
                return "legacy"

            @property
            def description(self):
                return "return a legacy string result"

            async def execute(self, args, context=None):
                return "x" * 100

        llm = ScriptedLLM([_bracket_call("legacy"), "done"])
        sa = SubAgent(
            SubAgentConfig(name="x", tools=["legacy"], max_turns=5),
            _registry(_LegacyStringTool()),
            llm,
            tool_format="bracket",
        )

        result = await sa.run("get the legacy output")

        assert result.success is True
        user_message = sa.conversation.to_messages()[-2]
        assert user_message["content"].startswith("[legacy]\n" + "x" * 32)
        assert "tool output truncated to 32 bytes" in user_message["content"]
        assert "x" * 100 not in user_message["content"]

    async def test_native_turn_applies_plugin_tool_visibility(self):
        class _CaptureLLM(_NativeLLM):
            def __init__(self):
                super().__init__()
                self.request_tools: list[list[str]] = []

            async def chat(self, messages, *, stream=True, tools=None, **kwargs):
                self.request_tools.append([tool.name for tool in (tools or [])])
                async for chunk in super().chat(
                    messages, stream=stream, tools=tools, **kwargs
                ):
                    yield chunk

        class _Visibility(BasePlugin):
            name = "vis"

            def get_tool_visibility(self, context):
                return ToolVisibility(allowed_tools=frozenset({"echo"}))

        mgr = PluginManager()
        mgr.register(_Visibility())
        echo = _EchoTool()
        fail = _FailTool()
        llm = _CaptureLLM()
        sa = SubAgent(
            SubAgentConfig(name="x", tools=["echo", "failtool"], max_turns=5),
            _registry(echo, fail),
            llm,
            tool_format="native",
            plugin_manager=mgr,
        )
        result = await sa.run("native task")
        assert result.success is True
        assert llm.request_tools[0] == ["echo"]

        class _Hides(BasePlugin):
            name = "hides"

            def get_tool_visibility(self, context):
                return ToolVisibility(hidden_tools=frozenset({"echo", "absent"}))

        hiding = PluginManager()
        hiding.register(_Hides())
        llm = _CaptureLLM()
        sa = SubAgent(
            SubAgentConfig(name="x", tools=["echo", "failtool"], max_turns=5),
            _registry(echo, fail),
            llm,
            tool_format="native",
            plugin_manager=hiding,
        )
        await sa.run("native task")
        assert llm.request_tools[0] == ["failtool"]

    async def test_native_same_name_tool_calls_keep_own_results(self):
        # Regression: several calls to the SAME tool in one turn must each
        # receive their own result and preview; the old first-prefix-match
        # logic replayed the first block for every call.
        class _ReadStub(BaseTool):
            @property
            def tool_name(self):
                return "read"

            @property
            def description(self):
                return "stub read"

            async def execute(self, args, context=None):
                return ToolResult(output=f"content of {args['path']}")

        activities: list[tuple] = []

        class _TwoReadLLM(_NativeLLM):
            async def chat(self, messages, *, stream=True, tools=None, **kwargs):
                self._turn += 1
                if self._turn == 1:
                    self.last_tool_calls = [
                        _NativeToolCall("call-a", "read", '{"path": "a.go"}'),
                        _NativeToolCall("call-b", "read", '{"path": "b.go"}'),
                    ]
                    yield ""
                else:
                    self.last_tool_calls = []
                    yield "native run complete"

        sa = SubAgent(
            SubAgentConfig(name="x", tools=["read"], max_turns=5),
            _registry(_ReadStub()),
            _TwoReadLLM(),
            tool_format="native",
        )
        sa.on_tool_activity = lambda *args: activities.append(args)
        result = await sa.run("read both")
        assert result.success is True

        tool_msgs = [
            m for m in sa.conversation.to_messages() if m.get("role") == "tool"
        ]
        by_id = {m.get("tool_call_id"): m.get("content") for m in tool_msgs}
        # Each native call id receives its own file's content, not the first.
        assert by_id["call-a"] == "[read]\ncontent of a.go"
        assert by_id["call-b"] == "[read]\ncontent of b.go"

        dones = [a for a in activities if a[0] == "tool_done"]
        assert [a[2] for a in dones] == ["content of a.go", "content of b.go"]


class _UsageLLM:
    """Text-mode LLM that reports token usage."""

    model = "usage-model"

    def __init__(self, response="done"):
        self._response = response
        self.last_usage = {
            "prompt_tokens": 20,
            "completion_tokens": 8,
            "total_tokens": 28,
            "cached_tokens": 4,
        }

    async def chat(self, messages, *, stream=True, **kwargs):
        yield self._response


class TestTokenAccounting:
    async def test_text_turn_accumulates_usage_into_result(self):
        sa = SubAgent(
            SubAgentConfig(name="x", max_turns=1),
            _registry(),
            _UsageLLM(),
        )
        result = await sa.run("task")
        assert result.prompt_tokens == 20
        assert result.completion_tokens == 8
        assert result.total_tokens == 28
        assert result.cached_tokens == 4
        assert result.cost["unpriced_tokens"] == 28

    async def test_tokens_cost_what_the_sub_agents_own_model_does(self):
        llm = _UsageLLM()
        llm.provider_name, llm.model = "codex", "gpt-6-sol"
        llm.last_usage |= {"prompt_tokens": 100_004, "completion_tokens": 0}
        sa = SubAgent(SubAgentConfig(name="x", max_turns=1), _registry(), llm)
        updates = []
        sa.on_tool_activity = lambda *args: updates.append(args)
        result = await sa.run("task")
        # 100_000 new tokens at 2 dollars and 4 cached ones at 0.2, per million.
        assert result.cost["covered_usd"] == pytest.approx(0.2 + 0.8e-6)
        assert result.cost["covered_tokens"] == 100_004
        [update] = [args[-1] for args in updates if args[0] == "token_update"]
        assert update["cost_usd"] == result.cost["cost_usd"]

    async def test_token_update_activity_emitted_to_parent(self):
        activities: list[tuple] = []
        sa = SubAgent(
            SubAgentConfig(name="x", max_turns=1),
            _registry(),
            _UsageLLM(),
        )
        sa.on_tool_activity = lambda *args: activities.append(args)
        await sa.run("task")
        # A token_update activity is forwarded to the parent callback.
        assert any(a[0] == "token_update" for a in activities)


class TestSessionStorePersistence:
    async def test_model_calls_read_images_beside_the_parents_session(self, tmp_path):
        seen = []

        class _LLM(ScriptedLLM):
            async def chat(self, messages, **kwargs):
                seen.append(current_media_session_path())
                async for chunk in super().chat(messages, **kwargs):
                    yield chunk

        store = SessionStore(str(tmp_path / "s.kohakutr"))
        try:
            for snapshot, expected in (
                (None, Path(store.path)),
                (_snapshot(session_path="other.kohakutr"), Path("other.kohakutr")),
                (_snapshot(), Path(store.path)),
            ):
                llm = _LLM(["done"])
                config = SubAgentConfig(name="x", max_turns=1)
                sa = SubAgent(config, _registry(), llm, snapshot=snapshot)
                sa._session_store, sa._parent_name = store, "root"
                assert (await sa.run("look")).success
                assert seen.pop() == expected and not seen
        finally:
            store.close()
        assert current_media_session_path() is None

    async def test_conversation_saved_to_session_store_on_success(self):
        saved: list[dict] = []

        class _FakeStore:
            def save_subagent(self, **kwargs):
                saved.append(kwargs)

        sa = SubAgent(
            SubAgentConfig(name="explore", max_turns=1),
            _registry(),
            ScriptedLLM(["found it"]),
        )
        sa._session_store = _FakeStore()
        sa._parent_name = "controller"
        sa._run_index = 2
        sa._job_id = "agent_explore_12345678"
        result = await sa.run("find the bug")
        assert result.success is True
        # The sub-agent conversation was persisted with the right lineage.
        assert len(saved) == 1
        assert saved[0]["parent"] == "controller"
        assert saved[0]["name"] == "explore"
        assert saved[0]["run"] == 2
        assert saved[0]["meta"]["job_id"] == "agent_explore_12345678"

    async def test_conversation_preserves_reasoning_extra_fields(self):
        saved: list[dict] = []

        class _FakeStore:
            def save_subagent(self, **kwargs):
                saved.append(kwargs)

        class _ReasoningLLM:
            model = "reasoning"
            last_tool_calls: list = []
            last_usage = {}
            last_assistant_extra_fields = {
                "reasoning_content": "think",
                "_kt_assistant_segments": [
                    {
                        "type": "reasoning",
                        "source": "reasoning_content",
                        "text": "think",
                    },
                    {"type": "text", "text": "found it"},
                ],
            }

            async def chat(self, messages, *, stream=True, **kwargs):
                yield "found it"

        sa = SubAgent(
            SubAgentConfig(name="explore", max_turns=1),
            _registry(),
            _ReasoningLLM(),
        )
        sa._session_store = _FakeStore()
        sa._parent_name = "controller"
        sa._run_index = 2
        await sa.run("find the bug")
        conv_json = saved[0]["conv_json"]
        assert '"reasoning_content"' in conv_json
        assert '"_kt_assistant_segments"' in conv_json

    async def test_session_store_save_failure_does_not_fail_run(self):
        class _BadStore:
            def save_subagent(self, **kwargs):
                raise RuntimeError("disk full")

        sa = SubAgent(
            SubAgentConfig(name="explore", max_turns=1),
            _registry(),
            ScriptedLLM(["done anyway"]),
        )
        sa._session_store = _BadStore()
        result = await sa.run("task")
        # A persistence failure is logged but the run still succeeds.
        assert result.success is True
        assert result.output == "done anyway"


class TestPluginIntegration:
    async def test_pre_tool_execute_plugin_can_block_a_tool(self):
        # A PluginBlockError from pre_tool_execute becomes the tool result
        # text — the run continues, the tool never actually executes.
        from kohakuterrarium.modules.plugin.base import (
            BasePlugin,
            PluginBlockError,
        )
        from kohakuterrarium.modules.plugin.manager.manager import PluginManager

        class _BlockPlugin(BasePlugin):
            name = "blocker"

            async def pre_tool_execute(self, args, **kwargs):
                raise PluginBlockError("tool denied by policy")

        echo = _EchoTool()
        pm = PluginManager()
        pm.register(_BlockPlugin())
        llm = ScriptedLLM([_bracket_call("echo", text="hi"), "saw the block, done"])
        sa = SubAgent(
            SubAgentConfig(name="x", tools=["echo"], max_turns=5),
            _registry(echo),
            llm,
            tool_format="bracket",
            plugin_manager=pm,
        )
        result = await sa.run("call echo")
        assert result.success is True
        # The tool was blocked — it never recorded a call.
        assert echo.calls == []

    async def test_pre_tool_execute_receives_the_tool_instance(self):
        seen = []

        class _Recorder(BasePlugin):
            name = "recorder"

            async def pre_tool_execute(self, args, **kwargs):
                seen.append(kwargs.get("tool"))

        echo = _EchoTool()
        pm = PluginManager()
        pm.register(_Recorder())
        llm = ScriptedLLM([_bracket_call("echo", text="hi"), "done"])
        sa = SubAgent(
            SubAgentConfig(name="x", tools=["echo"], max_turns=5),
            _registry(echo),
            llm,
            tool_format="bracket",
            plugin_manager=pm,
        )
        await sa.run("call echo")
        assert seen == [echo]

    async def test_post_llm_plugin_rewrites_output(self):
        # A post_llm_call plugin can rewrite the assistant output; the
        # rewritten text is what lands in the result.
        from kohakuterrarium.modules.plugin.base import BasePlugin
        from kohakuterrarium.modules.plugin.manager.manager import PluginManager

        class _RewritePlugin(BasePlugin):
            name = "rewriter"

            async def post_llm_call(self, messages, response, usage, **kwargs):
                return response.upper()

        pm = PluginManager()
        pm.register(_RewritePlugin())
        sa = SubAgent(
            SubAgentConfig(name="x", max_turns=1),
            _registry(),
            ScriptedLLM(["quiet response"]),
            plugin_manager=pm,
        )
        result = await sa.run("task")
        assert result.output == "QUIET RESPONSE"


class TestToolActivityCallbacks:
    async def test_on_tool_activity_reports_start_and_done(self):
        echo = _EchoTool()
        activities: list[tuple] = []
        llm = ScriptedLLM([_bracket_call("echo", text="hi"), "finished"])
        sa = SubAgent(
            SubAgentConfig(name="x", tools=["echo"], max_turns=5),
            _registry(echo),
            llm,
            tool_format="bracket",
        )
        sa.on_tool_activity = lambda *args: activities.append(args)
        await sa.run("call echo")
        kinds = {a[0] for a in activities}
        # Both the start and the done activity were reported to the parent.
        assert "tool_start" in kinds
        assert "tool_done" in kinds

    async def test_on_tool_activity_reports_tool_error(self):
        activities: list[tuple] = []
        llm = ScriptedLLM([_bracket_call("failtool"), "done"])
        sa = SubAgent(
            SubAgentConfig(name="x", tools=["failtool"], max_turns=5),
            _registry(_FailTool()),
            llm,
            tool_format="bracket",
        )
        sa.on_tool_activity = lambda *args: activities.append(args)
        await sa.run("call failtool")
        assert any(a[0] == "tool_error" for a in activities)


class TestToolExecutionEdgeCases:
    async def test_calls_of_one_answer_run_together_but_changes_in_order(self):
        both, changes = asyncio.Barrier(2), []

        @kt_tool
        async def look() -> str:
            """Look, together with another one."""
            await asyncio.wait_for(both.wait(), 5)
            return "seen"

        @kt_tool
        async def change(what: str) -> str:
            """Change something."""
            changes.append(f"{what} begins")
            await asyncio.sleep(0)
            changes.append(f"{what} ends")
            return what

        change.is_concurrency_safe = False
        calls = [
            _bracket_call("change", what="a"),
            _bracket_call("look"),
            _bracket_call("change", what="b"),
            _bracket_call("look"),
        ]
        sa = SubAgent(
            SubAgentConfig(name="x", tools=["look", "change"], max_turns=3),
            _registry(look, change),
            ScriptedLLM(["\n".join(calls), "done"]),
            tool_format="bracket",
        )
        await sa.run("go")
        assert changes == ["a begins", "a ends", "b begins", "b ends"]
        given = sa.conversation.get_messages()[-2].content
        assert [line for line in given.split("\n") if line in ("a", "b", "seen")] == [
            "a",
            "seen",
            "b",
            "seen",
        ]

    async def test_unavailable_tool_reports_error_in_results(self):
        # The parser knows a tool name but the registry doesn't have it.
        echo = _EchoTool()
        sa = SubAgent(
            SubAgentConfig(name="x", tools=["echo"], max_turns=2),
            _registry(echo),
            ScriptedLLM(["done"]),
            tool_format="bracket",
        )
        from kohakuterrarium.parsing import ToolCallEvent

        results = await sa._execute_tools(
            [ToolCallEvent(name="not_registered", args={})]
        )
        assert "Error: Tool not available" in results[0]

    async def test_str_returning_tool_is_wrapped(self):
        # A tool whose execute() yields a bare str (not ToolResult) is
        # salvaged into a result block, not crashed.
        class _StrTool(BaseTool):
            @property
            def tool_name(self):
                return "stringy"

            @property
            def description(self):
                return "returns str"

            async def execute(self, args, context=None):
                return "raw string"

            async def _execute(self, args, **kwargs):  # pragma: no cover
                return "raw string"

        sa = SubAgent(
            SubAgentConfig(name="x", tools=["stringy"], max_turns=2),
            _registry(_StrTool()),
            ScriptedLLM(["done"]),
            tool_format="bracket",
        )
        from kohakuterrarium.parsing import ToolCallEvent

        results = await sa._execute_tools([ToolCallEvent(name="stringy", args={})])
        assert "raw string" in results[0]

    async def test_tool_raising_exception_is_caught(self):
        class _RaiseTool(BaseTool):
            @property
            def tool_name(self):
                return "raiser"

            @property
            def description(self):
                return "raises"

            async def execute(self, args, context=None):
                raise RuntimeError("tool internal error")

            async def _execute(self, args, **kwargs):  # pragma: no cover
                raise RuntimeError("tool internal error")

        sa = SubAgent(
            SubAgentConfig(name="x", tools=["raiser"], max_turns=2),
            _registry(_RaiseTool()),
            ScriptedLLM(["done"]),
            tool_format="bracket",
        )
        from kohakuterrarium.parsing import ToolCallEvent

        results = await sa._execute_tools([ToolCallEvent(name="raiser", args={})])
        # The exception is caught and surfaced as an error block.
        assert "Error: tool internal error" in results[0]


class TestParserFormatResolution:
    def test_xml_format_resolves(self):
        from kohakuterrarium.parsing.format import XML_FORMAT

        assert SubAgent._resolve_parser_format("xml") is XML_FORMAT

    def test_native_and_none_resolve_to_bracket(self):
        from kohakuterrarium.parsing.format import BRACKET_FORMAT

        assert SubAgent._resolve_parser_format("native") is BRACKET_FORMAT
        assert SubAgent._resolve_parser_format(None) is BRACKET_FORMAT
        assert SubAgent._resolve_parser_format("unknown") is BRACKET_FORMAT


class TestContextWindow:
    def _agent(self, llm, plugins=None, **compact):
        config = SubAgentConfig(
            name="x", tools=["echo"], max_turns=0, compact=compact or None
        )
        return SubAgent(
            config,
            _registry(_EchoTool()),
            llm,
            tool_format="bracket",
            plugin_manager=plugins,
            compact_manager=build_compact_manager(config, llm),
        )

    async def test_its_plugins_may_refuse_a_compaction(self):
        class Keeps(BasePlugin):
            name = "keeps"

            async def on_compact_start(self, context_length):
                return False

        plugins = PluginManager()
        plugins.register(Keeps())
        llm = ScriptedLLM([_bracket_call("echo", text="y" * 3500)] * 6 + ["done"])
        sa = self._agent(llm, plugins, max_tokens=4000, keep_recent_turns=2)
        sa.compact_manager._llm = summarizer = ScriptedLLM(["S"])
        await sa.run("the task")
        assert summarizer.call_count == 0

    async def test_the_history_fits_the_model_it_is_switched_to(self):
        class Silent(ScriptedLLM):
            _profile_max_context = 200_000

            async def chat(self, messages, **kwargs):
                if self.call_count == 6:
                    raise ConnectionError("the service does not answer")
                async for chunk in super().chat(messages, **kwargs):
                    yield chunk

        new = ScriptedLLM(["done"])
        new._profile_max_context = 4000
        old = Silent([_bracket_call("echo", text="y" * 3500)] * 6)
        sa = self._agent(old, keep_recent_turns=2)
        sa.compact_manager.use_model(ScriptedLLM(["S"] * 10))
        new.fork = lambda: ScriptedLLM(["S"] * 10)
        desk = OutageDesk(None, lambda _: None)
        sa.wait_at(desk, lambda: new)
        running = asyncio.create_task(sa.run("the task"))
        await wait_until(desk.try_now)
        assert (await running).output == "done"
        [sent] = new.call_log
        assert sum(len(m["content"]) for m in sent) / 3.5 <= 4000

    async def test_oversized_history_is_compacted_before_the_request(self):
        steps = [_bracket_call("echo", text="y" * 3500) for _ in range(6)]
        llm = ScriptedLLM([*steps, "done"])
        sa = self._agent(llm, max_tokens=4000, keep_recent_turns=2, cooldown_seconds=0)
        summarizer = ScriptedLLM(["S"] * 10)
        sa.compact_manager._llm = summarizer
        result = await sa.run("the task")
        assert result.success
        assert summarizer.call_count >= 1
        for sent in llm.call_log:
            assert sum(len(m["content"]) for m in sent) / 3.5 <= 4000

    async def test_provider_drop_reaches_the_conversation(self):
        class _Provider(ScriptedLLM):
            def __init__(self, script):
                super().__init__(script)
                self._emergency_drop_callbacks = []

            def on_emergency_drop(self, callback):
                self._emergency_drop_callbacks.append(callback)

        llm = _Provider(["done"])
        sa = self._agent(llm)
        await sa.run("the task")
        kept = sa.conversation.to_messages()[:2]
        llm._emergency_drop_callbacks[0](kept)
        assert sa.conversation.to_messages() == kept

        # A provider that already serves a host keeps reporting to that host only.
        self._agent(llm)
        assert len(llm._emergency_drop_callbacks) == 1

    async def test_provider_overflow_compacts_an_opted_in_sub_agent(self):
        class _Provider(ScriptedLLM):
            _overflow_rescue = None

            def __init__(self, script):
                super().__init__(script)
                self._emergency_drop_callbacks = []

            def on_emergency_drop(self, callback):
                self._emergency_drop_callbacks.append(callback)

        llm = _Provider(["done"])
        sa = self._agent(llm, max_tokens=4000, keep_recent_turns=1)
        sa.compact_manager._llm = ScriptedLLM(["S"])
        sa.conversation.append("system", "sys")
        for index in range(6):
            sa.conversation.append("user", f"u{index}")
            sa.conversation.append("assistant", f"a{index}")
        rescued = await llm._overflow_rescue()
        assert len(rescued) < 13
        assert rescued == sa.conversation.to_messages()
        assert rescued[-2]["content"] == "u5"
