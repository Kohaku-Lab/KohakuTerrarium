"""End-to-end unit tests for the real :class:`Agent` class.

These tests construct a fully-wired Agent with `ScriptedLLM` injected
via monkeypatched bootstrap. They exercise:

* `core/agent.py` — `Agent.__init__`, `start`, `stop`,
  `_init_compact_manager`, `_init_iteration_budget`, `update_system_prompt`,
  `interrupt`, `session_info`.
* `core/agent/turn/handlers.py` — `_process_event`, `_handle_user_input`,
  `_run_controller_with_dispatch`, `_finalize_processing`,
  branch bookkeeping.
* `core/agent/tools/dispatch.py` — direct + background tool dispatch,
  `_collect_direct_results`, sub-agent handling.

The harness avoids any I/O dependency by overriding `_init_input`
and using a `OutputRecorder` as the default output module.
"""

import asyncio
import json
from contextlib import closing

import pytest

from kohakuterrarium.errors import (
    ConflictError,
    ResponseStreamError,
    UnusableResponseError,
)
from kohakuterrarium.parsing import SubAgentCallEvent
from kohakuterrarium.bootstrap import llm as bootstrap_llm
from kohakuterrarium.core.agent import Agent
from kohakuterrarium.core.config.types import (
    AgentConfig,
    InputConfig,
    OutputConfig,
)
from kohakuterrarium.core.event_inbox import EventEnvelope
from kohakuterrarium.core.events import (
    TriggerEvent,
    create_tool_complete_event,
    create_user_input_event,
)
from kohakuterrarium.core.agent.turn.output_wiring import TurnEnding
from kohakuterrarium.core.output_wiring import OutputWiringEntry
from kohakuterrarium.core.termination import TerminationDecision
from kohakuterrarium.core.turn import TurnCapture
from kohakuterrarium.modules.plugin.base import BasePlugin
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.skills.registry import SCRATCHPAD_ENABLED_KEY, Skill
from kohakuterrarium.testing.llm import ScriptedLLM, ScriptEntry
from kohakuterrarium.testing.output import OutputRecorder
from kohakuterrarium.modules.subagent.config import SubAgentConfig
from kohakuterrarium.modules.subagent.result import SubAgentResult
from tests.helpers.response_stream import InterruptedResponseLLM
from tests.helpers.waiting import DEFAULT_TIMEOUT, wait_until
from kohakuterrarium.modules.tool.base import (
    BaseTool,
    ExecutionMode,
    ToolResult,
)

# ── deterministic tool stubs ─────────────────────────────────────


class _EchoTool(BaseTool):
    def __init__(self):
        super().__init__()
        self.calls: list[dict] = []

    @property
    def tool_name(self):
        return "echo"

    @property
    def description(self):
        return "echo"

    @property
    def execution_mode(self):
        return ExecutionMode.DIRECT

    async def _execute(self, args, **kwargs):
        self.calls.append(dict(args))
        return ToolResult(output=str(args.get("msg", "")))


# ── fixtures ─────────────────────────────────────────────────────


@pytest.fixture
def patched_llm(monkeypatch):
    """Patch the LLM factory so every Agent build gets a fresh ScriptedLLM.

    A factory closure lets each test inject its own script via
    ``patched_llm.set_script([...])`` before constructing the Agent.
    """

    class _Patch:
        def __init__(self):
            self.script: list = ["OK"]

        def set_script(self, script):
            self.script = script

    p = _Patch()

    def _fake_create(config, llm=None):
        return ScriptedLLM(p.script)

    monkeypatch.setattr(bootstrap_llm, "create_llm_provider", _fake_create)
    # Also patch the controller-side import path.
    from kohakuterrarium.bootstrap import agent_init

    monkeypatch.setattr(agent_init, "create_llm_provider", _fake_create)
    return p


@pytest.fixture
def make_agent(patched_llm, tmp_path, monkeypatch):
    """Build a real Agent with a minimal config + stub I/O."""

    def _build(
        *,
        script=None,
        system_prompt="You are a test agent.",
        tools=None,
        ephemeral=False,
        max_iterations=None,
        termination=None,
        max_messages=0,
    ):
        if script is not None:
            patched_llm.set_script(script)
        cfg = AgentConfig(
            name="test_agent",
            llm_profile="openai/gpt-4-test",
            model="gpt-4",
            provider="openai",
            api_key_env="",
            system_prompt=system_prompt,
            include_tools_in_prompt=True,
            include_hints_in_prompt=False,
            tool_format="bracket",
            agent_path=tmp_path,
            input=InputConfig(type="none"),
            output=OutputConfig(type="stdout"),
            tools=tools or [],
            ephemeral=ephemeral,
            max_iterations=max_iterations,
            max_messages=max_messages,
            termination=termination,
        )
        agent = Agent(cfg)
        # Swap the default output to a recorder for assertions.
        recorder = OutputRecorder()
        agent.output_router.default_output = recorder
        agent._recorder = recorder
        return agent

    return _build


async def _start_and_run(agent, event):
    """Start the agent, dispatch one event, wait for processing to drain."""
    await agent.start()
    try:
        await agent._process_event(event)
    finally:
        await agent.stop()


# ── construction + lifecycle ─────────────────────────────────────


class TestLLMInstanceInjection:
    """``llm=`` instance injection (E5) — NO factory monkeypatch.

    The headline contract of the API cleanup: handing the agent a
    provider instance (``ScriptedLLM``) binds it directly, replacing
    the old two-site ``create_llm_provider`` monkeypatch ceremony.
    """

    def _cfg(self, tmp_path):
        return AgentConfig(
            name="inject_agent",
            system_prompt="You are a test agent.",
            include_hints_in_prompt=False,
            agent_path=tmp_path,
            input=InputConfig(type="none"),
            output=OutputConfig(type="stdout"),
        )

    async def test_invalid_llm_type_raises_immediately(self, tmp_path):
        # Instance-injection misuse must NOT silently defer — it is a
        # caller bug, surfaced at construction time.
        with pytest.raises(TypeError, match="llm= accepts"):
            Agent(self._cfg(tmp_path), llm=12345)

    @pytest.mark.real_llm_provider
    async def test_unresolvable_selector_raises_when_strict(self, tmp_path):
        # Strict (default): a bad model selector is a caller bug —
        # raise at construction, never a silent DeferredLLMProvider.
        with pytest.raises(ValueError):
            Agent(self._cfg(tmp_path), llm="ghost/selector")


# ── termination ──────────────────────────────────────────────────


class TestTermination:

    async def test_a_plugin_stops_a_creature_without_limits_of_its_own(
        self, make_agent
    ):
        class _Stopper(BasePlugin):
            name = "stopper"
            said = ""

            def contribute_termination_check(self):
                return lambda ctx: TerminationDecision(
                    ctx.last_output == self.said, "enough"
                )

        agent = make_agent()
        plugin = _Stopper()
        plugin.said = "stop here"
        agent.plugins.register(plugin)
        await agent.start()
        try:
            assert agent._check_termination(["go on"]) is False
            assert agent._check_termination(["stop here"]) is True
            assert agent._termination_checker.reason == "enough"
        finally:
            await agent.stop()


# ── _process_event drops events when stopped ─────────────────────


class TestStoppedAgent:
    async def test_event_on_stopped_strict_agent_raises(self, make_agent):
        # E4: dropping input used to return True (the success value).
        # Strict agents (the programmatic default) now raise.
        from kohakuterrarium.errors import AgentNotRunningError

        agent = make_agent(script=["unused"])
        with pytest.raises(AgentNotRunningError):
            await agent._process_event(create_user_input_event("hi"))
        # No assistant message recorded.
        msgs = agent.controller.conversation.get_messages()
        roles = [m.role for m in msgs]
        # Only system survives.
        assert "assistant" not in roles

    async def test_internal_event_on_stopped_agent_drops_quietly(self, make_agent):
        # Non-user events racing a shutdown stay benign even on strict
        # agents (trigger tasks must not explode during stop()).
        from kohakuterrarium.core.events import TriggerEvent

        agent = make_agent(script=["unused"])
        out = await agent._process_event(TriggerEvent(type="trigger", content="tick"))
        assert out is False


