"""A real :class:`Agent` with a scripted model: its life, its turns and what joins them."""

import asyncio
from contextlib import closing

import pytest

from kohakuterrarium import tool as kt_tool
from kohakuterrarium.core.agent import Agent
from kohakuterrarium.core.config.types import (
    AgentConfig,
    InputConfig,
    OutputConfig,
)
from kohakuterrarium.core.events import TriggerEvent, create_user_input_event
from kohakuterrarium.core.output_wiring import OutputWiringEntry
from kohakuterrarium.core.termination import TerminationDecision
from kohakuterrarium.core.turn import TurnCapture
from kohakuterrarium.errors import (
    AgentNotRunningError,
    ConflictError,
    CutCallError,
    ResponseStreamError,
    UnusableResponseError,
)
from kohakuterrarium.llm.message import ImagePart, TextPart
from kohakuterrarium.modules.input.base import BaseInputModule
from kohakuterrarium.modules.plugin.base import BasePlugin
from kohakuterrarium.modules.subagent.config import SubAgentConfig
from kohakuterrarium.modules.tool.base import BaseTool, ExecutionMode, ToolResult
from kohakuterrarium.session.resume.resume import inject_saved_state
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.testing.llm import ScriptedLLM, ScriptEntry
from kohakuterrarium.testing.output import OutputRecorder
from tests.helpers.creatures.at_work import at_work
from tests.helpers.models.response_stream import InterruptedResponseLLM
from tests.helpers.waiting import DEFAULT_TIMEOUT, wait_until

WORK, ECHO = "[/work][work/]", "[/echo][echo/]"


@kt_tool
async def echo() -> str:
    """Answer at once."""
    return "heard"


class _Work(BaseTool):
    """Works until it is released. The turn waits for it unless it is of the background."""

    tool_name = "work"
    description = "Work on."

    def __init__(self, *, background: bool = False):
        super().__init__()
        self.background = background
        self.started, self.release = asyncio.Event(), asyncio.Event()

    @property
    def execution_mode(self):
        if self.background:
            return ExecutionMode.BACKGROUND
        return ExecutionMode.DIRECT

    async def _execute(self, args, **kwargs):
        self.started.set()
        await self.release.wait()
        return ToolResult(output="the work")


class _Receivers:
    """Stands for the creatures that an output is wired to."""

    def __init__(self, agent):
        self.calls: list[dict] = []
        agent._wiring_resolver = self

    @property
    def told(self) -> list[str]:
        return [call["content"] for call in self.calls]

    async def emit(self, **kwargs):
        self.calls.append(kwargs)

    async def tell_creator(self, **kwargs):
        """It has none."""

    async def rests(self):
        """Nobody waits for it."""


@pytest.fixture
def make_agent(tmp_path):
    """Build an agent whose model follows ``script`` and whose output is recorded."""

    def build(script=("OK",), *, llm=None, **config):
        settings = {
            "name": "test_agent",
            "system_prompt": "You are a test agent.",
            "include_hints_in_prompt": False,
            "tool_format": "bracket",
            "agent_path": tmp_path,
            "input": InputConfig(type="none"),
            "output": OutputConfig(type="stdout"),
            **config,
        }
        agent = Agent(AgentConfig(**settings), llm=llm or ScriptedLLM(list(script)))
        agent.output_router.default_output = OutputRecorder()
        return agent

    return build


def _session(path) -> SessionStore:
    store = SessionStore(str(path))
    store.init_meta(
        session_id="s1",
        config_type="agent",
        config_path="x",
        pwd=str(path.parent),
        agents=["test_agent"],
    )
    return store


# ── its model, its limits, its life ──────────────────────────────


class TestLLMInstanceInjection:
    def _cfg(self, tmp_path):
        return AgentConfig(name="inject_agent", agent_path=tmp_path)

    async def test_invalid_llm_type_raises_immediately(self, tmp_path):
        with pytest.raises(TypeError, match="llm= accepts"):
            Agent(self._cfg(tmp_path), llm=12345)

    @pytest.mark.real_llm_provider
    async def test_unresolvable_selector_raises_when_strict(self, tmp_path):
        with pytest.raises(ValueError):
            Agent(self._cfg(tmp_path), llm="ghost/selector")


