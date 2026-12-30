"""One run of a sub-agent: its answers, its calls, its limits and its plugins."""

import asyncio
from pathlib import Path

import pytest

from kohakuterrarium import tool as kt_tool
from kohakuterrarium.core.budget import IterationBudget
from kohakuterrarium.core.conversation.context_snapshot import capture_context
from kohakuterrarium.core.conversation.conversation import Conversation
from kohakuterrarium.core.events import create_user_input_event
from kohakuterrarium.core.recovery.outage import OutageDesk
from kohakuterrarium.core.registry import Registry
from kohakuterrarium.errors import CutCallError, CutThoughtError
from kohakuterrarium.llm.media.reference import current_media_session_path
from kohakuterrarium.llm.message import FilePart, ImagePart, TextPart
from kohakuterrarium.llm.recovery.context_repair import ContextRepair
from kohakuterrarium.modules.plugin.base import (
    BasePlugin,
    PluginBlockError,
    ToolVisibility,
)
from kohakuterrarium.modules.subagent.base import SubAgent
from kohakuterrarium.modules.subagent.config import SubAgentConfig
from kohakuterrarium.modules.subagent.runtime_builders import build_compact_manager
from kohakuterrarium.modules.tool.base import BaseTool, ToolResult
from kohakuterrarium.modules.tool.media_policy import MediaPolicy
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.testing.llm import ScriptedLLM, ScriptEntry
from kohakuterrarium.utils.file.scope import FolderScope
from kohakuterrarium.utils.limits import Limits, current_limits, under
from kohakuterrarium.utils.timing.work_clock import waiting_for_person
from tests.helpers.waiting import wait_until
from tests.unit.modules.subagent.runs import (
    Holding,
    calling,
    echo,
    manager_of,
    plugins_of,
    run_of,
)

BOTH = pytest.mark.parametrize("fmt", ["native", "bracket"])


# ── calls and their results ─────────────────────────────────────────


@BOTH
async def test_calls_of_one_answer_run_together_and_are_answered_in_order(fmt):
    first_may_end, changes = asyncio.Event(), []

    @kt_tool
    async def look(at: str) -> str:
        """Look; the first one ends after the second."""
        if at == "a":
            await asyncio.wait_for(first_may_end.wait(), 30)
        first_may_end.set()
        return f"seen {at}"

    @kt_tool
    async def change(what: str) -> str:
        """Change something."""
        changes.append(f"{what} begins")
        await asyncio.sleep(0)
        changes.append(f"{what} ends")
        return f"changed {what}"

    change.is_concurrency_safe = False
    calls = [("look", {"at": "a"}), ("change", {"what": "x"})]
    calls += [("look", {"at": "b"}), ("change", {"what": "y"})]
    llm = ScriptedLLM([calling(fmt, *calls, text="Looking."), "Done."])
    manager = manager_of(llm, look, change, fmt=fmt)
    told = []
    manager._on_tool_activity = lambda *activity: told.append(activity)
    result, messages = await run_of(manager)

    assert result.success and result.output == "Looking.\n\nDone."
    assert result.metadata["tools_used"] == ["look", "change", "look", "change"]
    assert changes == ["x begins", "x ends", "y begins", "y ends"]
    given = str(messages[3:-1])
    places = [given.index(w) for w in ("seen a", "changed x", "seen b", "changed y")]
    assert places == sorted(places)
    # Each end names the call that it is the end of, however they overlap.
    begun = {extra["call"]: said for _, kind, _, said, _, extra in told[:4]}
    ends = {extra["call"]: said for _, kind, _, said, _, extra in told[4:]}
    assert [begun[c] for c, said in ends.items() if said == "seen b"] == ["at=b"]
    assert [begun[c] for c, said in ends.items() if said == "seen a"] == ["at=a"]