# ── controller_data accessors ────────────────────────────────────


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
    agent.registry.register_tool(tool)
    agent.executor.register_tool(tool)
    return tool


class TestTurnInputIds:

    async def test_mid_turn_fold_appends_fresh_inputs_only(self, make_agent):
        release = asyncio.Event()
        agent = make_agent(script=[_PROBE_CALL, _PROBE_CALL, "done"])
        tool = _with_probe(agent, release)
        await agent.start()
        turn = asyncio.create_task(
            agent.inject_input("first", source="web", pending_id="web-1")
        )
        try:
            await asyncio.wait_for(tool.started.wait(), timeout=5)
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
            release.set()
            assert await asyncio.wait_for(turn, timeout=5) is True
            assert tool.seen == [("web-1",), ("web-1", "web-2")]
            assert agent.turn_input_ids == ()
        finally:
            release.set()
            await agent.stop()
            await asyncio.gather(turn, return_exceptions=True)

    async def test_withdrawn_envelope_is_left_out(self, make_agent):
        release = asyncio.Event()
        agent = make_agent(script=[_PROBE_CALL, "done"])
        tool = _with_probe(agent, release)
        await agent.start()
        event = create_user_input_event("owned", source="web")
        event.context["pending_id"] = "web-1"
        request = asyncio.create_task(agent.run_event(event))
        try:
            await asyncio.wait_for(tool.started.wait(), timeout=5)
            request.cancel()
            await asyncio.gather(request, return_exceptions=True)
            assert tool.seen == [("web-1",), ()]
            assert agent.turn_input_ids == ()
        finally:
            release.set()
            await agent.stop()


# ── queued-message edit / cancel (UXI-08a) ───────────────────────


class TestPendingInputEditCancel:
    async def test_edit_before_claim_wins(self, make_agent):
        from kohakuterrarium.core.event_inbox import EventEnvelope
        from kohakuterrarium.core.pending_input import stamp_pending_id

        agent = make_agent(script=["ack"])
        await agent.start()
        try:
            evt = create_user_input_event("original")
            pid = stamp_pending_id(evt)
            agent._event_inbox.put(EventEnvelope(evt))
            # Edit while still queued → commits onto the queued event.
            assert agent.edit_pending(pid, "corrected") is True
            # Cancel a different id → plain no-op.
            assert agent.cancel_pending("nope") is False
            claimed = agent._event_inbox.drain_all()
            assert len(claimed) == 1
            assert claimed[0].event.content == "corrected"
        finally:
            await agent.stop()

    async def test_edit_after_claim_is_noop(self, make_agent):
        from kohakuterrarium.core.event_inbox import EventEnvelope
        from kohakuterrarium.core.pending_input import stamp_pending_id

        agent = make_agent(script=["ack"])
        await agent.start()
        try:
            evt = create_user_input_event("original")
            pid = stamp_pending_id(evt)
            agent._event_inbox.put(EventEnvelope(evt))
            # The mid-turn re-claim claims the whole foldable prefix.
            drained = await agent._drain_mid_turn_pending_inputs(agent.controller)
            assert drained == 1
            assert agent._event_inbox.empty()
            # Now the message is already sent — edit / cancel are no-ops.
            assert agent.edit_pending(pid, "too late") is False
            assert agent.cancel_pending(pid) is False
            # The corrected text never reached the conversation.
            user_texts = [
                m.get_text_content()
                for m in agent.controller.conversation.get_messages()
                if m.role == "user"
            ]
            assert any("original" in t for t in user_texts)
            assert all("too late" not in t for t in user_texts)
        finally:
            await agent.stop()


# ── channel-backlog drains in one turn (UXI-08b) ─────────────────


class TestChannelBacklogOneTurn:
    async def test_burst_drains_in_single_turn_queue_empty(self, make_agent):
        from kohakuterrarium.core.events import TriggerEvent
        from kohakuterrarium.modules.trigger.base import BaseTrigger

        class _BurstTrigger(BaseTrigger):
            """Fires once with a primary event and reports the rest of its
            ready backlog via drain_ready — the ChannelTrigger contract."""

            def __init__(self, events):
                super().__init__()
                self._events = list(events)
                self._fired = False

            async def wait_for_trigger(self):
                if self._fired:
                    await asyncio.sleep(60)
                    return None
                self._fired = True
                return self._events[0]

            def drain_ready(self):
                return self._events[1:]

        # round1 serves the primary; round2 serves the round after the
        # drain injects the backlog — one TURN, two rounds.
        agent = make_agent(script=["round1", "round2"])
        await agent.start()
        turns: list = []
        orig = agent._process_batch_with_controller

        async def spy(events, controller):
            turns.append(events)
            return await orig(events, controller)

        agent._process_batch_with_controller = spy
        try:
            events = [
                TriggerEvent(
                    type="channel_message", content=f"m{i}", prompt_override=f"m{i}"
                )
                for i in range(3)
            ]
            await agent.add_trigger(_BurstTrigger(events))
            # Wait for the trigger loop to fire + the turn to settle.
            for _ in range(200):
                await asyncio.sleep(0.01)
                if turns and agent._event_inbox.empty():
                    if agent._processing_task is None:
                        break
            # The whole 3-message burst was one turn, not three.
            assert len(turns) == 1
            # Queue empty at turn end.
            assert agent._event_inbox.empty()
            # All three messages reached the conversation.
            user_text = "\n".join(
                m.get_text_content()
                for m in agent.controller.conversation.get_messages()
                if m.role == "user"
            )
            assert "m0" in user_text and "m1" in user_text and "m2" in user_text
        finally:
            await agent.stop()


# ── warm pause / resume (UXI-11) ─────────────────────────────────


class TestPauseResume:
    async def test_pause_blocks_new_turns_and_resume_drains(self, make_agent):
        agent = make_agent(script=["ack"])
        await agent.start()
        try:
            agent.pause()
            assert agent.paused is True
            # A new input while paused queues instead of running.
            ran = await agent._process_event(create_user_input_event("while paused"))
            assert ran is False
            assert len(agent._event_inbox) == 1
            # No turn happened — the runtime stayed warm but admitted nothing.
            assert agent.controller.conversation.get_last_assistant_message() is None
            # Resume re-admits and drains what queued while paused.
            agent.resume()
            assert agent.paused is False
            last = None
            for _ in range(200):
                await asyncio.sleep(0.01)
                last = agent.controller.conversation.get_last_assistant_message()
                if last is not None and agent._processing_task is None:
                    break
            assert last is not None and "ack" in last.get_text_content()
            assert agent._event_inbox.empty()
        finally:
            await agent.stop()

    async def test_run_event_rejected_while_paused_no_turn(self, make_agent):
        # Critic MAJOR: Drive/programmatic ingress (run_event → await_turn,
        # non-stackable) must NOT start a turn while paused. It rejects
        # (status="rejected", which Drive treats as a transient retry) and
        # does NOT buffer (buffering + Drive retry = double delivery).
        from kohakuterrarium.core.events import TriggerEvent

        agent = make_agent(script=["should not run"])
        await agent.start()
        try:
            agent.pause()
            evt = TriggerEvent(
                type="drive_ready",
                content="goal",
                context={"correlation_id": "d1"},
                stackable=False,
            )
            result = await agent.run_event(evt)
            assert result.status == "rejected"
            # No turn ran, and the event was NOT queued.
            assert agent.controller.conversation.get_last_assistant_message() is None
            assert agent._event_inbox.empty()
        finally:
            await agent.stop()


# ── attach_session_store + run resume hooks ─────────────────────