async def test_a_plugin_stops_a_creature_without_limits_of_its_own(make_agent):
    class _Stopper(BasePlugin):
        name = "stopper"

        def contribute_termination_check(self):
            return lambda ctx: TerminationDecision(
                ctx.last_output == "stop here", "enough"
            )

    agent = make_agent(["go on", "stop here"])
    agent.plugins.register(_Stopper())
    async with agent:
        await agent.run("one")
        assert agent.is_running
        await agent.run("two", raise_on_error=False)
        assert not agent.is_running
    (why,) = agent.output_router.default_output.activities_of_type("processing_error")
    assert "enough" in why.detail


async def test_an_agent_that_does_not_run_refuses_a_person_and_drops_the_rest(
    make_agent,
):
    """What a trigger still sends while the agent stops is no fault."""
    agent = make_agent()
    with pytest.raises(AgentNotRunningError):
        await agent.inject_input("hi")
    assert not await agent.inject_event(TriggerEvent(type="trigger", content="tick"))
    assert agent.llm.call_count == 0


async def test_an_event_that_is_waited_for_is_rejected_while_paused(make_agent):
    """A Drive tries again by itself, so one that was also kept would come twice."""
    agent = make_agent()
    async with agent:
        agent.pause()
        event = TriggerEvent(
            type="drive_ready",
            content="goal",
            context={"correlation_id": "d1"},
            stackable=False,
        )
        assert (await agent.run_event(event, timeout=30)).status == "rejected"
        assert not agent.has_pending_mid_turn_inputs
        assert agent.llm.call_count == 0


# ── the messages of a turn ───────────────────────────────────────


class _TurnInputProbeTool(BaseTool):
    """Direct tool recording ``agent.turn_input_ids`` from inside the turn.

    The first call parks on ``release`` (when given) so a test can fold
    input into the running turn; a cancelled call still records.
    """

    def __init__(self, agent, release: asyncio.Event | None = None):
        super().__init__()
        self.agent = agent
        self.release = release
        self.started = asyncio.Event()
        self.seen: list[tuple[str, ...]] = []

    @property
    def tool_name(self):
        return "probe"

    @property
    def description(self):
        return "probe"

    @property
    def execution_mode(self):
        return ExecutionMode.DIRECT

    async def _execute(self, args, **kwargs):
        self.seen.append(self.agent.turn_input_ids)
        self.started.set()
        if self.release is not None and len(self.seen) == 1:
            try:
                await self.release.wait()
            except asyncio.CancelledError:
                self.seen.append(self.agent.turn_input_ids)
                raise
        return ToolResult(output="probed")


_PROBE_CALL = "[/probe]\n@@msg=x\n[probe/]"


def _with_probe(agent, release: asyncio.Event | None = None):
    tool = _TurnInputProbeTool(agent, release)
    agent.add_tool(tool)
    return tool


class TestTurnInputIds:
    async def test_mid_turn_fold_appends_fresh_inputs_only(self, make_agent):
        release = asyncio.Event()
        agent = make_agent([_PROBE_CALL, _PROBE_CALL, "done"])
        tool = _with_probe(agent, release)
        await agent.start()
        turn = asyncio.create_task(
            agent.inject_input("first", source="web", pending_id="web-1")
        )
        try:
            await asyncio.wait_for(tool.started.wait(), timeout=30)
            folded = await agent.inject_input(
                "second", source="web", pending_id="web-2"
            )
            assert folded is False
            channel = TriggerEvent(
                type="channel_message", content="ch", prompt_override="ch"
            )
            channel.context["pending_id"] = "chan-1"
            assert await agent._process_event(channel) is False
            assert agent.turn_input_ids == ("web-1",)
            # What a turn has taken is sent: nobody changes it or takes it back.
            assert not agent.edit_pending("web-1", "too late")
            assert not agent.cancel_pending("web-1")
            release.set()
            assert await asyncio.wait_for(turn, timeout=30) is True
            assert tool.seen == [("web-1",), ("web-1", "web-2")]
            assert agent.turn_input_ids == ()
        finally:
            release.set()
            await agent.stop()
            await asyncio.gather(turn, return_exceptions=True)

    async def test_withdrawn_envelope_is_left_out(self, make_agent):
        release = asyncio.Event()
        agent = make_agent([_PROBE_CALL, "done"])
        tool = _with_probe(agent, release)
        await agent.start()
        event = create_user_input_event("owned", source="web")
        event.context["pending_id"] = "web-1"
        request = asyncio.create_task(agent.run_event(event))
        try:
            await asyncio.wait_for(tool.started.wait(), timeout=30)
            request.cancel()
            await asyncio.gather(request, return_exceptions=True)
            assert tool.seen == [("web-1",), ()]
            assert agent.turn_input_ids == ()
        finally:
            release.set()
            await agent.stop()


