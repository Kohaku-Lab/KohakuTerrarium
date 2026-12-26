"""The end of an agent, how it is held, and what an emergency drop leaves."""

import asyncio
import contextlib
import types
from contextlib import asynccontextmanager
from unittest.mock import AsyncMock

import pytest

from kohakuterrarium.core.recovery.budget import (
    sync_emergency_drop_conversation,
)
from kohakuterrarium.errors import (
    ConflictError,
    ConversationSealedError,
    InvalidRequestError,
    ShutdownIncompleteError,
)
from kohakuterrarium.core.agent import Agent
from kohakuterrarium.core.config.types import AgentConfig, InputConfig
from kohakuterrarium.core.jobs.ending import goes_on
from kohakuterrarium.core.jobs.job import AGENT_STOPPED
from kohakuterrarium.core.conversation.conversation import (
    Conversation,
    ConversationConfig,
)
from kohakuterrarium.session.resume.resume import inject_saved_state
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.testing.llm import ScriptedLLM, ScriptEntry
from kohakuterrarium.testing.output import OutputRecorder
from tests.helpers.creatures.queued_turns import CALL_GATE, queued_turns
from tests.helpers.waiting import wait_until

# ── a stop and the calls it finds ────────────────────────────────


@pytest.mark.parametrize("moved_on", [False, True])
async def test_a_stop_answers_only_the_call_that_has_no_answer(tmp_path, moved_on):
    call = ScriptEntry(match="go", calls=[("gate", {})])
    async with queued_turns(
        tmp_path, ScriptedLLM([call, ScriptEntry("Later.")]), tool_format="native"
    ) as turns:
        agent = turns.agent
        await turns.start("go")
        [job] = agent.model_calls
        if moved_on:
            assert agent._promote_handle(job)
            await turns.settle()
        await agent.stop()
        answers = [
            one.content
            for one in agent.controller.conversation.get_messages()
            if one.role == "tool"
        ]
    told = goes_on("gate", job) if moved_on else f"Interrupted: {AGENT_STOPPED}"
    assert answers == [told]


# ── held and paused ──────────────────────────────────────────────


async def test_a_held_agent_opens_no_turn_until_it_is_let_go(tmp_path):
    async with queued_turns(tmp_path, ["fine"]) as turns:
        agent = turns.agent
        store = types.SimpleNamespace(state={"saved": 1})
        agent.hold_turns(store)
        turns.send("hello")
        agent.pause()
        agent.resume()
        await asyncio.sleep(0.05)
        assert agent.llm.call_count == 0 and agent.has_pending_mid_turn_inputs
        # What is written meanwhile reaches the session once it is let go.
        agent._restore_hold["new"] = 2
        assert (agent._restore_hold.get("saved"), store.state) == (1, {"saved": 1})
        agent.release_turns()
        assert store.state == {"saved": 1, "new": 2}
        await turns.settle()
        assert agent.llm.call_count == 1


async def test_a_paused_agent_that_is_let_go_stays_paused(tmp_path):
    async with queued_turns(tmp_path, ["fine"]) as turns:
        agent = turns.agent
        agent.hold_turns(types.SimpleNamespace(state={}))
        agent.pause()
        agent.release_turns()
        turns.send("hello")
        await asyncio.sleep(0.05)
        assert agent.llm.call_count == 0
        agent.resume()
        await turns.settle()
        assert agent.llm.call_count == 1


# ── agent_budget_recovery ────────────────────────────────────────


class TestSyncEmergencyDropConversation:

    def test_replaces_messages_in_place_and_keeps_the_agents_settings(self):
        original = Conversation(ConversationConfig(max_messages=7, keep_system=False))
        original.append("user", "first")
        agent = types.SimpleNamespace(
            controller=types.SimpleNamespace(conversation=original)
        )
        new_messages = [
            {"role": "user", "content": "fresh"},
            {"role": "assistant", "content": "ok"},
        ]
        sync_emergency_drop_conversation(agent, new_messages)
        # Anything holding the conversation keeps seeing the live one.
        assert agent.controller.conversation is original
        msgs = original.get_messages()
        assert [m.role for m in msgs] == ["user", "assistant"]
        assert msgs[0].content == "fresh"
        assert original.config == ConversationConfig(max_messages=7, keep_system=False)


# ── bounded shutdown (issue #587) ────────────────────────────────