class TestAttachSessionStore:

    async def test_attach_tells_plugins_once_a_loop_runs(self, make_agent, tmp_path):
        class _Attached(BasePlugin):
            name = "attached"
            stores: list = []

            async def on_session_attach(self):
                self.stores.append(self.host.session_store)

        agent = make_agent()
        plugin = _Attached()
        plugin.host = agent
        agent.plugins.register(plugin)
        assert agent._session_attach_notice is None
        with closing(SessionStore(str(tmp_path / "a.kohakutr"))) as store:
            agent.attach_session_store(store)
            await agent._session_attach_notice
            assert plugin.stores == [store]
            # Attaching the same store again, or detaching, announces nothing.
            agent._session_attach_notice = None
            agent.attach_session_store(store)
            agent.attach_session_store(None)
            assert agent._session_attach_notice is None
            # Another store is announced, and so is the first one when it returns.
            with closing(SessionStore(str(tmp_path / "b.kohakutr"))) as other:
                for attached in (other, store):
                    agent.attach_session_store(attached)
                    await agent._session_attach_notice
            assert plugin.stores == [store, other, store]

    async def test_skill_toggle_persists_without_another_turn(
        self, make_agent, tmp_path
    ):
        path = tmp_path / "sess.kohakutr.v2"
        store = SessionStore(str(path))
        store.init_meta(
            session_id="s1",
            config_type="agent",
            config_path="x",
            pwd=str(tmp_path),
            agents=["test_agent"],
        )
        agent = make_agent()
        agent.attach_session_store(store)
        agent.skills.add(Skill("alpha", "", ""))
        assert agent.skills.disable("alpha") is True
        await agent._session_output.drain()
        saved = json.loads(store.load_scratchpad("test_agent")[SCRATCHPAD_ENABLED_KEY])
        assert saved == {"alpha": False}
        store.close()
        reopened = SessionStore(str(path))
        try:
            saved = json.loads(
                reopened.load_scratchpad("test_agent")[SCRATCHPAD_ENABLED_KEY]
            )
            assert saved == {"alpha": False}
        finally:
            reopened.close()


# ── tools as background mode ─────────────────────────────────────


class _HangingBgTool(BaseTool):
    """Background tool that blocks until released — simulates a job
    still running when the agent is stopped."""

    def __init__(self, release: asyncio.Event):
        self._release = release

    @property
    def tool_name(self):
        return "hangbg"

    @property
    def description(self):
        return "hanging bg tool"

    @property
    def execution_mode(self):
        return ExecutionMode.BACKGROUND

    async def _execute(self, args, **kwargs):
        await self._release.wait()
        return ToolResult(output="done")


class _HangingDirectTool(BaseTool):
    """Direct tool that blocks until released (forever by default) —
    simulates an in-flight direct job."""

    def __init__(self, started: asyncio.Event, release: asyncio.Event | None = None):
        self._started = started
        self._release = release

    @property
    def tool_name(self):
        return "hangdirect"

    @property
    def description(self):
        return "hanging direct tool"

    @property
    def execution_mode(self):
        return ExecutionMode.DIRECT

    async def _execute(self, args, **kwargs):
        self._started.set()
        if self._release is not None:
            await self._release.wait()
        else:
            await asyncio.sleep(3600)
        return ToolResult(output="done")


class TestStopFinalizesInflightJobs:
    @pytest.mark.parametrize("action", ["stop", "interrupt"])
    async def test_failed_stream_settlement_wait_is_cancellable(
        self, make_agent, action
    ):
        agent = make_agent()
        agent.outage.own = False
        llm = InterruptedResponseLLM(["[/hangdirect][hangdirect/]partial", "continued"])
        agent.llm = agent.controller.llm = llm
        started = asyncio.Event()
        tool = _HangingDirectTool(started)
        agent.registry.register_tool(tool)
        agent.executor.register_tool(tool)
        capture = TurnCapture()
        agent.output_router.add_secondary(capture)
        await agent.start()
        turn = asyncio.create_task(
            agent.run("incomplete response", raise_on_error=False)
        )
        try:
            await asyncio.wait_for(started.wait(), 5)
            await wait_until(
                lambda: any(a.kind == "processing_error" for a in capture.activities),
                timeout=5,
            )
            (job,) = agent.executor.get_running_jobs()
            assert agent._direct_job_meta[job.job_id]["settlement_owner"] == "finalizer"
            assert not turn.done()
            if action == "stop":
                await asyncio.wait_for(agent.stop(), 10)
            else:
                agent.interrupt()
            await asyncio.wait_for(turn, 5)
            await wait_until(lambda: not agent._interrupt_finalizers, timeout=5)
            assert job.job_id not in agent._active_handles
            assert agent.executor.get_result(job.job_id).cancelled
            assert (
                len(
                    [
                        a
                        for a in capture.activities
                        if a.kind in ("tool_done", "tool_error")
                        and a.metadata.get("job_id") == job.job_id
                    ]
                )
                == 1
            )
            assert llm.call_count == 1
            if action == "interrupt":
                assert (await agent.run("continue", timeout=5)).text == "continued"
        finally:
            await agent.stop()
            await asyncio.gather(turn, return_exceptions=True)

    async def test_stop_unwinds_live_turn_before_returning(self, make_agent):
        # stop() must cancel and await the live controller loop —
        # returning while it unwinds lets it run an LLM round against
        # closed routers/providers after shutdown.
        started = asyncio.Event()
        agent = make_agent(
            script=[
                "[/hangdirect]msg=x[hangdirect/]",
                "must not stream after stop",
            ]
        )
        tool = _HangingDirectTool(started)
        agent.registry.register_tool(tool)
        agent.executor.register_tool(tool)
        await agent.start()
        turn = asyncio.create_task(agent._process_event(create_user_input_event("go")))
        try:
            await asyncio.wait_for(started.wait(), timeout=5)
            await agent.stop()
            await asyncio.wait_for(
                asyncio.gather(turn, return_exceptions=True), timeout=5
            )
            assistants = [
                str(m.content)
                for m in agent.controller.conversation.get_messages()
                if getattr(m, "role", None) == "assistant"
            ]
            assert all("must not stream after stop" not in a for a in assistants)
        finally:
            if not turn.done():
                turn.cancel()
                await asyncio.gather(turn, return_exceptions=True)

    async def test_native_stop_snapshot_survives_real_resume(
        self, make_agent, tmp_path
    ):
        # FULL persisted lifecycle: live native round → stop() →
        # processing-end snapshot lands in a real SessionStore → store
        # closed → a fresh agent resumes via the actual entry point
        # (inject_saved_state) and sees the announcement + interrupted
        # result pair.
        from kohakuterrarium.session.resume.resume import inject_saved_state
        from kohakuterrarium.session.store import SessionStore

        store = SessionStore(str(tmp_path / "native.kohakutr.v2"))
        store.init_meta(
            session_id="n1",
            config_type="agent",
            config_path="x",
            pwd=str(tmp_path),
            agents=["test_agent"],
        )
        started = asyncio.Event()
        agent = make_agent(script=["[/hangdirect]msg=x[hangdirect/]", "x"])
        tool = _HangingDirectTool(started)
        agent.registry.register_tool(tool)
        agent.executor.register_tool(tool)
        agent.attach_session_store(store)
        await agent.start()
        turn = asyncio.create_task(agent._process_event(create_user_input_event("go")))
        try:
            await asyncio.wait_for(started.wait(), timeout=5)
            job_id = agent.executor.get_running_jobs()[0].job_id
            agent.controller.conversation.append(
                "assistant",
                "",
                tool_calls=[
                    {
                        "id": "provider_1",
                        "type": "function",
                        "function": {"name": "hangdirect", "arguments": "{}"},
                    }
                ],
            )
            agent._register_direct_job(
                job_id,
                kind="tool",
                name="hangdirect",
                tool_call_id="provider_1",
            )
            await agent.stop()
            await asyncio.wait_for(
                asyncio.gather(turn, return_exceptions=True), timeout=5
            )

            snap = store.load_conversation("test_agent")
            assert snap, "processing-end snapshot must be persisted"
            assert any(
                m.get("role") == "tool" and m.get("tool_call_id") == "provider_1"
                for m in snap
            ), f"persisted snapshot lost the interrupted pair: {snap}"

            # Close the original handle and REOPEN from the path — the
            # pair must survive a genuine cold restore, not just the
            # still-open store object.
            store_path = str(tmp_path / "native.kohakutr.v2")
            store.close()
            reopened = SessionStore(store_path)
            try:
                fresh = make_agent()
                inject_saved_state(fresh, reopened, "test_agent")
                wire = fresh.controller.conversation.to_messages()
                announced = [
                    tc["id"]
                    for m in wire
                    if m.get("role") == "assistant" and m.get("tool_calls")
                    for tc in m["tool_calls"]
                ]
                assert "provider_1" in announced
                assert any(
                    m.get("role") == "tool" and m.get("tool_call_id") == "provider_1"
                    for m in wire
                )
            finally:
                reopened.close()
        finally:
            if not turn.done():
                turn.cancel()
                await asyncio.gather(turn, return_exceptions=True)
            store.close()

    async def test_stop_does_not_orphan_text_mode_jobs(self, make_agent):
        # Text-mode jobs have no announcement — the sweep must not
        # append an orphan role=tool message for them.
        from kohakuterrarium.core.jobs.job import JobState, JobStatus, JobType

        agent = make_agent()
        await agent.start()
        agent.executor.job_store.register(
            JobStatus(
                job_id="bash_txt",
                job_type=JobType.TOOL,
                type_name="bash",
                state=JobState.RUNNING,
            )
        )
        agent._register_direct_job("bash_txt", kind="tool", name="bash")
        await agent.stop()
        assert all(
            getattr(m, "role", None) != "tool"
            for m in agent.controller.conversation.get_messages()
        )

    async def test_stop_persists_genuine_terminal_for_running_job(
        self, make_agent, tmp_path
    ):
        # A job with no genuine terminal in the store renders as
        # "running" forever after resume (the FE ignores synthetic
        # resume terminals) — stop() must persist a real one.
        from kohakuterrarium.session.store import SessionStore

        path = tmp_path / "sess.kohakutr.v2"
        store = SessionStore(str(path))
        store.init_meta(
            session_id="s1",
            config_type="agent",
            config_path="x",
            pwd=str(tmp_path),
            agents=["test_agent"],
        )
        release = asyncio.Event()
        agent = make_agent(
            script=[
                "[/hangbg]msg=x[hangbg/]",
                "after bg dispatch",
            ]
        )
        tool = _HangingBgTool(release)
        agent.registry.register_tool(tool)
        agent.executor.register_tool(tool)
        agent.attach_session_store(store)
        # NOT _start_and_run — its finally-stop would fire the sweep
        # before the pre-stop assertions run.
        await agent.start()
        try:
            await agent._process_event(create_user_input_event("kick off"))
            running = agent.executor.get_running_jobs()
            assert running, "background job must still be running pre-stop"
            job_id = running[0].job_id

            await agent.stop()

            events = store.get_events("test_agent")
            calls = [e for e in events if e.get("type") == "tool_call"]
            assert calls, f"expected a tool_call event; got: {events}"
            # The terminal must pair with the PERSISTED call's id — a
            # terminal under any other id leaves the call unterminated
            # and the FE renders it running forever.
            call_id = calls[-1].get("call_id")
            terminals = [
                e
                for e in events
                if e.get("type") == "tool_result" and e.get("call_id") == call_id
            ]
            assert terminals, (
                "stop() must persist a genuine terminal tool_result paired "
                f"with tool_call id {call_id!r} (job_id {job_id!r}); got "
                f"events: {events}"
            )
            data = terminals[-1]
            assert data.get("interrupted") is True
            assert data.get("final_state") == "interrupted"
            assert not data.get("_synthetic_resume")
        finally:
            release.set()
            store.close()