# ── its session ──────────────────────────────────────────────────


class TestAttachSessionStore:
    async def test_plugins_hear_once_of_each_session(self, make_agent, tmp_path):
        class _Attached(BasePlugin):
            name = "attached"
            stores: list = []

            async def on_session_attach(self):
                self.stores.append(agent.session_store.path)

        agent = make_agent()
        agent.plugins.register(plugin := _Attached())
        with (
            closing(SessionStore(str(tmp_path / "a.kohakutr"))) as store,
            closing(SessionStore(str(tmp_path / "b.kohakutr"))) as other,
        ):
            heard = []
            for attached in (store, other, store):
                agent.attach_session_store(attached)
                heard.append(attached.path)
                await wait_until(lambda: len(plugin.stores) == len(heard))
                # The same one again, or none, is nothing new.
                for again in (attached, None):
                    agent.attach_session_store(again)
                    await asyncio.sleep(0.01)
                assert plugin.stores == heard

    @pytest.mark.parametrize(
        "options", ["native_tool_options", "plugin_options", "tool_options"]
    )
    async def test_saved_options_that_cannot_be_applied_do_not_stop_the_attach(
        self, make_agent, tmp_path, options
    ):
        def boom():
            raise RuntimeError("apply failed")

        agent = make_agent()
        getattr(agent, options).apply = boom
        with closing(_session(tmp_path / "s.kohakutr")) as store:
            agent.attach_session_store(store)
            assert agent.session_store is store


class _ShowsThePast(OutputRecorder):
    async def on_resume(self, events):
        self.past = events


class _HasNothing(BaseInputModule):
    """Gives nothing three times, and looks at the clocks of its agent meanwhile."""

    def __init__(self, agent):
        super().__init__()
        self.agent = agent
        self.asked, self.clocks = 0, []

    async def get_input(self):
        await asyncio.sleep(0)
        self.asked += 1
        self.clocks = [one.trigger_id for one in self.agent.trigger_manager.list()]
        self.exit_requested = self.asked == 3
        return None


async def test_a_resumed_agent_shows_the_past_and_has_its_clocks_again(
    make_agent, tmp_path
):
    """A trigger that cannot be made any more is left out, and the others come back."""
    timer = {
        "trigger_id": "clock",
        "type": "TimerTrigger",
        "module": "kohakuterrarium.modules.trigger.timer",
        "data": {"interval": 3600, "prompt": "look"},
    }
    gone = {**timer, "trigger_id": "gone", "module": "no_such_module"}
    with closing(_session(tmp_path / "s.kohakutr")) as store:
        first = make_agent(["hi"])
        first.attach_session_store(store)
        async with first:
            await first.run("hello")
        store.save_state("test_agent", triggers=[gone, timer])
        agent = make_agent()
        inject_saved_state(agent, store, "test_agent")
        agent.input = idle = _HasNothing(agent)
        agent.output_router.default_output = shown = _ShowsThePast()
        await asyncio.wait_for(agent.run_forever(), 30)
    assert "hello" in [event.get("content") for event in shown.past]
    assert (idle.asked, idle.clocks) == (3, ["clock"])


@pytest.mark.parametrize("action", ["stop", "interrupt"])
async def test_the_call_of_an_answer_that_broke_off_can_be_stopped(make_agent, action):
    """The turn has failed already and only waits for the call that it started."""
    llm = InterruptedResponseLLM([f"{WORK}partial", "continued"])
    agent = make_agent(llm=llm, outage=False)
    agent.add_tool(work := _Work())
    capture = TurnCapture()
    agent.output_router.add_secondary(capture)
    await agent.start()
    turn = asyncio.create_task(agent.run("incomplete response", raise_on_error=False))
    try:
        await asyncio.wait_for(work.started.wait(), 30)
        await wait_until(
            lambda: any(a.kind == "processing_error" for a in capture.activities)
        )
        (job,) = agent.executor.get_running_jobs()
        assert not turn.done()
        if action == "stop":
            await asyncio.wait_for(agent.stop(), 30)
        else:
            agent.interrupt()
        await asyncio.wait_for(turn, 30)
        await wait_until(lambda: not agent.model_calls)
        assert agent.executor.get_result(job.job_id).cancelled
        ends = [
            a
            for a in capture.activities
            if a.kind in ("tool_done", "tool_error")
            and a.metadata.get("job_id") == job.job_id
        ]
        assert len(ends) == 1
        assert llm.call_count == 1
        if action == "interrupt":
            assert (await agent.run("continue", timeout=10)).text == "continued"
    finally:
        await agent.stop()
        await asyncio.gather(turn, return_exceptions=True)