class _Stubborn(ScriptedLLM):
    """A model whose answer is awaited until its release, whoever cancels it.

    With ``yield_after`` it ends at that many cancels. ``asked`` is set by the first.
    """

    def __init__(self, *, yield_after: int | None = None) -> None:
        super().__init__(["released"])
        self.begun, self.release, self.asked = (asyncio.Event() for _ in range(3))
        self.cancels = self.closed = 0
        self._yield_after = yield_after

    async def chat(self, messages, **kwargs):
        self.begun.set()
        while not self.release.is_set():
            try:
                await self.release.wait()
            except asyncio.CancelledError:
                self.cancels += 1
                self.asked.set()
                if self.cancels == self._yield_after:
                    raise
        async for piece in super().chat(messages, **kwargs):
            yield piece

    async def close(self) -> None:
        self.closed += 1


async def _out_of_time(agent, reached: asyncio.Event, **request):
    """Stop ``agent`` with a deadline that passes once ``reached`` is set; its error."""
    stopping = asyncio.create_task(agent.stop(grace=3600, **request))
    async with asyncio.timeout(30):
        await reached.wait()
        with pytest.raises(ShutdownIncompleteError):
            await agent.stop(grace=0)
        with pytest.raises(ShutdownIncompleteError) as info:
            await stopping
    return info.value


@asynccontextmanager
async def _agent(tmp_path, llm=None, *, asks: bool = True):
    """A started agent, which waits for the answer of ``llm`` when it ``asks``."""
    llm = llm or ScriptedLLM(["fine"])
    config = AgentConfig(name="alice", input=InputConfig(type="none"))
    agent = await Agent.build(
        config, llm=llm, pwd=tmp_path, io="headless", output_module=OutputRecorder()
    )
    await agent.start()
    turn = None
    if asks:
        turn = asyncio.create_task(agent.run("go", raise_on_error=False))
        await asyncio.wait_for(llm.begun.wait(), 10)
    try:
        yield agent
    finally:
        if asks:
            llm.release.set()
            await asyncio.wait_for(asyncio.gather(turn, return_exceptions=True), 10)
        with contextlib.suppress(ShutdownIncompleteError):
            await agent.stop()