# ── _drive_input loop ────────────────────────────────────────────


class TestDriveInput:

    async def test_drive_input_waits_when_generic_input_returns_none(self):
        agent = Agent.__new__(Agent)
        agent.config = AgentConfig(name="polling")
        agent._pending_resume_events = None
        agent._pending_resume_triggers = None
        agent._startup_settled = asyncio.Event()
        agent._running = True
        loop = asyncio.get_running_loop()
        timer_ready = asyncio.Event()
        timers: list[asyncio.TimerHandle] = []
        polls: list[bool] = []

        async def get_input() -> None:
            polls.append(timer_ready.is_set())
            timer_ready.clear()
            timers.append(loop.call_later(0.005, timer_ready.set))
            if len(polls) == 3:
                agent._running = False
            return None

        agent.input = type("GenericInput", (), {"get_input": staticmethod(get_input)})()

        try:
            await agent._drive_input()
        finally:
            agent._running = False
            for timer in timers:
                timer.cancel()

        assert agent._startup_settled.is_set()
        assert polls == [False, True, True]


# ── _restore_triggers from saved state ──────────────────────────


class TestRestoreTriggers:
    async def test_restore_handles_missing_module(self, make_agent):
        agent = make_agent()
        await agent.start()
        try:
            saved = [
                {
                    "trigger_id": "t1",
                    "type": "DoesNotExist",
                    "module": "definitely_no_such_module_xyz",
                    "data": {},
                }
            ]
            # Should not raise; failed restores are warned and skipped.
            await agent._restore_triggers(saved)
        finally:
            await agent.stop()