# ── a tool call that the output limit cut ────────────────────────


class _CutLLM(ScriptedLLM):
    """Breaks off inside a call wherever an answer of its script ends with ``cut``."""

    async def chat(self, messages, **kwargs):
        said = "".join([chunk async for chunk in super().chat(messages, **kwargs)])
        yield said.removesuffix("cut")
        if said.endswith("cut"):
            raise CutCallError("m", "max_output_tokens", "write", "x" * 2000)


async def test_a_model_goes_on_after_a_cut_call_unless_it_is_cut_twice_in_a_row(
    make_agent,
):
    """A whole answer between them lets the turn go on after a second one too."""
    script = ["cut", f"One.{ECHO}", "I write.cut", "Two.", "cut", "cut", "never asked"]
    llm = _CutLLM([ScriptEntry(one) for one in script])
    wiring = [OutputWiringEntry(to="other")]
    agent = make_agent(llm=llm, outage=False, output_wiring=wiring)
    agent.add_tool(echo)
    receivers, capture = _Receivers(agent), TurnCapture()
    async with agent:
        result = await agent.run("work")
        assert result.status == "ok"
        assert result.text == "One.\n\nI write.\n\nTwo."
        assert receivers.calls[-1]["content"] == "Two."
        told = [
            str(message["content"])
            for message in llm.call_log[-1]
            if "`write`, after 2,000 characters" in str(message["content"])
        ]
        assert len(told) == 2
        agent.output_router.add_secondary(capture)
        failed = await agent.run("again", raise_on_error=False)
        assert failed.status == "error" and llm.call_count == 6
    [error] = [a for a in capture.activities if a.kind == "processing_error"]
    assert error.metadata["response_outcome"]["cut_call"]["size"] == 2000


# ── what the creatures it is wired to are told ───────────────────


class TestOutputWiringEmit:
    @pytest.mark.parametrize(
        "error",
        [
            ResponseStreamError(),
            UnusableResponseError("declined", reason="refusal"),
            UnusableResponseError("declined", reason="refusal", keep_text=True),
        ],
    )
    async def test_a_failed_or_unusable_response_is_told_without_its_content(
        self, make_agent, error
    ):
        llm = InterruptedResponseLLM(
            [
                ScriptEntry("first output"),
                ScriptEntry("partial", match="incomplete response"),
                ScriptEntry("fresh output", match="recover"),
                ScriptEntry("", match="incomplete response"),
            ]
        )
        llm.error = error
        content = OutputWiringEntry(to="receiver")
        ping = OutputWiringEntry(to="observer", with_content=False)
        agent = make_agent(llm=llm, outage=False, output_wiring=[content, ping])
        receivers = _Receivers(agent)
        async with agent:
            assert (await agent.run("hello")).text == "first output"
            failed = await agent.run("incomplete response", raise_on_error=False)
            assert failed.status == "error" and failed.text == "partial"
            assert (await agent.run("recover")).text == "fresh output"
            agent.config.output_wiring = [content]
            failed = await agent.run("incomplete response", raise_on_error=False)
            assert failed.status == "error" and failed.text == ""
        seen = [
            (one["turn_index"], one["content"], one["entries"], bool(one["note"]))
            for one in receivers.calls
        ]
        assert seen == [
            (1, "first output", [content, ping], False),
            (2, "", [content, ping], True),
            (3, "fresh output", [content, ping], False),
            (4, "", [content], True),
        ]

    @pytest.mark.parametrize("ends_with_the_turn", [True, False])
    async def test_a_turn_that_left_work_behind_is_told_with_its_result(
        self, make_agent, ends_with_the_turn
    ):
        """Once, also when the work ends in the moment between the last word of the turn
        and its end. A turn that left nothing behind does not wait for that work."""

        class _Ends(BasePlugin):
            name = "ends"

            async def on_turn_end(self, **kwargs):
                if ends_with_the_turn and not work.release.is_set():
                    work.release.set()
                    await wait_until(lambda: agent.has_pending_mid_turn_inputs)

        between = [] if ends_with_the_turn else ["Meanwhile."]
        agent = make_agent(
            [f"On it.\n{WORK}", *between, "The result."],
            output_wiring=[OutputWiringEntry(to="other")],
        )
        agent.add_tool(work := _Work(background=True))
        agent.plugins.register(_Ends())
        receivers = _Receivers(agent)
        async with agent:
            assert (await agent.run("hi", timeout=10)).ok
            if not ends_with_the_turn:
                assert receivers.told == []
                await agent.run("and now?", timeout=10)
                assert receivers.told == between
                work.release.set()
            await wait_until(lambda: "The result." in receivers.told)
            await wait_until(lambda: not agent.is_processing)
        assert receivers.told == [*between, "The result."]

    async def test_the_end_of_a_job_that_joins_the_turn_owes_nothing(self, make_agent):
        """No turn follows for that job, so the one it joined tells the others."""
        agent = make_agent(
            [WORK, "wait", "here is the result"],
            output_wiring=[OutputWiringEntry(to="other")],
        )
        agent.add_tool(work := _Work(background=True))
        receivers = _Receivers(agent)
        async with agent:
            assert (await agent.run("hi", timeout=10)).ok
            assert receivers.told == []
            async with at_work(agent, "and now?"):
                work.release.set()
                await wait_until(lambda: agent.has_pending_mid_turn_inputs)
            await wait_until(lambda: receivers.told)
            assert receivers.told == ["here is the result"]