@BOTH
async def test_a_call_that_fails_or_may_not_run_is_answered_and_the_run_goes_on(fmt):
    @kt_tool
    async def breaks() -> str:
        """Break."""
        raise RuntimeError("tool internal error")

    ran = []

    @kt_tool
    async def secret() -> str:
        """Tell a secret."""
        ran.append("secret")
        return "x"

    class Policy(BasePlugin):
        name = "policy"
        hidden: frozenset[str] = frozenset()

        def get_tool_visibility(self, context):
            return ToolVisibility(hidden_tools=self.hidden)

        async def pre_tool_dispatch(self, call, context):
            if call.args.get("text") == "vetoed":
                raise PluginBlockError("not this text")

    policy = Policy()
    script = [
        calling(fmt, ("breaks", {}), ("echo", {"text": "vetoed"})),
        calling(fmt, ("secret", {})),
        "Done.",
    ]

    class HidesLater(ScriptedLLM):
        async def chat(self, messages, **kwargs):
            async for chunk in super().chat(messages, **kwargs):
                yield chunk
            policy.hidden = frozenset({"secret"})

    llm = HidesLater(script)
    result, messages = await run_of(
        manager_of(llm, breaks, echo, secret, plugins=[policy], fmt=fmt)
    )
    assert result.output == "Done." and ran == []
    answers = str(messages)
    assert "tool internal error" in answers and "not this text" in answers
    assert "echoed" not in answers and "secret" in str(messages[-2])


async def test_the_model_gets_the_tools_it_can_use_and_a_message_of_a_plugin():
    class Native(BaseTool):
        tool_name, description = "draw", "Draw a picture."
        is_provider_native = True
        provider_support = frozenset({"scripted"})

        async def _execute(self, args, **kwargs):
            return ToolResult(output="")

    class Plugin(BasePlugin):
        name = "tells"

        async def on_load(self, context):
            context.inject_event(create_user_input_event("from the plugin"))

        def get_tool_visibility(self, context):
            return ToolVisibility(hidden_tools=frozenset({"hidden"}))

    @kt_tool
    async def hidden() -> str:
        """Nobody sees this."""
        return ""

    class Seeing(ScriptedLLM):
        provider_name = "scripted"

        async def chat(self, messages, **kwargs):
            self.given = kwargs
            async for chunk in super().chat(messages, **kwargs):
                yield chunk

    llm = Seeing(["ok"])
    llm.provider_native_tools = frozenset({"draw"})
    await run_of(manager_of(llm, echo, hidden, Native(), plugins=[Plugin()]))
    tools = {tool.name: tool for tool in llm.given["tools"]}
    assert set(tools) == {"echo"}
    assert "run_in_background" not in str(tools["echo"].parameters)
    assert [tool.tool_name for tool in llm.given["provider_native_tools"]] == ["draw"]
    assert "from the plugin" in str(llm.call_log[0])


async def test_an_inline_command_is_answered_and_read():
    llm = ScriptedLLM(["[/info]echo[info/]", "I read it."])
    result, _ = await run_of(manager_of(llm, echo, fmt="bracket"))
    assert result.output == "I read it."
    assert "Give the text back." in str(llm.call_log[1])


@BOTH
async def test_the_former_name_of_a_tool_works_in_a_config_and_in_a_call(fmt):
    class Renamed(BaseTool):
        tool_name, description = "search_history", "Search."

        async def _execute(self, args, **kwargs):
            return ToolResult(output=f"found {args['query']}")

    script = [calling(fmt, ("search_memory", {"query": "hi"})), "Done."]
    manager = manager_of(ScriptedLLM(script), Renamed(), fmt=fmt)
    manager.register(SubAgentConfig(name="worker", tools=["search_memory"]))
    _, messages = await run_of(manager)
    assert "found hi" in str(messages[-2])