# ── output_wiring resolver invocation ───────────────────────────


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
        agent = make_agent()
        agent.outage.own = False
        llm = InterruptedResponseLLM(
            [
                ScriptEntry("first output"),
                ScriptEntry("partial", match="incomplete response"),
                ScriptEntry("fresh output", match="recover"),
                ScriptEntry("", match="incomplete response"),
            ]
        )
        llm.error = error
        agent.llm = agent.controller.llm = llm
        content = OutputWiringEntry(to="receiver")
        ping = OutputWiringEntry(to="observer", with_content=False)
        agent.config.output_wiring = [content, ping]
        calls = []

        class _Resolver:
            async def emit(self, **kwargs):
                calls.append(
                    (
                        kwargs["turn_index"],
                        kwargs["content"],
                        kwargs["entries"],
                        bool(kwargs["note"]),
                    )
                )

        agent._wiring_resolver = _Resolver()
        await agent.start()
        try:
            assert (await agent.run("hello")).text == "first output"
            failed = await agent.run("incomplete response", raise_on_error=False)
            assert failed.status == "error" and failed.text == "partial"
            assert (await agent.run("recover")).text == "fresh output"
            agent.config.output_wiring = [content]
            failed = await agent.run("incomplete response", raise_on_error=False)
            assert failed.status == "error" and failed.text == ""
            assert calls == [
                (1, "first output", [content, ping], False),
                (2, "", [content, ping], True),
                (3, "fresh output", [content, ping], False),
                (4, "", [content], True),
            ]
        finally:
            await agent.stop()

    async def test_emit_deferred_while_background_job_runs_then_fires(self, make_agent):
        # UXI-10 busy-guard: a turn that leaves background work running
        # must NOT emit its output wire (the creator would read it as the
        # child having finished / "turned off"); the emit fires only once
        # the last background job is done.
        from kohakuterrarium.core.jobs.job import JobState, JobStatus, JobType
        from kohakuterrarium.core.output_wiring import OutputWiringEntry

        agent = make_agent(script=["text"])
        agent.config.output_wiring = [OutputWiringEntry(to="other")]
        calls: list = []

        class _Resolver:
            async def emit(self, **kwargs):
                calls.append(kwargs)

        agent._wiring_resolver = _Resolver()
        agent._last_turn_text = ["working on it in the background"]
        await agent.start()
        try:
            agent.executor.job_store.register(
                JobStatus(
                    job_id="bash_bg",
                    job_type=JobType.TOOL,
                    type_name="bash",
                    state=JobState.RUNNING,
                )
            )
            # This turn dispatched bash_bg as deliverable background work.
            agent._turn_dispatched_bg = {"bash_bg"}
            # Busy → the wire is deferred, not fired.
            await agent._emit_output_wiring(create_user_input_event("hi"), TurnEnding())
            assert calls == []
            # The background job completes; the follow-up turn (which
            # dispatched nothing new → empty _turn_dispatched_bg) re-emits.
            agent.executor.job_store.update_status("bash_bg", state=JobState.DONE)
            agent._turn_dispatched_bg = set()
            agent._last_turn_text = ["all done, here is the result"]
            from kohakuterrarium.core.events import create_tool_complete_event

            await agent._emit_output_wiring(
                create_tool_complete_event(job_id="bash_bg", content="", exit_code=0),
                TurnEnding(),
            )
            assert len(calls) == 1
            assert calls[0]["content"] == "all done, here is the result"
        finally:
            await agent.stop()

    async def test_emit_not_stranded_by_unrelated_or_persistent_job(self, make_agent):
        # Critic Failure A: a running job that THIS turn did NOT dispatch as
        # deliverable background work (a persistent stateful tool, or work
        # from a prior turn) must NOT strand the wire — otherwise the creator gets NO output at all.
        from kohakuterrarium.core.jobs.job import JobState, JobStatus, JobType
        from kohakuterrarium.core.output_wiring import OutputWiringEntry

        agent = make_agent(script=["text"])
        agent.config.output_wiring = [OutputWiringEntry(to="other")]
        calls: list = []

        class _Resolver:
            async def emit(self, **kwargs):
                calls.append(kwargs)

        agent._wiring_resolver = _Resolver()
        agent._last_turn_text = ["my real output"]
        await agent.start()
        try:
            agent.executor.job_store.register(
                JobStatus(
                    job_id="monitor_persistent",
                    job_type=JobType.TOOL,
                    type_name="monitor",
                    state=JobState.RUNNING,
                )
            )
            # This turn dispatched NOTHING to the background (the running
            # monitor is unrelated / persistent).
            agent._turn_dispatched_bg = set()
            await agent._emit_output_wiring(create_user_input_event("hi"), TurnEnding())
            # Wire fires despite the running job — not stranded.
            assert len(calls) == 1
            assert calls[0]["content"] == "my real output"
        finally:
            await agent.stop()

    async def test_no_double_wire_when_owed_bg_completes_before_finalize(
        self, make_agent
    ):
        # UXI-10 double-emit race: a deliverable bg job THIS turn dispatched
        # completes in the window between the turn's final handle-wait and
        # _finalize_processing. It is no longer "running" when the turn-end
        # emit checks the guard, but its queued completion still drives a
        # follow-up turn that emits the real result. The guard must defer on
        # set MEMBERSHIP (not on "still running"), or the wired target gets
        # TWO creature_output deliveries for one logical result.
        from kohakuterrarium.core.events import create_tool_complete_event
        from kohakuterrarium.core.output_wiring import OutputWiringEntry

        agent = make_agent(script=["text"])
        agent.config.output_wiring = [OutputWiringEntry(to="other")]
        calls: list = []

        class _Resolver:
            async def emit(self, **kwargs):
                calls.append(kwargs)

        agent._wiring_resolver = _Resolver()
        await agent.start()
        try:
            # Turn T owes bash_bg, but it already completed (never registered
            # as a running job) — the race window. The turn-end emit must
            # defer: the queued completion still owns the emit.
            agent._turn_dispatched_bg = {"bash_bg"}
            agent._last_turn_text = ["working on it in the background"]
            await agent._emit_output_wiring(create_user_input_event("hi"), TurnEnding())
            # The queued completion drives a follow-up turn (fresh cycle
            # reset the owed set) that emits the real post-completion result.
            agent._turn_dispatched_bg = set()
            agent._last_turn_text = ["all done, here is the result"]
            await agent._emit_output_wiring(
                create_tool_complete_event(job_id="bash_bg", content="", exit_code=0),
                TurnEnding(),
            )
            # Exactly ONE delivery, carrying the real result — not the
            # mid-flight "working on it" text from the deferred turn.
            assert len(calls) == 1
            assert calls[0]["content"] == "all done, here is the result"
        finally:
            await agent.stop()

    async def test_drained_bg_completion_releases_owed_wire_defer(self, make_agent):
        # Regression guard for membership-based deferral: a deliverable bg
        # job whose completion is DRAINED into the current turn (folded
        # mid-turn) drives NO follow-up turn. The drain must release its
        # owed-emit defer, or the output wire strands forever waiting on a
        # follow-up that never comes.
        from kohakuterrarium.core.event_inbox import EventEnvelope
        from kohakuterrarium.core.events import create_tool_complete_event
        from kohakuterrarium.core.output_wiring import OutputWiringEntry

        agent = make_agent(script=["text"])
        agent.config.output_wiring = [OutputWiringEntry(to="other")]
        calls: list = []

        class _Resolver:
            async def emit(self, **kwargs):
                calls.append(kwargs)

        agent._wiring_resolver = _Resolver()
        await agent.start()
        try:
            agent._turn_dispatched_bg = {"bash_bg"}
            agent._event_inbox.put(
                EventEnvelope(
                    create_tool_complete_event(
                        job_id="bash_bg", content="raw result", exit_code=0
                    )
                )
            )
            drained = await agent._drain_mid_turn_pending_inputs(agent.controller)
            assert drained == 1
            # Folded into this turn → the owed job is released.
            assert "bash_bg" not in agent._turn_dispatched_bg
            # So the turn-end emit fires (not stranded on a phantom follow-up).
            agent._last_turn_text = ["all done, here is the result"]
            await agent._emit_output_wiring(create_user_input_event("hi"), TurnEnding())
            assert len(calls) == 1
            assert calls[0]["content"] == "all done, here is the result"
        finally:
            await agent.stop()


# ── pending resume events processed ──────────────────────────────


class TestPendingResume:
    async def test_drive_input_emits_resume_batch(self, make_agent):
        agent = make_agent(script=["ack"])
        agent._pending_resume_events = [{"type": "user_input", "content": "old"}]
        emitted = []

        class _Router:
            async def start(self):
                pass

            async def stop(self):
                pass

            async def flush(self):
                pass

            async def on_processing_start(self):
                pass

            async def on_processing_end(self):
                pass

            async def emit(self, event):
                emitted.append(event)

            def notify_activity(self, *a, **kw):
                pass

            default_output = None

            def reset(self):
                pass

        agent.output_router = _Router()

        class _ExitInput:
            async def start(self):
                pass

            async def stop(self):
                pass

            @property
            def exit_requested(self):
                return True

            async def get_input(self):
                return None

        agent.input = _ExitInput()
        agent._running = True
        try:
            await agent._drive_input()
            # resume_batch event emitted.
            assert any(e.type == "resume_batch" for e in emitted)
        finally:
            agent._running = False


# ── turn_token_usage emission ────────────────────────────────────


class TestTurnTokenUsageEmission:

    async def test_reasoning_tokens_sum_per_turn_and_reset(self, make_agent):
        agent = make_agent(
            script=[
                ScriptEntry(
                    "[/echo]\n@@msg=hi\n[echo/]",
                    usage={
                        "prompt_tokens": 100,
                        "completion_tokens": 40,
                        "total_tokens": 140,
                        "reasoning_tokens": 30,
                    },
                ),
                ScriptEntry(
                    "Done!",
                    usage={
                        "prompt_tokens": 150,
                        "completion_tokens": 20,
                        "total_tokens": 170,
                        "reasoning_tokens": 12,
                    },
                ),
                ScriptEntry(
                    "Plain.",
                    usage={
                        "prompt_tokens": 200,
                        "completion_tokens": 5,
                        "total_tokens": 205,
                    },
                ),
            ]
        )
        tool = _EchoTool()
        agent.registry.register_tool(tool)
        agent.executor.register_tool(tool)
        await agent.start()
        try:
            reasoned = await agent.run("run echo")
            plain = await agent.run("again")
        finally:
            await agent.stop()
        assert tool.calls == [{"msg": "hi"}]
        assert reasoned.usage["completion_tokens"] == 60
        assert reasoned.usage["reasoning_tokens"] == 42
        assert plain.usage["completion_tokens"] == 5
        assert "reasoning_tokens" not in plain.usage