async def test_the_tokens_of_a_turn_are_its_own(make_agent):
    """Those of thinking are named only by a turn whose model told them."""

    def spent(prompt, completion, **more):
        total = prompt + completion
        return {
            "prompt_tokens": prompt,
            "completion_tokens": completion,
            "total_tokens": total,
            **more,
        }

    agent = make_agent(
        [
            ScriptEntry(ECHO, usage=spent(100, 40, reasoning_tokens=30)),
            ScriptEntry("Done!", usage=spent(150, 20, reasoning_tokens=12)),
            ScriptEntry("Plain.", usage=spent(200, 5)),
        ]
    )
    agent.add_tool(echo)
    async with agent:
        reasoned = (await agent.run("run echo")).usage
        plain = (await agent.run("again")).usage
    assert (reasoned["completion_tokens"], reasoned["reasoning_tokens"]) == (60, 42)
    assert plain["completion_tokens"] == 5 and "reasoning_tokens" not in plain


async def test_the_notice_of_a_message_in_parts_carries_its_text(make_agent):
    parts = [
        {"type": "text", "text": "look at this"},
        {"type": "image_url", "image_url": {"url": "data:image/png;base64,AA"}},
    ]
    context = {"channel": "team", "sender": "human", "raw_content": parts}
    event = TriggerEvent(type="channel_message", content=parts, context=context)
    async with make_agent() as agent:
        agent.trigger_manager.on_trigger_fired("trigger_xyz", event)
    shown = event.notice.metadata["content"]
    assert isinstance(shown, str)
    assert shown.startswith("look at this\n[") and "base64" not in shown


# ── sub-agents that a turn starts ────────────────────────────────


