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
from kohakuterrarium.llm.message import FilePart, ImagePart, TextPart
from kohakuterrarium.llm.recovery.context_repair import ContextRepair
from kohakuterrarium.modules.plugin.base import (
    BasePlugin,
    PluginBlockError,
    ToolVisibility,
)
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
    async def test_what_it_had_said_is_in_the_result(self, how, tool_format):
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


class TestErrorHandling:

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
        assert "output truncated: " in text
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


class _Named(BaseTool):
    """A tool that answers what it is given, or raises it."""

    def __init__(self, name, answer, **config):
        super().__init__(ToolConfig(**config))
        self._name, self._answer = name, answer

    @property
    def tool_name(self):
        return self._name

    @property
    def description(self):
        return "answers what the test says"

    async def execute(self, args, context=None):
        if isinstance(self._answer, Exception):
            raise self._answer
        return self._answer


class _Calling(ScriptedLLM):
    """Calls one tool in the way of the format, then says that it is done."""

    def __init__(self, tool, native):
        super().__init__(["" if native else _bracket_call(tool), "done"])
        self._calls = [_NativeToolCall("call-1", tool, "{}")] if native else []
        self.offered = []

    async def chat(self, messages, *, tools=None, **kwargs):
        self.offered.append([tool.name for tool in tools or []])
        self.last_tool_calls = self._calls if self.call_count == 0 else []
        async for chunk in super().chat(messages, **kwargs):
            yield chunk


async def _one_call(tool, mode="native", *, call=None, plugins=()):
    """What the model reads of one call, the result of the run and its activities."""
    llm = _Calling(call or tool.tool_name, mode == "native")
    manager = PluginManager()
    for plugin in plugins:
        manager.register(plugin)
    sub_agent = SubAgent(
        SubAgentConfig(name="x", tools=[tool.tool_name]),
        _registry(tool),
        llm,
        tool_format=mode,
        plugin_manager=manager,
    )
    activities = []
    sub_agent.on_tool_activity = lambda *args: activities.append(args[0])
    result = await sub_agent.run("task")
    assert result.success is True
    return llm.call_log[1][-1]["content"], result, activities


class TestWhatTheModelReadsOfACall:
    @pytest.mark.parametrize("mode", ["native", "bracket"])
    @pytest.mark.parametrize("answer", [ToolResult(output="x" * 100), "x" * 100])
    async def test_a_long_output_is_cut_at_the_limit_of_the_tool(self, mode, answer):
        read, _, _ = await _one_call(_Named("large", answer, max_output=32), mode)
        assert read.startswith("[large]\n" + "x" * 32)
        assert "x" * 33 not in read and "68 of 100 bytes left out" in read

    @pytest.mark.parametrize(
        "output, error, kept",
        [
            ("small", None, False),
            ("x" * 100, None, True),
            ("small", "boom", False),
            ("x" * 100, "boom", True),
        ],
    )
    async def test_the_full_output_of_a_command_stays_only_when_it_is_named(
        self, tmp_path, output, error, kept
    ):
        raw = tmp_path / "full-output.log"
        raw.write_text(output, encoding="utf-8")
        answer = ToolResult(
            output=output, error=error, metadata={"raw_output_path": str(raw)}
        )
        read, _, _ = await _one_call(_Named("bash", answer, max_output=32))
        assert raw.exists() is kept and (raw.as_posix() in read) is kept
        head = "[bash] Error: boom\n" if error else "[bash]\n"
        assert read.startswith(head + output[:5])

    @pytest.mark.parametrize(
        "answer, called, says",
        [
            (RuntimeError("internal"), "tool", "Error: internal"),
            (ToolResult(error="blew up"), "tool", "Error: blew up"),
            ("never asked", "other", "Error: Tool not available"),
        ],
    )
    async def test_a_call_that_fails_is_an_answer_and_no_end(
        self, answer, called, says
    ):
        read, _, activities = await _one_call(_Named("tool", answer), call=called)
        assert says in read and activities == ["tool_start", "tool_error"]


async def test_calls_of_one_answer_run_together_but_changes_in_order():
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
    sub_agent = SubAgent(
        SubAgentConfig(name="x", tools=["look", "change"], max_turns=3),
        _registry(look, change),
        ScriptedLLM(["\n".join(calls), "done"]),
        tool_format="bracket",
    )
    await sub_agent.run("go")
    assert changes == ["a begins", "a ends", "b begins", "b ends"]
    given = sub_agent.conversation.get_messages()[-2].content.split("\n")
    told = [line for line in given if line in ("a", "b", "seen")]
    assert told == ["a", "seen", "b", "seen"]