# ── attach_session_store native/plugin option apply branches ────


class TestAttachSessionStoreOptionsApply:
    @pytest.mark.parametrize(
        "options", ["native_tool_options", "plugin_options", "tool_options"]
    )
    async def test_saved_options_that_cannot_be_applied_do_not_stop_the_attach(
        self, make_agent, tmp_path, options
    ):
        store = SessionStore(str(tmp_path / "s.kohakutr.v2"))
        store.init_meta(
            session_id="x",
            config_type="agent",
            config_path="x",
            pwd=str(tmp_path),
            agents=["test_agent"],
        )
        agent = make_agent()

        def boom():
            raise RuntimeError("apply failed")

        getattr(agent, options).apply = boom
        agent.attach_session_store(store)
        assert agent.session_store is store


# ── _wire_trigger_notifications fires on trigger ────────────────


class TestWireTriggerNotifications:
    async def test_a_firing_shows_once_where_a_turn_takes_it(self, make_agent):
        from kohakuterrarium.core.events import TriggerEvent

        agent = make_agent()
        await agent.start()
        try:
            evt = TriggerEvent(
                type="timer",
                content="x",
                context={"channel": "c1", "sender": "s1", "raw_content": "raw"},
            )
            shown = agent._recorder.activities_of_type
            async with agent._processing_lock:
                agent.trigger_manager.on_trigger_fired("trigger_xyz", evt)
                assert agent.post_event(evt) is None
                assert shown("trigger_fired") == []
                assert await agent._drain_mid_turn_pending_inputs(agent.controller)
                assert [a.detail for a in shown("trigger_fired")] == [
                    "[trigger_xyz] channel=c1 sender=s1"
                ]
                assert not await agent._drain_mid_turn_pending_inputs(agent.controller)
            assert len(shown("trigger_fired")) == 1
        finally:
            await agent.stop()

    async def test_the_notice_of_a_message_in_parts_carries_its_text(self, make_agent):
        from kohakuterrarium.core.events import TriggerEvent

        agent = make_agent()
        await agent.start()
        try:
            parts = [
                {"type": "text", "text": "look at this"},
                {"type": "image_url", "image_url": {"url": "data:image/png;base64,AA"}},
            ]
            context = {"channel": "team", "sender": "human", "raw_content": parts}
            evt = TriggerEvent(type="channel_message", content=parts, context=context)
            agent.trigger_manager.on_trigger_fired("trigger_xyz", evt)
            shown = evt.notice.metadata["content"]
            assert isinstance(shown, str)
            assert shown.startswith("look at this\n[")
            assert "base64" not in shown
        finally:
            await agent.stop()


# ── _process_event dropped when not running (covers 248-249) ───


# ── _interrupt during controller loop (covers 296-301, 316-322) ──


# ── _dispatch_subagent_event direct (lines 486-536) ─────────────


class TestDispatchSubAgentEventDirect:
    @pytest.mark.parametrize("notify", [True, False])
    async def test_full_dispatch_with_handle(self, make_agent, notify):
        agent = make_agent()
        release, admitted = asyncio.Event(), asyncio.Event()
        jid = "agent_x_42"

        async def work():
            await release.wait()
            return SubAgentResult(output="scouted")

        async def spawn(event):
            agent.subagent_manager._tasks[jid] = asyncio.create_task(work())
            return jid, True

        complete = agent._on_backgroundify_complete

        async def on_complete(job_id, result):
            await complete(job_id, result)
            admitted.set()

        agent._on_backgroundify_complete = on_complete
        agent.subagent_manager.spawn_from_event = spawn
        agent.subagent_manager._configs["explore"] = SubAgentConfig(
            name="explore", notify_controller_on_background_complete=notify
        )
        evt = SubAgentCallEvent(
            name="explore",
            args={"task": "scout area", "_tool_call_id": "call_99"},
            raw="",
        )
        await agent.start()
        try:
            await agent._dispatch_subagent_event(
                evt, agent.controller, {}, [], {}, True
            )
            handle = agent._active_handles[jid]
            assert handle.promoted
            placeholder = agent.controller.conversation.get_messages()[-1]
            assert (placeholder.role, placeholder.tool_call_id, placeholder.name) == (
                "tool",
                "call_99",
                "explore",
            )
            assert placeholder.metadata == {
                "job_id": jid,
                "tool_result_phase": "pending",
            }
            with pytest.raises(ConflictError):
                agent._ensure_rerun_available()
            release.set()
            await handle.task
            assert handle.done
            assert agent._active_handles[jid] is handle
            with pytest.raises(ConflictError):
                agent._ensure_rerun_available()
            await asyncio.wait_for(admitted.wait(), DEFAULT_TIMEOUT)
            assert agent._active_handles == {}
            assert jid not in agent._bg_controller_notify
            await agent.inject_input("after settlement")
            user_text = "\n\n".join(
                m.content
                for m in agent.controller.conversation.get_messages()
                if m.role == "user"
            )
            assert user_text == (
                f"[Tool {jid} completed]\nscouted\n\nafter settlement"
                if notify
                else "after settlement"
            )
            agent._ensure_history_mutation_idle()
            agent._ensure_rerun_available()
        finally:
            release.set()
            await agent.stop()

    async def test_real_dispatch_start_metadata_uses_resolved_child_provider(
        self, make_agent, monkeypatch
    ):
        from kohakuterrarium.parsing import SubAgentCallEvent
        from kohakuterrarium.modules.subagent.config import SubAgentConfig

        agent = make_agent()
        agent.llm.model = "gpt-child-actual"
        agent.llm._llm_identifier = "openai/child-profile@reasoning=high"
        agent.subagent_manager.llm = agent.llm
        agent.subagent_manager._configs["explore"] = SubAgentConfig(
            name="explore", model="parent"
        )
        calls = []
        original = agent.output_router.notify_activity

        def capture(activity_type, detail, metadata=None):
            calls.append((activity_type, detail, metadata or {}))
            return original(activity_type, detail, metadata)

        monkeypatch.setattr(agent.output_router, "notify_activity", capture)
        await agent.start()
        try:
            await agent._dispatch_subagent_event(
                SubAgentCallEvent(name="explore", args={"task": "inspect"}, raw=""),
                agent.controller,
                {},
                [],
                {},
                False,
            )
            start = next(call for call in calls if call[0] == "subagent_start")
            assert start[2]["model"] == "gpt-child-actual"
            assert start[2]["llm_name"] == "openai/child-profile@reasoning=high"
        finally:
            await agent.stop()

    async def test_dispatch_vetoed_by_plugin(self, make_agent):
        from kohakuterrarium.modules.plugin.base import (
            BasePlugin,
            PluginBlockError,
        )
        from kohakuterrarium.modules.plugin.manager.manager import PluginManager
        from kohakuterrarium.parsing import SubAgentCallEvent

        class _VetoSA(BasePlugin):
            name = "veto-sa"

            async def pre_subagent_run(self, value, **kwargs):
                raise PluginBlockError("blocked")

        agent = make_agent()
        mgr = PluginManager()
        mgr.register(_VetoSA())
        agent.plugins = mgr
        evt = SubAgentCallEvent(name="explore", args={"task": "x"}, raw="")
        handles = {}
        await agent.start()
        try:
            await agent._dispatch_subagent_event(
                evt, agent.controller, handles, [], {}, False
            )
            (handle,) = handles.values()
            assert (await handle.wait()).error == "blocked"
        finally:
            await agent.stop()


# ── _run_single_turn dispatches CommandResultEvent + TextEvent ──


# ── _run_controller_loop top-of-loop interrupt (lines 296-301) ──


# ── _process_event_with_controller exception path (lines 248-249) ──


# ── _dispatch_tool_event promoted path tool_call_id appended (442) ──