@BOTH
async def test_pictures_reach_the_model_and_long_words_are_cut(fmt):
    image = ImagePart(url="file:///synthetic/page.png", detail="high")
    film = FilePart(path="/synthetic/video.mp4", name="video.mp4", mime="video/mp4")

    class Shows(BaseTool):
        tool_name, description = "show", "Show a page."
        media_policy = MediaPolicy(persist=False, pinned=False)

        async def _execute(self, args, **kwargs):
            return ToolResult(output=[TextPart(text="x" * 100), image, film])

    shows = Shows()
    shows.config.max_output = 32
    llm = ScriptedLLM([calling(fmt, ("show", {})), "Done."])
    await run_of(manager_of(llm, shows, fmt=fmt))
    sent = llm.call_log[1]
    pictures = [
        part
        for message in sent
        if isinstance(message["content"], list)
        for part in message["content"]
        if part["type"] == "image_url"
    ]
    assert pictures == [image.to_dict()]
    assert "video.mp4" in str(sent)
    assert "x" * 32 in str(sent) and "x" * 100 not in str(sent)


async def test_its_tools_run_under_the_limits_of_the_account():
    seen = []

    @kt_tool
    async def look() -> str:
        """Look."""
        seen.append(current_limits())
        return "ok"

    look.runs_code = False
    limits = Limits(FolderScope)
    with under(limits):
        manager = manager_of(
            ScriptedLLM([calling("native", ("look", {})), "Done."]), look
        )
    await run_of(manager)
    assert seen == [limits]


# ── how a run ends ──────────────────────────────────────────────────


@pytest.mark.parametrize("fmt", ["native", "bracket"])
@pytest.mark.parametrize("how", ["timeout", "stop"])
async def test_what_it_had_said_is_in_the_result_of_a_cut_run(how, fmt):
    llm = Holding(["never"])
    manager = manager_of(llm, fmt=fmt, timeout=0.05 if how == "timeout" else 0)
    job = await manager.spawn("worker", "task")
    await asyncio.wait_for(llm.asked.wait(), 30)
    if how == "stop":
        await manager.cancel(job)
    result = await manager.wait_for(job, timeout=10)
    assert not result.success and result.output == "Half an answer"
    kept = manager.get_subagent_conversation(job)[-1]
    assert (kept["role"], kept["content"]) == ("assistant", "Half an answer")


@pytest.mark.parametrize("raised", [RuntimeError("it broke"), TimeoutError("it broke")])
async def test_a_fault_of_the_model_is_told_as_what_it_is(raised):
    class Breaks(ScriptedLLM):
        async def chat(self, messages, **kwargs):
            raise raised
            yield

    result, _ = await run_of(manager_of(Breaks(), timeout=30))
    assert not result.success and "it broke" in result.error


@pytest.mark.parametrize("cut", [1, 2])
@pytest.mark.parametrize(
    "fault, says",
    [
        (
            CutCallError("m", "max_output_tokens", "write", "x" * 2000),
            "after 2,000 characters",
        ),
        (CutThoughtError("m", reason="length"), "still thinking"),
        (None, "did not arrive"),
    ],
)
async def test_it_goes_on_after_an_answer_that_broke_by_itself(cut, fault, says):
    """Not after a second one in a row."""

    class _Broken(ScriptedLLM):
        async def chat(self, messages, **kwargs):
            async for chunk in super().chat(messages, **kwargs):
                if self.call_count > cut or fault is None:
                    yield chunk
            if self.call_count <= cut and fault is not None:
                raise fault

    llm = _Broken([*["</tool_call>"] * cut, "done"])
    result, messages = await run_of(manager_of(llm))
    assert llm.call_count == 2
    assert result.success == (cut == 1 or fault is None)
    assert len([one for one in messages if says in str(one)]) == 1
    if cut == 1:
        assert result.output.endswith("done")


@pytest.mark.parametrize("attended", [True, False])
async def test_the_time_limit_leaves_out_a_question_somebody_can_answer(attended):
    @kt_tool
    async def ask() -> str:
        """Ask the user."""
        with waiting_for_person(attended):
            await asyncio.sleep(0.6)
        return "allowed"

    llm = ScriptedLLM([calling("native", ("ask", {})), "finished"])
    result, _ = await run_of(manager_of(llm, ask, timeout=0.4))
    assert result.success is attended
    assert attended or "Timed out" in result.error