class TestPluginsOfASubAgent:
    async def test_plugins_hide_block_and_rewrite(self):
        class Policy(BasePlugin):
            name = "policy"

            def get_tool_visibility(self, context):
                return ToolVisibility(hidden_tools=frozenset({"hidden"}))

            async def pre_tool_execute(self, args, tool=None, **kwargs):
                raise PluginBlockError(f"{tool.tool_name} denied by policy")

            async def post_llm_call(self, messages, response, usage, **kwargs):
                return response.upper()

        manager = PluginManager()
        manager.register(Policy())
        echo, llm = _EchoTool(), _Calling("echo", native=True)
        sub_agent = SubAgent(
            SubAgentConfig(name="x", tools=["echo", "hidden"]),
            _registry(echo, _Named("hidden", "secret")),
            llm,
            tool_format="native",
            plugin_manager=manager,
        )
        result = await sub_agent.run("call echo")
        assert llm.offered[0] == ["echo"]
        assert echo.calls == [] and "echo denied by policy" in str(llm.call_log[1][-1])
        assert result.output == "DONE"


class TestEndsOfARun:
    async def test_a_tool_the_parent_does_not_have_is_named_to_the_model(self):
        llm = ScriptedLLM(["finished"])
        config = SubAgentConfig(name="x", tools=["ghost_tool"])
        assert (await SubAgent(config, _registry(), llm).run("task")).success
        assert "ghost_tool" in llm.call_log[0][0]["content"]

    @pytest.mark.parametrize("left", [0, 1])
    async def test_a_used_up_budget_ends_the_run(self, left):
        echo = _EchoTool()
        sub_agent = SubAgent(
            SubAgentConfig(name="x", tools=["echo"], max_turns=10),
            _registry(echo),
            ScriptedLLM([_bracket_call("echo", text="x")] * 5),
            tool_format="bracket",
        )
        sub_agent.iteration_budget = IterationBudget(remaining=left, total=3)
        result = await sub_agent.run("loop")
        assert result.success is False and "BudgetExhausted" in result.error
        assert result.metadata["budget_exhausted"] is True
        assert len(echo.calls) == left

    async def test_an_error_of_the_provider_is_the_error_of_the_run(self):
        class Boom(ScriptedLLM):
            async def chat(self, messages, **kwargs):
                raise RuntimeError("provider exploded")
                yield

        result = await SubAgent(SubAgentConfig(name="x"), _registry(), Boom([])).run(
            "t"
        )
        assert result.success is False and "provider exploded" in result.error


async def test_tokens_add_up_and_cost_what_the_sub_agents_own_model_does():
    llm = _Calling("echo", native=True)
    llm.provider_name, llm.model = "codex", "gpt-6-sol"
    sub_agent = SubAgent(
        SubAgentConfig(name="x", tools=["echo"]),
        _registry(_EchoTool()),
        llm,
        tool_format="native",
    )
    updates = []
    sub_agent.on_tool_activity = lambda *args: updates.append(args)
    chat = llm.chat

    async def counted(messages, **kwargs):
        async for chunk in chat(messages, **kwargs):
            yield chunk
        llm.last_usage = {
            "prompt_tokens": 50_002,
            "completion_tokens": 0,
            "total_tokens": 50_002,
            "cached_tokens": 2,
        }

    llm.chat = counted
    result = await sub_agent.run("task")
    assert (result.prompt_tokens, result.cached_tokens) == (100_004, 4)
    assert result.total_tokens == result.cost["covered_tokens"] == 100_004
    assert result.cost["covered_usd"] == pytest.approx(0.2 + 0.8e-6)
    costs = [args[-1]["cost_usd"] for args in updates if args[0] == "token_update"]
    assert len(costs) == 2 and costs[-1] == result.cost["cost_usd"]


@pytest.mark.parametrize("disk_full", [False, True])
async def test_the_conversation_is_kept_with_its_reasoning(disk_full):
    saved = []

    class Store:
        def save_subagent(self, **row):
            if disk_full:
                raise OSError("disk full")
            saved.append(row)

    class Reasoning(ScriptedLLM):
        last_assistant_extra_fields = {
            "reasoning_content": "think",
            "_kt_assistant_segments": [{"type": "text", "text": "found it"}],
        }

    llm = Reasoning(["found it"])
    sub_agent = SubAgent(SubAgentConfig(name="explore"), _registry(), llm)
    sub_agent._session_store = Store()
    result = await sub_agent.run("find the bug")
    assert result.success is True and result.output == "found it"
    if not disk_full:
        [row] = saved
        assert '"reasoning_content"' in row["conv_json"]
        assert '"_kt_assistant_segments"' in row["conv_json"]