# ── _collect_and_push_feedback native-mode result added (620-623) ──


# ── Feat 3: opportunistic input injection ────────────────────────


class TestMidTurnDrainDuringDirectWait:
    """The round boundary must not be starved by a long direct job.

    The only mid-turn drain site runs AFTER ``_wait_handles``, so a
    direct tool / foreground sub-agent that runs for a long time used to
    park the turn before the drain — every queued user message and
    background completion waited for a manual interrupt. Queued USER
    input now promotes the outstanding direct handles to background so
    the boundary (and its drain) runs immediately; the promoted job's
    real result still arrives through the background-completion fold.
    Background completions alone keep the natural boundary.
    """

    def _gated_tool(self, started: asyncio.Event, gate: asyncio.Event):
        class _GatedTool(BaseTool):
            @property
            def tool_name(self):
                return "slowgate"

            @property
            def description(self):
                return "slowgate"

            @property
            def execution_mode(self):
                return ExecutionMode.DIRECT

            async def _execute(self, args, **kwargs):
                started.set()
                await gate.wait()
                return ToolResult(output="gate-done")

        return _GatedTool()

    async def test_user_input_mid_wait_folds_before_tool_completes(self, make_agent):
        gate = asyncio.Event()
        started = asyncio.Event()
        agent = make_agent(
            script=["r1\n[/slowgate]\n[slowgate/]", "ack", "done"],
        )
        agent.add_tool(self._gated_tool(started, gate))
        await agent.start()
        try:
            primary = asyncio.create_task(agent.inject_input("kick"))
            await asyncio.wait_for(started.wait(), 5)
            await agent.inject_input("urgent mid-wait message", source="web")

            def _message_folded() -> bool:
                return any(
                    m.role == "user" and "urgent mid-wait message" in str(m.content)
                    for m in agent.controller.conversation.get_messages()
                )

            folded_while_held = False
            for _ in range(100):
                if _message_folded():
                    folded_while_held = not gate.is_set()
                    break
                await asyncio.sleep(0.05)
            assert folded_while_held, (
                "queued user input must fold at a forced round boundary "
                "while the direct tool is still running — not after it"
            )
            gate.set()
            await asyncio.wait_for(primary, 10)

            # The promoted tool's REAL result is not lost — it folds back
            # in through the background-completion path.
            for _ in range(100):
                if any(
                    "gate-done" in str(m.content)
                    for m in agent.controller.conversation.get_messages()
                ):
                    break
                await asyncio.sleep(0.05)
            else:
                raise AssertionError("promoted tool result never delivered")
        finally:
            gate.set()
            await agent.stop()

    async def test_bg_completion_alone_keeps_the_direct_wait(self, make_agent):
        gate = asyncio.Event()
        started = asyncio.Event()
        bg_started = asyncio.Event()
        bg_gate = asyncio.Event()

        class _BgTool(BaseTool):
            @property
            def tool_name(self):
                return "bgjob"

            @property
            def description(self):
                return "bgjob"

            @property
            def execution_mode(self):
                return ExecutionMode.BACKGROUND

            async def _execute(self, args, **kwargs):
                bg_started.set()
                await bg_gate.wait()
                return ToolResult(output="bg-payload")

        agent = make_agent(
            script=[
                "r1\n[/bgjob]\n[bgjob/]\n[/slowgate]\n[slowgate/]",
                "r2",
                "done",
            ],
        )
        agent.add_tool(self._gated_tool(started, gate))
        agent.add_tool(_BgTool())
        await agent.start()
        try:
            primary = asyncio.create_task(agent.inject_input("kick"))
            await asyncio.wait_for(started.wait(), 5)
            await asyncio.wait_for(bg_started.wait(), 5)
            bg_gate.set()
            # The completion reaches the inbox while slowgate is held.
            for _ in range(60):
                if len(agent._event_inbox) >= 1:
                    break
                await asyncio.sleep(0.05)
            await asyncio.sleep(0.2)
            # A background completion must NOT cut the direct wait short.
            direct_handles = [h for h in agent._active_handles.values() if not h.done]
            assert direct_handles, "slowgate handle should still be waiting"
            assert not any(h.promoted for h in direct_handles)
            gate.set()
            await asyncio.wait_for(primary, 10)
            assert any(
                "bg-payload" in str(m.content)
                for m in agent.controller.conversation.get_messages()
            )
        finally:
            gate.set()
            bg_gate.set()
            await agent.stop()


class TestOpportunisticInputInjection:
    """Mid-turn ``user_input`` / ``trigger`` events that arrive while
    the agent's ``_processing_lock`` is held by another turn must be
    buffered on ``Agent._pending_mid_turn_inputs`` and drained from
    inside the current turn's ``_collect_and_push_feedback`` AFTER
    the tool results land. The drain appends a coalesced ``role=user``
    message to the conversation (so the LLM sees them on the next
    round of the SAME turn), emits one ``user_input_injected``
    activity per event (so the FE clears each queued banner), and
    records canonical ``user_input`` session events under the
    current ``(turn_index, branch_id)``.
    """

    async def test_replay_of_recorded_events_keeps_the_drained_message(
        self, make_agent, tmp_path
    ):
        from kohakuterrarium.core.events import TriggerEvent
        from kohakuterrarium.session.history.replay import replay_conversation
        from kohakuterrarium.session.store import SessionStore

        agent = make_agent()
        store = SessionStore(str(tmp_path / "injected.kohakutr"))
        agent.attach_session_store(store)
        await agent.start()
        try:
            agent._event_inbox.put(
                EventEnvelope(TriggerEvent(type="user_input", content="line one"))
            )
            agent._event_inbox.put(
                EventEnvelope(TriggerEvent(type="user_input", content="line two"))
            )
            await agent._drain_mid_turn_pending_inputs(agent.controller)
            live = [
                m.content
                for m in agent.controller.conversation.get_messages()
                if getattr(m, "role", None) == "user"
            ]
            replayed = [
                m["content"]
                for m in replay_conversation(store.get_events(agent.config.name))
                if m["role"] == "user"
            ]
            assert live[-1] == "line one\n\nline two"
            assert replayed[-1] == live[-1]
        finally:
            await agent.stop()
            store.close()

    async def test_drain_leaves_an_awaited_run_and_what_its_sender_sent_after_it(
        self, make_agent
    ):
        agent = make_agent()
        await agent.start()
        try:
            first = EventEnvelope(create_user_input_event("first"))
            capture = TurnCapture()
            awaited = EventEnvelope(
                create_user_input_event("queued user"),
                future=asyncio.get_running_loop().create_future(),
                capture=capture,
            )
            awaited.event.context["await_turn"] = True
            background = EventEnvelope(
                create_tool_complete_event("bg-1", "background done")
            )
            tail = EventEnvelope(create_user_input_event("tail user"))
            agent._active_event_run = [first]
            agent._active_event_captures = []
            agent._event_inbox.put(awaited)
            agent._event_inbox.put(background)
            agent._event_inbox.put(tail)

            drained = await agent._drain_mid_turn_pending_inputs(agent.controller)

            assert drained == 1
            assert agent._active_event_run == [first, background]
            assert agent._active_event_captures == []
            assert agent._event_inbox.drain_all() == [awaited, tail]
            assert not awaited.future.done()
        finally:
            await agent.stop()


# ── attach_session_store secondary already exists (lines 811) ───


# ── attach_session_store with compact_count saved (lines 826-832) ──


# ── _init_compact_manager with no profile_max_context (line 380) ──


# ── _init_compact_manager profile_max_context branch (line 380) ──


# ── _init_plugins early-return with all branches (lines 406-419) ──


# ── _publish_session_info prompt_cache_key path (lines 508-509) ──


# ── _drive_input idle log path + log content (lines 691-692, 715) ──


# ── attach_session_store compact_count restore failure (831-832) ──


# ── mid-turn batch drain: all event types, one turn per flush ────