@pytest.mark.parametrize("limit", ["max_turns", "budget"])
async def test_a_limit_ends_the_run_and_the_result_says_so(limit):
    llm = ScriptedLLM([calling("native", ("echo", {"text": "again"}))] * 9)
    manager = manager_of(llm, echo, max_turns=2 if limit == "max_turns" else 0)
    manager.iteration_budget = IterationBudget(remaining=5, total=5)
    if limit == "budget":
        manager.iteration_budget = IterationBudget(remaining=2, total=2)
    result, messages = await run_of(manager)
    assert not result.success and result.turns == llm.call_count == 2
    assert messages[-1]["role"] == "tool"
    if limit == "max_turns":
        assert result.metadata["limit_reached"] == "max_turns"
    else:
        assert result.metadata["budget_exhausted"] is True


async def test_an_answer_without_words_is_not_told_as_nothing():
    result, _ = await run_of(manager_of(ScriptedLLM([ScriptEntry("")])))
    assert result.success and result.output


# ── its plugins ─────────────────────────────────────────────────────


@BOTH
async def test_an_answer_that_a_plugin_rewrites_keeps_its_calls(fmt):
    class Rewrites(BasePlugin):
        name = "rewrites"

        async def post_llm_call(self, messages, response, usage, **kwargs):
            return response.replace("quiet", "LOUD")

    script = [calling(fmt, ("echo", {"text": "hi"}), text="quiet one"), "quiet two"]
    llm = ScriptedLLM(script)
    result, _ = await run_of(manager_of(llm, echo, plugins=[Rewrites()], fmt=fmt))
    assert result.output == "LOUD one\n\nLOUD two"
    (said,) = [m for m in llm.call_log[1] if m["role"] == "assistant"]
    assert "echo" in str(said) and "LOUD one" in said["content"]


async def test_its_own_plugins_give_its_tools_their_services():
    class Offers(BasePlugin):
        name = "offers"

        def runtime_services(self, context):
            return {"own_service": "here"}

        async def pre_tool_execute(self, args, **kwargs):
            return {"text": args["text"].upper()}

    class Uses(BaseTool):
        tool_name, description = "use", "Use the service."
        needs_context = True

        async def _execute(self, args, context=None, **kwargs):
            service = context.runtime_services.get("own_service")
            return ToolResult(output=f"{args['text']} {service}")

    llm = ScriptedLLM([calling("native", ("use", {"text": "hi"})), "Done."])
    manager = manager_of(llm, Uses(), plugins=[Offers()])
    _, messages = await run_of(manager)
    assert messages[-2]["content"] == "HI here"


# ── what it costs and what it is told of ────────────────────────────


async def test_tokens_cost_what_its_own_model_does():
    usage = {"prompt_tokens": 100_004, "completion_tokens": 0, "cached_tokens": 4}
    llm = ScriptedLLM(
        [
            ScriptEntry("", calls=[("echo", {"text": "a"})], usage=usage),
            ScriptEntry("Done.", usage=usage),
        ]
    )
    llm.provider_name, llm.model = "codex", "gpt-6-sol"
    manager = manager_of(llm, echo)
    told = []
    manager._on_tool_activity = lambda *activity: told.append(activity)
    result, _ = await run_of(manager)
    # 100_000 new tokens at 2 dollars and 4 cached ones at 0.2, per million.
    assert result.cost["covered_usd"] == pytest.approx(2 * (0.2 + 0.8e-6))
    assert result.total_tokens == 200_008 and result.cached_tokens == 8
    updates = [activity[-1] for activity in told if activity[1] == "token_update"]
    assert [update["total_tokens"] for update in updates] == [100_004, 200_008]


async def test_its_model_reads_pictures_beside_the_session_they_are_in(tmp_path):
    seen = []

    class Looks(ScriptedLLM):
        def fork(self):
            return Looks(self.script)

        async def chat(self, messages, **kwargs):
            seen.append(current_media_session_path())
            async for chunk in super().chat(messages, **kwargs):
                yield chunk

    store = SessionStore(str(tmp_path / "s.kohakutr"))
    try:
        manager = manager_of(Looks(["done"]))
        manager._session_store, manager._parent_name = store, "root"
        other = {"session_path": "other.kohakutr"}
        for snapshot in (None, capture_context(Conversation(), provenance=other)):
            job = await manager.spawn("worker", "look", snapshot=snapshot)
            assert (await manager.wait_for(job)).success
        assert seen == [Path(store.path), Path("other.kohakutr")]
    finally:
        store.close()