class TestBoundedShutdown:

    async def test_a_stop_leaves_the_answer_no_moment_to_go_on(self, tmp_path):
        llm = _Stubborn(yield_after=1)
        async with _agent(tmp_path, llm) as agent:
            llm.release.set()
            report = await agent.stop()
            assert report.settled
            assert llm.cancels == 1 and llm.call_count == 0

    async def test_invalid_requests_are_rejected(self, tmp_path):
        async with _agent(tmp_path, asks=False) as agent:
            with pytest.raises(InvalidRequestError):
                await agent.stop(grace=-1)
            with pytest.raises(InvalidRequestError):
                await agent.stop(force=True)
            assert agent.is_running is True

    @pytest.mark.parametrize("grace", [None, 3600])
    async def test_a_stop_behind_interrupts_waits_for_the_clearing_up(
        self, tmp_path, grace
    ):
        llm = _Stubborn()
        async with _agent(tmp_path, llm) as agent:
            agent.interrupt()
            await llm.asked.wait()
            agent.interrupt()
            stop = asyncio.create_task(agent.stop(grace=grace))
            await wait_until(lambda: not agent.is_running)
            assert not stop.done()
            llm.release.set()
            report = await asyncio.wait_for(stop, 30)
            assert report.settled and not report.timed_out
            assert llm.cancels == 1
            assert not agent.output_router.revoked

    async def test_never_ending_cleanup_returns_bounded_and_honest(self, tmp_path):
        llm = _Stubborn()
        async with _agent(tmp_path, llm) as agent:
            error = await _out_of_time(agent, llm.asked)
            report = error.report
            assert isinstance(error, TimeoutError)
            assert not report.settled and not report.terminated
            assert report.timed_out and not report.forced
            assert report.expired_stage == "processing"
            # What was given up is named once.
            assert report.abandoned.count("processing") == 1
            assert "turn_finalization" not in report.abandoned
            assert llm.cancels == 1
            assert agent.output_router.revoked
            assert agent.controller.conversation.sealed
            shown = list(agent.output_router.default_output.activities)
            agent.output_router.notify_activity("tool_done", "late")
            assert agent.output_router.default_output.activities == shown
            with pytest.raises(ConversationSealedError):
                agent.controller.conversation.append("tool", "late", tool_call_id="c")
            await wait_until(lambda: llm.closed == 1)
            with pytest.raises(ShutdownIncompleteError):
                await agent.stop()
            with pytest.raises(ShutdownIncompleteError):
                await agent.stop(grace=0)
            assert llm.cancels == 1
            with pytest.raises(ConflictError):
                await agent.start()
            llm.release.set()
            await wait_until(lambda: llm.call_count == 1)
            await asyncio.sleep(0.05)
            await agent.start()
            assert not agent.output_router.revoked
            assert not agent.controller.conversation.sealed
            assert (await agent.run("again", timeout=10)).text == "released"

    async def test_force_escalates_once_and_reports_incomplete_settlement(
        self, tmp_path
    ):
        llm = _Stubborn(yield_after=2)
        async with _agent(tmp_path, llm) as agent:
            report = (await _out_of_time(agent, llm.asked, force=True)).report
            assert report.forced and report.terminated and not report.settled
            assert llm.cancels == 2

    async def test_force_after_incomplete_stop_escalates_abandoned_work(self, tmp_path):
        llm = _Stubborn(yield_after=2)
        async with _agent(tmp_path, llm) as agent:
            await _out_of_time(agent, llm.asked)
            assert llm.cancels == 1
            with pytest.raises(ShutdownIncompleteError) as info:
                await agent.stop(force=True)
            assert info.value.report.forced
            assert info.value.report.terminated
            assert llm.cancels == 2

    async def test_second_caller_tightens_an_unbounded_stop(self, tmp_path):
        llm = _Stubborn()
        async with _agent(tmp_path, llm) as agent:
            first = asyncio.create_task(agent.stop())
            await llm.asked.wait()
            assert not first.done()
            with pytest.raises(ShutdownIncompleteError):
                await asyncio.wait_for(agent.stop(grace=0), 30)
            with pytest.raises(ShutdownIncompleteError):
                await asyncio.wait_for(first, 30)
            assert llm.cancels == 1

    async def test_hanging_cleanup_stage_is_abandoned_uncancelled(self, tmp_path):
        async with _agent(tmp_path, asks=False) as agent:
            release, reached = asyncio.Event(), asyncio.Event()
            cancelled = []

            async def slow_stop_all():
                reached.set()
                try:
                    await release.wait()
                except asyncio.CancelledError:
                    cancelled.append(True)
                    raise

            agent.trigger_manager.stop_all = slow_stop_all
            try:
                report = (await _out_of_time(agent, reached)).report
                assert "stage:triggers" in report.abandoned
                assert report.expired_stage == "triggers"
                assert not cancelled
                assert agent.output_router.revoked
                assert agent.controller.conversation.sealed
            finally:
                release.set()
                await asyncio.sleep(0.01)

    async def test_failed_provider_close_allows_retry(self, tmp_path):
        async with _agent(tmp_path, asks=False) as agent:
            closes = agent.llm.close = AsyncMock(side_effect=[OSError("close"), None])
            with pytest.raises(OSError):
                await agent.stop()
            report = await agent.stop()
            assert report.settled and closes.await_count == 2


@pytest.mark.parametrize("native", [True, False])
async def test_a_call_that_ends_with_its_creature_does_not_name_the_user(
    tmp_path, native
):
    """After a restart the model would read that the user had stopped its work.

    A call that stands in the text is told in the log, and gets no answer of a tool.
    """
    call = ScriptEntry(calls=[("gate", {})]) if native else CALL_GATE
    llm = ScriptedLLM([call, "asked after the stop"])
    config = {"tool_format": "native" if native else "bracket"}
    with contextlib.closing(SessionStore(tmp_path / "s.kohakutr")) as store:
        async with queued_turns(tmp_path, llm, store=store, **config) as turns:
            await turns.start("go")
            await turns.agent.stop()
            assert llm.call_count == 1
            said = turns.agent.controller.conversation.get_messages()
            assert ("tool" in [one.role for one in said]) is native
    with contextlib.closing(SessionStore(tmp_path / "s.kohakutr")) as store:
        ends = [e for e in store.get_events("queued") if e["type"] == "tool_result"]
        assert [end["error"] for end in ends] == [AGENT_STOPPED]
        resumed = await Agent.build(
            AgentConfig(name="queued", **config),
            llm=ScriptedLLM([]),
            pwd=tmp_path,
            io="headless",
        )
        inject_saved_state(resumed, store, "queued")
    messages = resumed.controller.conversation.to_messages()
    calls = [one["id"] for m in messages for one in m.get("tool_calls") or ()]
    answers = [
        (m["tool_call_id"], m["content"]) for m in messages if m["role"] == "tool"
    ]
    answered = [("call-1-0", f"Interrupted: {AGENT_STOPPED}")] if native else []
    assert (calls, answers) == ([one for one, _ in answered], answered)