class TestMidTurnBatchDrain:

    async def test_nothing_joins_the_startup_turn(self, make_agent):
        agent = make_agent()
        await agent.start()
        try:
            async with agent._processing_lock:
                agent._active_turn_open = False
                assert agent.post_event(create_user_input_event("queued")) is not None
                assert not await agent._drain_mid_turn_pending_inputs(agent.controller)
                assert len(agent._event_inbox) == 1
                agent._active_turn_open = True
                assert await agent._drain_mid_turn_pending_inputs(agent.controller)
        finally:
            agent._active_turn_open = True
            await agent.stop()

    async def test_drain_preserves_multimodal_completion_parts(self, make_agent):
        # A multimodal background result drained mid-turn must keep its
        # image parts — get_text_content() flattening dropped them.
        from kohakuterrarium.core.events import TriggerEvent
        from kohakuterrarium.llm.message import ImagePart, TextPart

        agent = make_agent()
        await agent.start()
        try:
            agent._event_inbox.put(
                EventEnvelope(
                    TriggerEvent(
                        type="tool_complete",
                        content=[
                            TextPart(text="rendered chart"),
                            ImagePart(url="data:image/png;base64,xyz"),
                        ],
                        job_id="plot_1",
                    )
                )
            )
            await agent._drain_mid_turn_pending_inputs(agent.controller)
            last_user = [
                m
                for m in agent.controller.conversation.get_messages()
                if getattr(m, "role", None) == "user"
            ][-1]
            content = last_user.content
            assert isinstance(content, list)
            assert [part.url for part in last_user.get_images()] == [
                "data:image/png;base64,xyz"
            ]
            texts = last_user.get_text_content()
            assert "[Tool plot_1 completed]" in texts
            assert "rendered chart" in texts
        finally:
            await agent.stop()

    async def test_text_mode_bg_dispatch_ack_rides_existing_feedback_round(
        self, make_agent
    ):
        # Text mode has no role=tool slot — when a feedback round
        # happens anyway (a direct tool also ran), the ack rides along
        # so the model learns the dispatch succeeded.
        release = asyncio.Event()
        agent = make_agent(
            script=[
                "[/hangbg]msg=x[hangbg/][/echo]msg=y[echo/]",
                "ok, waiting for background",
            ]
        )
        tool = _HangingBgTool(release)
        agent.registry.register_tool(tool)
        agent.executor.register_tool(tool)
        echo = _EchoTool()
        agent.registry.register_tool(echo)
        agent.executor.register_tool(echo)
        await agent.start()
        try:
            await agent._process_event(create_user_input_event("kick off bg"))
            all_user = "\n".join(
                str(m.content)
                for m in agent.controller.conversation.get_messages()
                if getattr(m, "role", None) == "user"
            )
            assert "Running in background" in all_user
            assert "No final result is available yet" in all_user
            assert "another turn to act" not in all_user
            assert "controller" not in all_user
            assert "hangbg" in all_user
        finally:
            release.set()
            await agent.stop()

    async def test_text_mode_bg_only_dispatch_never_forces_extra_round(
        self, make_agent
    ):
        # A bg-only dispatch must NOT create a feedback round for the
        # ack: the turn ending IS the "stop outputting" the ack asks
        # for. Forcing a round both wastes an LLM call and lets the
        # model reply before the real result arrives.
        release = asyncio.Event()
        agent = make_agent(
            script=[
                "[/hangbg]msg=x[hangbg/]",
                "this round must never run",
            ]
        )
        tool = _HangingBgTool(release)
        agent.registry.register_tool(tool)
        agent.executor.register_tool(tool)
        await agent.start()
        try:
            await agent._process_event(create_user_input_event("kick off bg"))
            assistants = [
                str(m.content)
                for m in agent.controller.conversation.get_messages()
                if getattr(m, "role", None) == "assistant"
            ]
            assert all("this round must never run" not in a for a in assistants)
        finally:
            release.set()
            await agent.stop()

    async def test_leftover_buffer_flushes_after_turn_ends(self, make_agent):
        # An event that folds AFTER the turn's last mid-turn re-claim must
        # not sit in the inbox until the next unrelated turn — the consumer
        # loops back and claims it as the next turn.
        started = asyncio.Event()
        release = asyncio.Event()
        agent = make_agent(
            script=[
                "[/hangdirect]msg=x[hangdirect/]",
                "after tool",
                "leftover turn",
            ]
        )
        tool = _HangingDirectTool(started, release)
        agent.registry.register_tool(tool)
        agent.executor.register_tool(tool)
        await agent.start()

        async def no_drain(controller):
            return 0

        real_drain = agent._drain_mid_turn_pending_inputs
        agent._drain_mid_turn_pending_inputs = no_drain  # type: ignore[assignment]
        turn = asyncio.create_task(
            agent._process_event(create_user_input_event("kick off"))
        )
        try:
            await asyncio.wait_for(started.wait(), timeout=5)
            accepted = await agent.inject_input("late msg", source="web")
            assert accepted is False
            release.set()
            await asyncio.wait_for(
                asyncio.gather(turn, return_exceptions=True), timeout=5
            )
            agent._drain_mid_turn_pending_inputs = real_drain  # type: ignore[assignment]
            for _ in range(200):
                if agent._event_inbox.empty() and not agent._processing_lock.locked():
                    break
                await asyncio.sleep(0.02)
            assert agent._event_inbox.empty(), (
                "leftover folded event must run when the turn that outran " "it ends"
            )
            user_texts = [
                str(m.content)
                for m in agent.controller.conversation.get_messages()
                if getattr(m, "role", None) == "user"
            ]
            assert any("late msg" in t for t in user_texts)
        finally:
            release.set()
            if not turn.done():
                turn.cancel()
                await asyncio.gather(turn, return_exceptions=True)
            await agent.stop()


# ── Drive turns: interrupt-drop settlement + transcript marker ────


class TestDriveTurnIntegration:
    async def test_interrupt_drops_queued_drive_events_as_user_interrupted(
        self, make_agent
    ):
        # A queued delivery the user interrupted must settle as a user
        # interrupt so the dispatcher pauses the drive instead of retrying.
        from kohakuterrarium.core.event_inbox import EventEnvelope
        from kohakuterrarium.core.events import TriggerEvent

        agent = make_agent()
        await agent.start()
        try:
            loop = asyncio.get_running_loop()
            env = EventEnvelope(
                event=TriggerEvent(
                    type="drive_ready",
                    content="",
                    context={"drive_id": "goal-1"},
                    stackable=False,
                ),
                future=loop.create_future(),
            )
            agent._event_inbox.put(env)
            agent.interrupt()
            outcome = env.future.result()
            assert outcome.status == "interrupted"
            assert outcome.interrupted_by_user is True
            assert agent._event_inbox.empty()
        finally:
            agent._interrupt_requested = False
            await agent.stop()

    async def test_marker_emitted_only_for_drive_started_turns(self, make_agent):
        from kohakuterrarium.core.events import TriggerEvent

        agent = make_agent(script=["reply one", "reply two"])
        seen = []
        orig = agent.output_router.notify_activity

        def spy(kind, detail="", metadata=None, **kw):
            seen.append((kind, metadata or {}))
            return orig(kind, detail, metadata=metadata, **kw)

        agent.output_router.notify_activity = spy
        await agent.start()
        try:
            await agent.run("hi")
            assert not [k for k, _ in seen if k == "drive_turn"]
            result = await agent.run_event(
                TriggerEvent(
                    type="drive_ready",
                    content="",
                    context={
                        "drive_id": "goal-xyz",
                        "drive_kind": "goal",
                        "delivery_reason": "activated",
                        "drive": {"kind": "goal", "objective": "do the thing"},
                    },
                    stackable=False,
                )
            )
            assert result.status == "ok"
            markers = [m for k, m in seen if k == "drive_turn"]
            assert len(markers) == 1
            assert markers[0]["drive_id"] == "goal-xyz"
            assert markers[0]["objective"] == "do the thing"
        finally:
            await agent.stop()