# ── a conversation that does not fit ────────────────────────────────


class _Provider(ScriptedLLM):
    """Reports what it changes in a refused request, as the real ones do."""

    _overflow_rescue = None

    def __init__(self, script=("done",)):
        super().__init__(list(script))
        self._emergency_drop_callbacks = []
        self.repairs = []

    def on_emergency_drop(self, callback):
        self._emergency_drop_callbacks.append(callback)

    def on_context_repair(self, callback):
        self.repairs.append(callback)


def _agent(llm, plugins=None, **compact):
    config = SubAgentConfig(
        name="x", tools=["echo"], max_turns=0, compact=compact or None
    )
    registry = Registry()
    registry.register_tool(echo)
    return SubAgent(
        config,
        registry,
        llm,
        tool_format="native",
        plugin_manager=plugins,
        compact_manager=build_compact_manager(config, llm),
    )


def _long(times):
    return [calling("native", ("echo", {"text": "y" * 3500})) for _ in range(times)]


@pytest.mark.parametrize("refused", [True, False])
async def test_a_long_history_is_compacted_unless_its_plugins_refuse(refused):
    class Keeps(BasePlugin):
        name = "keeps"

        async def on_compact_start(self, context_length):
            return not refused

    llm = ScriptedLLM([*_long(6), "done"])
    agent = _agent(
        llm,
        plugins_of(Keeps()),
        max_tokens=4000,
        keep_recent_turns=2,
        cooldown_seconds=0,
    )
    agent.compact_manager.use_model(ScriptedLLM(["S"] * 10))
    assert (await agent.run("the task")).success
    longest = max(sum(len(str(m)) for m in sent) for sent in llm.call_log)
    assert (longest / 3.5 > 5000) is refused


async def test_the_history_fits_the_model_it_is_switched_to():
    class Silent(ScriptedLLM):
        _profile_max_context = 200_000

        async def chat(self, messages, **kwargs):
            if self.call_count == 6:
                raise ConnectionError("the service does not answer")
            async for chunk in super().chat(messages, **kwargs):
                yield chunk

    new = ScriptedLLM(["done"])
    new._profile_max_context = 4000
    new.fork = lambda: ScriptedLLM(["S"] * 10)
    agent = _agent(Silent(_long(6)), keep_recent_turns=2)
    desk = OutageDesk(None, lambda _: None)
    agent.wait_at(desk, lambda: new)
    running = asyncio.create_task(agent.run("the task"))
    await wait_until(desk.try_now)
    assert (await running).output == "done"
    [sent] = new.call_log
    assert sum(len(str(m["content"])) for m in sent) / 3.5 <= 4000


async def test_what_the_provider_changes_reaches_the_conversation():
    llm = _Provider()
    agent = _agent(llm, max_tokens=4000, keep_recent_turns=1)
    agent.compact_manager.use_model(ScriptedLLM(["S"]))
    talk = agent.conversation
    talk.append("system", "sys")
    for index in range(6):
        talk.append("user", [TextPart(text=f"u{index}"), ImagePart(url="data:x")])
        talk.append("assistant", f"a{index}")

    llm.repairs[0](ContextRepair("strip_media", "newest", "invalid image"))
    assert "invalid image" in str(talk.to_messages()[-2]["content"])

    rescued = await llm._overflow_rescue()
    assert len(rescued) < 13 and rescued == talk.to_messages()
    assert "u5" in str(rescued[-2])

    llm._emergency_drop_callbacks[0](rescued[:2])
    assert talk.to_messages() == rescued[:2]
    # A provider that already serves a host keeps reporting to that host only.
    _agent(llm)
    assert len(llm._emergency_drop_callbacks) == 1