class TestSubAgents:
    @pytest.mark.parametrize("notify", [True, False])
    async def test_a_sub_agent_goes_on_behind_its_turn(self, make_agent, notify):
        release = asyncio.Event()

        class Scout(ScriptedLLM):
            async def chat(self, messages, **kwargs):
                await release.wait()
                yield "scouted"

        call = ScriptEntry(match="go", calls=[("explore", {"task": "scout area"})])
        agent = make_agent([call, ScriptEntry("fine")], tool_format="native")
        agent.subagent_manager.llm = Scout()
        agent.subagent_manager.register(
            SubAgentConfig(
                name="explore", notify_controller_on_background_complete=notify
            )
        )
        await agent.start()
        conversation = agent.controller.conversation
        try:
            assert (await agent.run("go", timeout=10)).ok
            ((jid, scout),) = agent.model_calls.items()
            assert scout.background
            (answer,) = [m for m in conversation.get_messages() if m.role == "tool"]
            assert (answer.tool_call_id, answer.name) == ("call-1-0", "explore")
            assert answer.metadata == {
                "job_id": jid,
                "tool_result_phase": "pending",
            }
            with pytest.raises(ConflictError):
                await agent.regenerate_last_response()
            release.set()
            await wait_until(lambda: not agent.model_calls, timeout=DEFAULT_TIMEOUT)
            await wait_until(lambda: not agent.is_processing)
            await agent.inject_input("after settlement")
            said = [m.content for m in conversation.get_messages() if m.role == "user"]
            end = [f"[Sub-agent {jid} completed]\nscouted"] if notify else []
            assert said == ["go", *end, "after settlement"]
            await agent.regenerate_last_response()
        finally:
            release.set()
            await agent.stop()

    async def test_its_start_names_the_model_it_runs_on(self, make_agent):
        agent = make_agent(["[/explore]inspect[explore/]", "seen"])
        agent.llm.model = "gpt-child-actual"
        agent.llm._llm_identifier = "openai/child-profile@reasoning=high"
        agent.subagent_manager.llm = agent.llm
        agent.subagent_manager.register(SubAgentConfig(name="explore", model="parent"))
        async with agent:
            turn = await agent.run("go", timeout=10)
        start = next(a for a in turn.activities if a.kind == "subagent_start")
        assert start.metadata["model"] == "gpt-child-actual"
        assert start.metadata["llm_name"] == "openai/child-profile@reasoning=high"


# ── background work and Drives ───────────────────────────────────


async def test_pictures_of_a_job_join_the_turn_as_pictures(make_agent):
    picture = "data:image/png;base64,xyz"
    parts = [TextPart(text="rendered chart"), ImagePart(url=picture)]
    async with make_agent(["one", "two"]) as agent:
        async with at_work(agent):
            agent.post_event(
                TriggerEvent(type="tool_complete", content=parts, job_id="plot_1")
            )
        await wait_until(lambda: not agent.is_processing)
        said = agent.controller.conversation.get_messages()
        joined = [m for m in said if m.role == "user"][-1]
    assert [part.url for part in joined.get_images()] == [picture]
    texts = joined.get_text_content()
    assert "[Tool plot_1 completed]" in texts and "rendered chart" in texts


@pytest.mark.parametrize("beside, asked", [("", 1), (ECHO, 2)])
async def test_a_call_in_the_text_that_goes_on_asks_for_no_answer(
    make_agent, beside, asked
):
    """The model is told that it runs together with the results of other calls."""
    agent = make_agent([WORK + beside, "I wait."])
    agent.add_tool(echo)
    agent.add_tool(_Work(background=True))
    async with agent:
        await agent.run("go", timeout=10)
        assert agent.llm.call_count == asked
        told = "running in background as job work_" in str(agent.llm.last_messages)
        assert told is (asked == 2)


class TestDriveTurns:
    async def test_a_stop_ends_the_drives_that_wait_as_stopped_by_the_user(
        self, make_agent
    ):
        """Their dispatcher pauses them then; it would try again after a failure."""
        ready = TriggerEvent(
            type="drive_ready",
            content="",
            context={"drive_id": "goal-1"},
            stackable=False,
        )
        async with make_agent(["one", "two"]) as agent, at_work(agent):
            waits = agent._enqueue_awaiting(ready, TurnCapture())
            agent.interrupt()
            outcome = await asyncio.wait_for(waits.future, 30)
            assert outcome.status == "interrupted" and outcome.interrupted_by_user
            assert not agent.has_pending_mid_turn_inputs
        assert "goal-1" not in str(agent.llm.call_log)

    async def test_only_a_turn_of_a_drive_says_which(self, make_agent):
        drive = {"kind": "goal", "objective": "do the thing"}
        ready = TriggerEvent(
            type="drive_ready",
            content="",
            context={
                "drive_id": "goal-xyz",
                "drive_kind": "goal",
                "delivery_reason": "activated",
                "drive": drive,
            },
            stackable=False,
        )
        async with make_agent(["reply one", "reply two"]) as agent:
            typed = await agent.run("hi")
            driven = await agent.run_event(ready)
        assert not [a for a in typed.activities if a.kind == "drive_turn"]
        (marker,) = [a for a in driven.activities if a.kind == "drive_turn"]
        assert driven.status == "ok"
        assert marker.metadata["drive_id"] == "goal-xyz"
        assert marker.metadata["objective"] == "do the thing"
