"""Request ownership regressions for the awaited Agent turn driver."""

import asyncio
import gc
import warnings

import pytest

from kohakuterrarium.core.agent import Agent
from kohakuterrarium.core.config.types import AgentConfig, InputConfig, OutputConfig
from kohakuterrarium.core.events import TriggerEvent, create_user_input_event
from kohakuterrarium.core.jobs.label import make_job_label
from kohakuterrarium.core.turn import (
    Activity,
    AgentEventStream,
    ReplyCapture,
    TurnCapture,
)
from kohakuterrarium.core.agent.turn import run as agent_turn
from kohakuterrarium.errors import TurnError
from kohakuterrarium.modules.tool.base import BaseTool, ExecutionMode, ToolResult
from kohakuterrarium.modules.output.base import BaseOutputModule
from kohakuterrarium.modules.plugin.base import BasePlugin
from kohakuterrarium.modules.output.event import OutputEvent, UIReply
from kohakuterrarium.studio.node.attach.event_stream import StreamOutput
from kohakuterrarium.modules.subagent.config import SubAgentConfig
from kohakuterrarium.testing.llm import ScriptedLLM, ScriptEntry

from tests.helpers.waiting import wait_until


class _GatedLLM(ScriptedLLM):
    def __init__(self, gate_request=1, script=("reply",)):
        super().__init__(list(script))
        self.gate_request = gate_request
        self.entered = asyncio.Event()
        self.release = asyncio.Event()
        self.cancelled = asyncio.Event()
        self.cleanup = asyncio.Event()
        self.cleanup.set()
        self.requests = []

    async def chat(self, messages, **kwargs):
        self.requests.append(self._normalize_messages(messages))
        if len(self.requests) == self.gate_request:
            self.entered.set()
            try:
                await self.release.wait()
            except asyncio.CancelledError:
                self.cancelled.set()
                await self.cleanup.wait()
                raise
        async for chunk in super().chat(messages, **kwargs):
            yield chunk


async def _build(tmp_path, llm, **config):
    cfg = AgentConfig(
        name="owned_turns",
        agent_path=tmp_path,
        system_prompt="Test request ownership.",
        include_hints_in_prompt=False,
        tool_format="bracket",
        input=InputConfig(type="none"),
        output=OutputConfig(type="none"),
        **config,
    )
    agent = await Agent.build(cfg, llm=llm, pwd=tmp_path, io="headless")
    await agent.start()
    return agent


async def test_concurrent_runs_have_distinct_answers(tmp_path):
    llm = ScriptedLLM(["one answer", "two answer"])
    agent = await _build(tmp_path, llm)
    try:
        one, two = await asyncio.gather(agent.run("ONE"), agent.run("TWO"))
        assert (one.text, two.text) == ("one answer", "two answer")
        assert llm.call_count == 2
    finally:
        await agent.stop()


async def test_slash_commands_run_only_when_asked_for(tmp_path):
    llm = ScriptedLLM(["literal", "after"])
    agent = await _build(tmp_path, llm)
    try:
        assert (await agent.run("/clear")).text == "literal"
        assert agent.conversation_history[-1]["content"] == "literal"

        cleared = await agent.run("/clear", commands=True)
        assert (cleared.status, cleared.text) == ("ok", "")
        assert [m["role"] for m in agent.conversation_history] == ["system"]
        assert llm.call_count == 1

        failed = await agent.run(
            "/model no-such-model", commands=True, raise_on_error=False
        )
        assert failed.status == "error"
        assert "no-such-model" in failed.error
        with pytest.raises(TurnError, match="no-such-model"):
            await agent.run("/model no-such-model", commands=True)

        # Text that names no command is a message.
        assert (await agent.run("/usr/bin", commands=True)).text == "after"
        assert llm.last_user_message == "/usr/bin"
    finally:
        await agent.stop()


@pytest.mark.parametrize("withdraw", ["timeout", "cancel"])
@pytest.mark.parametrize("claimed", [False, True])
async def test_queued_withdrawal_does_not_interrupt_another_turn(
    tmp_path, withdraw, claimed
):
    llm = _GatedLLM()
    agent = await _build(tmp_path, llm)
    tasks = []
    try:
        if claimed:
            agent.loop.hold("test")
        first = asyncio.create_task(agent.run("FIRST", raise_on_error=False))
        tasks.append(first)
        if not claimed:
            await asyncio.wait_for(llm.entered.wait(), 10)
        second = asyncio.create_task(
            agent.run(
                "SECOND",
                timeout=0.05 if withdraw == "timeout" else None,
                raise_on_error=False,
            )
        )
        tasks.append(second)
        await asyncio.sleep(0)
        if claimed:
            agent.loop.let_go("test")
            await asyncio.wait_for(llm.entered.wait(), 10)
            assert len(agent._event_inbox) == 1
        if withdraw == "cancel":
            second.cancel()
            with pytest.raises(asyncio.CancelledError):
                await second
        else:
            assert (await second).status == "timeout"
        assert not first.done()
        assert not llm.cancelled.is_set()
        llm.release.set()
        assert (await first).status == "ok"
        assert (await agent.run("NEXT")).text == "reply"
        assert len(llm.requests) == 2
        assert not any(
            m.get("role") == "user" and "SECOND" in str(m.get("content"))
            for call in llm.requests
            for m in call
        )
    finally:
        llm.release.set()
        llm.cleanup.set()
        for task in tasks:
            if not task.done():
                task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        await agent.stop()


@pytest.mark.parametrize("timeout", [None, 60])
async def test_caller_cancel_stops_its_active_turn(tmp_path, timeout):
    llm = _GatedLLM()
    agent = await _build(tmp_path, llm)
    task = asyncio.create_task(agent.run("CANCEL", timeout=timeout))
    try:
        await asyncio.wait_for(llm.entered.wait(), 10)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert llm.cancelled.is_set()
        assert not agent.is_processing
        assert (await agent.run("NEXT")).text == "reply"
    finally:
        llm.release.set()
        llm.cleanup.set()
        if not task.done():
            task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        await agent.stop()


async def test_handoff_keeps_awaited_requests_and_fifo(tmp_path):
    llm = _GatedLLM()
    agent = await _build(tmp_path, llm)
    tasks = []
    try:
        first = asyncio.create_task(agent.run("FIRST", raise_on_error=False))
        tasks.append(first)
        await asyncio.wait_for(llm.entered.wait(), 10)
        for text in ("SECOND", "THIRD"):
            tasks.append(asyncio.create_task(agent.run(text)))
        await asyncio.sleep(0)
        agent.interrupt()
        results = await asyncio.gather(*tasks)
        assert results[0].status == "interrupted"
        assert [r.text for r in results[1:]] == ["reply", "reply"]
        assert len(llm.requests) == 3
        inputs = [
            next(m["content"] for m in reversed(call) if m["role"] == "user")
            for call in llm.requests
        ]
        assert "SECOND" in str(inputs[1]) and "THIRD" not in str(inputs[1])
        assert "THIRD" in str(inputs[2])
    finally:
        llm.release.set()
        for task in tasks:
            if not task.done():
                task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        await agent.stop()


async def test_ordinary_events_still_coalesce(tmp_path):
    llm = ScriptedLLM(["combined"])
    agent = await _build(tmp_path, llm)
    try:
        await asyncio.gather(
            agent._process_event(create_user_input_event("ONE")),
            agent._process_event(create_user_input_event("TWO")),
        )
        assert llm.call_count == 1
        assert "ONE" in llm.last_user_message and "TWO" in llm.last_user_message
    finally:
        await agent.stop()


async def test_awaited_request_is_not_folded_into_active_turn(tmp_path):
    llm = _GatedLLM()
    agent = await _build(tmp_path, llm)
    first = asyncio.create_task(agent.run("FIRST"))
    second = None
    try:
        await asyncio.wait_for(llm.entered.wait(), 10)
        second = asyncio.create_task(agent.run("SECOND"))
        await asyncio.sleep(0)
        llm.release.set()
        one, two = await asyncio.gather(first, second)
        assert (one.text, two.text) == ("reply", "reply")
        assert len(llm.requests) == 2
    finally:
        llm.release.set()
        await asyncio.gather(*[t for t in (first, second) if t], return_exceptions=True)
        await agent.stop()


class _BlockingTool(BaseTool):
    tool_name = "owned_block"
    description = "Wait until released."
    execution_mode = ExecutionMode.DIRECT

    def __init__(self):
        super().__init__()
        self.entered = asyncio.Event()
        self.release = asyncio.Event()
        self.cancelled = asyncio.Event()

    def get_parameters_schema(self):
        return {"type": "object", "properties": {}}

    async def _execute(self, args, context=None):
        self.entered.set()
        try:
            await self.release.wait()
        except asyncio.CancelledError:
            self.cancelled.set()
            raise
        return ToolResult(output="released")


async def test_a_message_that_joined_a_timed_out_request_is_answered(tmp_path):
    llm = _GatedLLM(gate_request=2, script=["[/owned_block][owned_block/]", "to both"])
    agent = await _build(tmp_path, llm)
    tool = _BlockingTool()
    agent.add_tool(tool)
    reply = ReplyCapture()
    try:
        slow = asyncio.create_task(
            agent.run("THE REPORT", timeout=1.0, raise_on_error=False)
        )
        await asyncio.wait_for(tool.entered.wait(), 10)
        agent.post_event(create_user_input_event("WHAT TIME IS IT"), capture=reply)
        tool.release.set()
        # Both are in the request that never comes back.
        await asyncio.wait_for(llm.entered.wait(), 10)
        assert "WHAT TIME IS IT" in str(llm.requests[-1])
        assert (await asyncio.wait_for(slow, 10)).status == "timeout"
        await asyncio.wait_for(agent.wait_until_settled(), 10)
        assert len(llm.requests) == 3
        last = llm.requests[-1][-1]["content"]
        assert "THE REPORT" in last and "WHAT TIME IS IT" in last
        assert reply.closed
        said = []
        while (chunk := reply.chunks.get_nowait()) is not None:
            said.append(chunk)
        assert "to both" in "".join(said)
    finally:
        tool.release.set()
        llm.release.set()
        await agent.stop()


async def test_a_timeout_leaves_a_turn_that_is_somebody_elses(tmp_path):
    llm = _GatedLLM(gate_request=2, script=[BACKGROUND_CALL, "half past two"])
    agent = await _build(tmp_path, llm)
    tool = _BlockingTool()
    agent.add_tool(tool)
    try:
        settled = asyncio.create_task(
            agent.run_until_settled("GO", timeout=1.0, raise_on_error=False)
        )
        await asyncio.wait_for(tool.entered.wait(), 10)
        await wait_until(lambda: agent.is_processing is False, timeout=10)
        other = asyncio.create_task(agent.inject_input("WHAT TIME IS IT"))
        await asyncio.wait_for(llm.entered.wait(), 10)
        assert (await asyncio.wait_for(settled, 20)).status == "timeout"
        assert not llm.cancelled.is_set()
        llm.release.set()
        assert await asyncio.wait_for(other, 10)
        assert agent.conversation_history[-1]["content"] == "half past two"
    finally:
        tool.release.set()
        llm.release.set()
        await agent.stop()


async def test_queued_request_does_not_promote_active_direct_tool(tmp_path):
    llm = ScriptedLLM(["[/owned_block][owned_block/]", "finished", "next"])
    agent = await _build(tmp_path, llm)
    tool = _BlockingTool()
    agent.add_tool(tool)
    first = asyncio.create_task(agent.run("FIRST", raise_on_error=False))
    try:
        await asyncio.wait_for(tool.entered.wait(), 10)
        second = await agent.run("SECOND", timeout=0.05, raise_on_error=False)
        assert second.status == "timeout"
        assert not first.done()
        assert agent.model_calls
        first.cancel()
        with pytest.raises(asyncio.CancelledError):
            await first
        await asyncio.wait_for(tool.cancelled.wait(), 10)
        assert not agent.is_processing
        assert (await agent.run("NEXT")).status == "ok"
    finally:
        tool.release.set()
        if not first.done():
            first.cancel()
        await asyncio.gather(first, return_exceptions=True)
        await agent.stop()


async def test_repeated_cancellation_joins_active_cleanup(tmp_path):
    llm = _GatedLLM()
    llm.cleanup.clear()
    agent = await _build(tmp_path, llm)
    first = asyncio.create_task(agent.run("FIRST"))
    try:
        await asyncio.wait_for(llm.entered.wait(), 10)
        first.cancel()
        await asyncio.wait_for(llm.cancelled.wait(), 10)
        first.cancel()
        await asyncio.sleep(0)
        assert not first.done()
        llm.cleanup.set()
        with pytest.raises(asyncio.CancelledError):
            await first
        assert not agent.is_processing
        assert (await agent.run("NEXT")).text == "reply"
    finally:
        llm.release.set()
        llm.cleanup.set()
        await asyncio.gather(first, return_exceptions=True)
        await agent.stop()


async def test_a_creature_that_ends_was_not_stopped_by_the_user(tmp_path):
    """Fault: a goal was paused as by the user when KT itself ended its creature."""
    llm = _GatedLLM()
    agent = await _build(tmp_path, llm)
    wake = TriggerEvent(
        type="drive_ready",
        content="DRIVE",
        context={"delivery_id": "delivery"},
        stackable=False,
    )
    turn = asyncio.create_task(agent.run_event(wake))
    try:
        await asyncio.wait_for(llm.entered.wait(), 10)
        await agent.stop()
        result = await asyncio.wait_for(turn, 10)
        assert result.status == "interrupted"
        assert not result.interrupted_by_user
    finally:
        llm.release.set()
        await asyncio.gather(turn, return_exceptions=True)


@pytest.mark.parametrize("withdraw", ["timeout", "cancel"])
async def test_request_withdrawal_does_not_drop_queued_drive(tmp_path, withdraw):
    llm = _GatedLLM()
    agent = await _build(tmp_path, llm)
    first = asyncio.create_task(
        agent.run(
            "FIRST",
            timeout=1 if withdraw == "timeout" else None,
            raise_on_error=False,
        )
    )
    drive_event = TriggerEvent(
        type="drive_ready",
        content="DRIVE",
        context={"delivery_id": "delivery"},
        stackable=False,
    )
    drive = None
    try:
        await asyncio.wait_for(llm.entered.wait(), 10)
        drive = asyncio.create_task(agent.run_event(drive_event))
        await asyncio.sleep(0)
        if withdraw == "cancel":
            first.cancel()
            with pytest.raises(asyncio.CancelledError):
                await first
        else:
            result = await first
            assert result.status == "timeout"
            assert not result.interrupted_by_user
        result = await asyncio.wait_for(drive, 10)
        assert result.status == "ok" and result.text == "reply"
        assert result.correlation_id == "delivery"
        assert not result.interrupted_by_user
    finally:
        llm.release.set()
        await asyncio.gather(*[t for t in (first, drive) if t], return_exceptions=True)
        await agent.stop()


class _AskTool(BaseTool):
    tool_name = "ask"
    description = "ask a person"
    execution_mode = ExecutionMode.DIRECT
    needs_context = True

    async def _execute(self, args, *, context=None):
        event = OutputEvent(type="confirm", interactive=True, id="q")
        reply = await context.agent.output_router.emit_and_wait(event)
        return ToolResult(output=reply.action_id)


@pytest.mark.parametrize("attended", [True, False])
async def test_timeout_leaves_out_a_question_somebody_can_answer(tmp_path, attended):
    llm = ScriptedLLM(["[/ask][ask/]", "asked", "queued one"])
    agent = await _build(tmp_path, llm)
    agent.executor.register_tool(_AskTool())
    agent.registry.register_tool(_AskTool())
    router = agent.output_router
    if attended:
        router.add_secondary(StreamOutput("web", asyncio.Queue()))
    try:
        first = asyncio.create_task(agent.run("A", timeout=1, raise_on_error=False))
        for _ in range(1000):
            if router._pending_replies:
                break
            await asyncio.sleep(0.01)
        behind = asyncio.create_task(agent.run("B", timeout=1, raise_on_error=False))
        await asyncio.sleep(1.5)
        assert first.done() is not attended
        router.submit_reply(UIReply(event_id="q", action_id="ok"))
        result = await asyncio.wait_for(first, 15)
        queued = await asyncio.wait_for(behind, 15)
        if attended:
            assert (result.status, result.text) == ("ok", "asked")
            assert (queued.status, queued.text) == ("ok", "queued one")
        else:
            assert result.status == "timeout"
        assert not agent._turn_waits.paused
    finally:
        await agent.stop()


async def test_stop_settles_the_request_behind_the_running_one(tmp_path):
    llm = _GatedLLM()
    agent = await _build(tmp_path, llm)
    agent.loop.hold("test")
    tasks = [
        asyncio.create_task(agent.run(text, raise_on_error=False))
        for text in ("FIRST", "SECOND")
    ]
    try:
        await asyncio.sleep(0)
        agent.loop.let_go("test")
        await asyncio.wait_for(llm.entered.wait(), 10)
        assert len(agent._event_inbox) == 1
        await agent.stop()
        results = await asyncio.wait_for(asyncio.gather(*tasks), 10)
        assert [one.status for one in results] == ["interrupted", "rejected"]
        assert len(llm.requests) == 1
    finally:
        llm.release.set()
        for task in tasks:
            if not task.done():
                task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        await agent.stop()


async def test_a_creature_that_stops_while_a_turn_opens_asks_no_model(tmp_path):
    llm = ScriptedLLM(["too late"])
    agent = await _build(tmp_path, llm)
    opening, release = asyncio.Event(), asyncio.Event()

    class Slow(BasePlugin):
        name = "slow"

        async def on_event(self, event=None, **kwargs):
            opening.set()
            await release.wait()

    agent.plugins.register(Slow())
    turn = asyncio.create_task(agent.run("ONE", raise_on_error=False))
    await asyncio.wait_for(opening.wait(), 10)
    stop = asyncio.create_task(agent.stop())
    await wait_until(lambda: not agent.is_running, timeout=10)
    release.set()
    await asyncio.wait_for(stop, 20)
    result = await asyncio.wait_for(turn, 10)
    assert (result.status, llm.call_count) == ("interrupted", 0)


def test_a_stop_in_the_moment_a_message_comes_leaves_nothing_half_begun(tmp_path):
    async def stopped_after(moments):
        agent = await _build(tmp_path, ScriptedLLM(["too late"]))
        message = agent.inject_event(create_user_input_event("hello"))
        coming = asyncio.create_task(message)
        for _ in range(moments):
            await asyncio.sleep(0)
        await agent.stop()
        await asyncio.wait({coming}, timeout=10)
        coming.cancelled() or coming.exception()

    with warnings.catch_warnings(record=True) as told:
        warnings.simplefilter("always")
        for moments in range(5):
            asyncio.run(stopped_after(moments))
        gc.collect()
    assert not [str(one.message) for one in told if "awaited" in str(one.message)]


async def test_a_request_that_something_else_ends_leaves_no_turn_behind(tmp_path):
    llm = _GatedLLM(script=["one", "two"])
    agent = await _build(tmp_path, llm)
    try:
        runs = [
            asyncio.create_task(agent.run(text, raise_on_error=False))
            for text in ("ONE", "TWO")
        ]
        await llm.entered.wait()
        agent.loop.work.cancel()
        llm.release.set()
        results = await asyncio.wait_for(asyncio.gather(*runs), 10)
        assert [one.status for one in results] == ["interrupted", "ok"]
    finally:
        await agent.stop()


class _GatedOutput(BaseOutputModule):
    def __init__(self, phase):
        super().__init__()
        self.phase = phase
        self.entered = asyncio.Event()
        self.release = asyncio.Event()

    async def write(self, content):
        pass

    async def on_processing_start(self):
        if self.phase == "start":
            self.entered.set()
            await self.release.wait()

    async def on_processing_end(self):
        if self.phase == "end":
            self.entered.set()
            await self.release.wait()


@pytest.mark.parametrize("phase", ["start", "end"])
async def test_cancel_during_preparation_or_finalization(tmp_path, phase):
    llm = ScriptedLLM(["answer"])
    agent = await _build(tmp_path, llm)
    output = _GatedOutput(phase)
    agent.output_router.add_secondary(output)
    task = asyncio.create_task(agent.run("FIRST"))
    try:
        await asyncio.wait_for(output.entered.wait(), 10)
        task.cancel()
        await asyncio.sleep(0)
        assert not task.done()
        output.release.set()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert llm.call_count == (0 if phase == "start" else 1)
        assert not agent.is_processing
        assert (await agent.run("NEXT")).text == "answer"
    finally:
        output.release.set()
        await asyncio.gather(task, return_exceptions=True)
        await agent.stop()


@pytest.mark.parametrize("close", ["aclose", "cancel_next"])
async def test_stream_close_joins_driver_and_queue_getter(tmp_path, close):
    llm = _GatedLLM()
    agent = await _build(tmp_path, llm)
    before = asyncio.all_tasks()
    stream = agent.run_stream("STREAM")
    try:
        event = await anext(stream)
        assert isinstance(event, Activity) and event.kind == "processing_start"
        await asyncio.wait_for(llm.entered.wait(), 10)
        if close == "aclose":
            await stream.aclose()
        else:
            reader = asyncio.create_task(anext(stream))
            await asyncio.sleep(0)
            reader.cancel()
            with pytest.raises(asyncio.CancelledError):
                await reader
        assert llm.cancelled.is_set()
        assert not agent.is_processing
        assert not (asyncio.all_tasks() - before)
        assert (await agent.run("NEXT")).text == "reply"
    finally:
        llm.release.set()
        await stream.aclose()
        await agent.stop()


async def test_detaching_observer_does_not_cancel_turn(tmp_path):
    llm = _GatedLLM()
    agent = await _build(tmp_path, llm)
    task = asyncio.create_task(agent.run("FIRST"))
    try:
        async with AgentEventStream(agent) as stream:
            await asyncio.wait_for(llm.entered.wait(), 10)
            assert isinstance(await anext(stream), Activity)
        assert not task.done() and not llm.cancelled.is_set()
        llm.release.set()
        assert (await task).text == "reply"
    finally:
        llm.release.set()
        await asyncio.gather(task, return_exceptions=True)
        await agent.stop()


async def test_cleanup_deadline_does_not_pretend_turn_is_idle(tmp_path, monkeypatch):
    monkeypatch.setattr(agent_turn, "_INTERRUPT_GRACE_S", 0.02)
    llm = _GatedLLM()
    llm.cleanup.clear()
    agent = await _build(tmp_path, llm)
    first = asyncio.create_task(agent.run("FIRST", timeout=1, raise_on_error=False))
    second = None
    try:
        await asyncio.wait_for(llm.cancelled.wait(), 10)
        result = await asyncio.wait_for(first, 10)
        assert result.status == "timeout"
        assert agent.is_processing
        second = asyncio.create_task(agent.run("SECOND"))
        await asyncio.sleep(0)
        assert not second.done() and len(llm.requests) == 1
        llm.cleanup.set()
        assert (await second).text == "reply"
        assert not agent.is_processing
    finally:
        llm.cleanup.set()
        await asyncio.gather(*[t for t in (first, second) if t], return_exceptions=True)
        await agent.stop()


async def test_human_interrupt_during_timeout_cleanup_is_preserved(tmp_path):
    llm = _GatedLLM()
    llm.cleanup.clear()
    agent = await _build(tmp_path, llm)
    event = TriggerEvent(type="drive_ready", content="FIRST", stackable=False)
    task = asyncio.create_task(agent.run_event(event, timeout=1))
    try:
        await asyncio.wait_for(llm.cancelled.wait(), 10)
        agent.interrupt()
        llm.cleanup.set()
        result = await task
        assert result.status == "timeout"
        assert result.interrupted_by_user
    finally:
        llm.cleanup.set()
        await asyncio.gather(task, return_exceptions=True)
        await agent.stop()


async def test_interrupt_keeps_the_waiting_request_before_new_arrival(tmp_path):
    llm = _GatedLLM()
    agent = await _build(tmp_path, llm)
    agent.loop.hold("test")
    tasks = [
        asyncio.create_task(agent.run(text, raise_on_error=False))
        for text in ("FIRST", "SECOND")
    ]
    try:
        await asyncio.sleep(0)
        agent.loop.let_go("test")
        await asyncio.wait_for(llm.entered.wait(), 10)
        assert len(agent._event_inbox) == 1
        tasks.append(asyncio.create_task(agent.run("THIRD")))
        await asyncio.sleep(0)
        agent.interrupt()
        results = await asyncio.gather(*tasks)
        assert [r.status for r in results] == ["interrupted", "ok", "ok"]
        inputs = [
            next(m["content"] for m in reversed(call) if m["role"] == "user")
            for call in llm.requests
        ]
        assert inputs == ["FIRST", "SECOND", "THIRD"]
    finally:
        llm.release.set()
        await asyncio.gather(*tasks, return_exceptions=True)
        await agent.stop()


async def test_completed_request_cannot_interrupt_next_owner(tmp_path):
    llm = _GatedLLM(gate_request=2)
    agent = await _build(tmp_path, llm)
    next_task = None
    try:
        event = create_user_input_event("DONE")
        event.context["await_turn"] = True
        env = agent._enqueue_awaiting(event, TurnCapture())
        assert (await env.future).status == "ok"
        next_task = asyncio.create_task(agent.run("NEXT"))
        await asyncio.wait_for(llm.entered.wait(), 10)
        await agent._withdraw_awaiting(env)
        assert not env.withdrawn
        assert not llm.cancelled.is_set() and not next_task.done()
        llm.release.set()
        assert (await next_task).text == "reply"
    finally:
        llm.release.set()
        if next_task:
            await asyncio.gather(next_task, return_exceptions=True)
        await agent.stop()


@pytest.mark.parametrize("action", ["resume", "stop"])
async def test_queued_request_waits_for_resume_and_settles_on_stop(tmp_path, action):
    llm = _GatedLLM()
    agent = await _build(tmp_path, llm)
    agent.loop.hold("test")
    tasks = [
        asyncio.create_task(agent.run(text, raise_on_error=False))
        for text in ("FIRST", "SECOND")
    ]
    try:
        await asyncio.sleep(0)
        agent.loop.let_go("test")
        await asyncio.wait_for(llm.entered.wait(), 10)
        assert len(agent._event_inbox) == 1
        agent.pause()
        llm.release.set()
        assert (await tasks[0]).status == "ok"
        # Let ready callbacks settle without using a wall-clock speed assertion.
        for _ in range(6):
            await asyncio.sleep(0)
        assert not tasks[1].done() and len(llm.requests) == 1
        if action == "resume":
            agent.resume()
            assert (await tasks[1]).text == "reply"
        else:
            await agent.stop()
            assert (
                await asyncio.wait_for(asyncio.shield(tasks[1]), 10)
            ).status == "rejected"
    finally:
        agent.resume()
        llm.release.set()
        for task in tasks:
            if not task.done():
                task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        await agent.stop()


def _background_tool(name):
    tool = _BlockingTool()
    tool.tool_name = name
    return tool


async def _first_turn_over(agent, llm, calls):
    async def reached():
        while llm.call_count < calls or agent.is_processing:
            await asyncio.sleep(0)

    await asyncio.wait_for(reached(), 10)


BACKGROUND_CALL = (
    "Started it.\n[/owned_block]\n@@run_in_background=true\n[owned_block/]"
)


async def test_run_until_settled_returns_the_reply_to_the_background_result(tmp_path):
    llm = ScriptedLLM([BACKGROUND_CALL, "it said released", "unused"])
    agent = await _build(tmp_path, llm)
    tool = _BlockingTool()
    agent.add_tool(tool)
    settled = asyncio.create_task(agent.run_until_settled("GO"))
    try:
        await asyncio.wait_for(tool.entered.wait(), 10)
        await _first_turn_over(agent, llm, 1)
        assert not settled.done()
        assert len(agent.awaited_background) == 1
        tool.release.set()
        result = await asyncio.wait_for(settled, 10)
        assert (result.status, result.text) == ("ok", "it said released")
        assert llm.call_count == 2
        assert agent.awaited_background == set()
        assert any(a.kind == "tool_done" for a in result.activities)
    finally:
        tool.release.set()
        await asyncio.gather(settled, return_exceptions=True)
        await agent.stop()


async def test_a_result_that_joins_the_turn_of_a_user_is_the_answer(tmp_path):
    """Fault: a user spoke when the work was done, and the task had no answer."""
    script = [BACKGROUND_CALL, "Hello to you.", "it said released", "unused"]
    llm = _GatedLLM(gate_request=2, script=script)
    agent = await _build(tmp_path, llm)
    tool = _BlockingTool()
    agent.add_tool(tool)
    settled = asyncio.create_task(agent.run_until_settled("GO"))
    try:
        await asyncio.wait_for(tool.entered.wait(), 10)
        await _first_turn_over(agent, llm, 1)
        agent.post_event(create_user_input_event("HELLO"))
        await asyncio.wait_for(llm.entered.wait(), 10)
        tool.release.set()
        await wait_until(lambda: agent.has_pending_mid_turn_inputs, what="the result")
        llm.release.set()
        result = await asyncio.wait_for(settled, 10)
        assert (result.status, llm.call_count) == ("ok", 3)
        assert result.text.endswith("it said released")
        assert any(a.kind == "tool_done" for a in result.activities)
    finally:
        tool.release.set()
        llm.release.set()
        await asyncio.gather(settled, return_exceptions=True)
        await agent.stop()


async def test_what_a_user_is_told_meanwhile_is_not_the_answer(tmp_path):
    llm = ScriptedLLM([BACKGROUND_CALL, "Hello to you.", "unused"])
    agent = await _build(tmp_path, llm)
    tool = _BlockingTool()
    agent.add_tool(tool)
    settled = asyncio.create_task(
        agent.run_until_settled("GO", idle_timeout=0.3, raise_on_error=False)
    )
    try:
        await asyncio.wait_for(tool.entered.wait(), 10)
        await _first_turn_over(agent, llm, 1)
        agent.post_event(create_user_input_event("HELLO"))
        result = await asyncio.wait_for(settled, 10)
        assert (result.status, llm.call_count) == ("timeout", 2)
        assert result.text.strip() == "Started it."
        assert [a.kind for a in result.activities].count("processing_start") == 1
    finally:
        tool.release.set()
        await asyncio.gather(settled, return_exceptions=True)
        await agent.stop()


async def test_run_returns_with_the_first_turn_while_the_job_still_runs(tmp_path):
    llm = ScriptedLLM([BACKGROUND_CALL, "unused"])
    agent = await _build(tmp_path, llm)
    tool = _BlockingTool()
    agent.add_tool(tool)
    try:
        result = await asyncio.wait_for(agent.run("GO"), 10)
        assert result.text.strip() == "Started it."
        assert not tool.release.is_set() and not tool.cancelled.is_set()
    finally:
        tool.release.set()
        await agent.stop()


async def test_run_until_settled_without_background_work_is_one_turn(tmp_path):
    llm = ScriptedLLM(["only answer", "unused"])
    agent = await _build(tmp_path, llm)
    try:
        result = await asyncio.wait_for(agent.run_until_settled("GO"), 10)
        assert (result.status, result.text) == ("ok", "only answer")
        assert llm.call_count == 1
    finally:
        await agent.stop()


async def test_run_until_settled_waits_for_a_job_started_before_a_follow_up(tmp_path):
    llm = ScriptedLLM(
        [
            "[/job_a]\n@@run_in_background=true\n[job_a/]\n"
            "[/job_b]\n@@run_in_background=true\n[job_b/]",
            "a is done",
            "b is done",
        ]
    )
    agent = await _build(tmp_path, llm)
    job_a, job_b = _background_tool("job_a"), _background_tool("job_b")
    agent.add_tool(job_a)
    agent.add_tool(job_b)
    settled = asyncio.create_task(agent.run_until_settled("GO"))
    try:
        await asyncio.wait_for(job_b.entered.wait(), 10)
        await _first_turn_over(agent, llm, 1)
        job_a.release.set()
        await _first_turn_over(agent, llm, 2)
        assert not settled.done()
        job_b.release.set()
        result = await asyncio.wait_for(settled, 10)
        assert (result.status, result.text) == ("ok", "b is done")
    finally:
        job_a.release.set()
        job_b.release.set()
        await asyncio.gather(settled, return_exceptions=True)
        await agent.stop()


async def test_a_turn_queued_behind_the_driven_one_is_part_of_the_result(tmp_path):
    llm = ScriptedLLM(["first", "second", "unused"])
    agent = await _build(tmp_path, llm)
    settled = asyncio.create_task(agent.run_until_settled("GO"))
    try:
        await asyncio.sleep(0)
        behind = TriggerEvent(type="drive_ready", content="next", stackable=False)
        queued = asyncio.create_task(agent.run_event(behind))
        result = await asyncio.wait_for(settled, 10)
        assert (result.status, result.text) == ("ok", "second")
        assert [a.kind for a in result.activities].count("processing_start") == 2
        assert (await queued).text == "second"
    finally:
        await agent.stop()


async def test_a_promoted_job_that_ended_within_its_round_is_not_waited_for(tmp_path):
    llm = ScriptedLLM(["[/job_a][job_a/]\n[/job_b][job_b/]", "all in", "unused"])
    agent = await _build(tmp_path, llm)
    job_a, job_b = _background_tool("job_a"), _background_tool("job_b")
    agent.add_tool(job_a)
    agent.add_tool(job_b)
    settled = asyncio.create_task(agent.run_until_settled("GO"))
    try:
        await asyncio.wait_for(job_b.entered.wait(), 10)
        (promoted,) = [j for j in agent.model_calls if j.startswith("job_a")]
        assert agent._promote_handle(promoted)
        job_a.release.set()

        async def reported():
            while promoted in agent.model_calls:
                await asyncio.sleep(0)

        await asyncio.wait_for(reported(), 10)
        job_b.release.set()
        result = await asyncio.wait_for(settled, 10)
        assert result.status == "ok"
        assert agent.awaited_background == set()
    finally:
        job_a.release.set()
        job_b.release.set()
        settled.cancel()
        await asyncio.gather(settled, return_exceptions=True)
        await agent.stop()


async def test_an_agent_that_ends_in_a_follow_up_turn_ends_the_wait(tmp_path):
    llm = ScriptedLLM([BACKGROUND_CALL, "ALL FINISHED", "unused"])
    agent = await _build(tmp_path, llm, termination={"keywords": ["ALL FINISHED"]})
    tool = _BlockingTool()
    agent.add_tool(tool)
    settled = asyncio.create_task(agent.run_until_settled("GO"))
    try:
        await _first_turn_over(agent, llm, 1)
        tool.release.set()
        result = await asyncio.wait_for(settled, 10)
        assert (result.status, result.text) == ("ok", "ALL FINISHED")
    finally:
        tool.release.set()
        settled.cancel()
        await asyncio.gather(settled, return_exceptions=True)
        await agent.stop()


async def test_the_jobs_waited_for_are_announced_once_per_change(tmp_path):
    llm = ScriptedLLM(
        [
            "[/job_a]\n@@note=build it all\n@@run_in_background=true\n[job_a/]\n"
            "[/job_b]\n@@run_in_background=true\n[job_b/]",
            "a is done",
            "b is done",
        ]
    )
    agent = await _build(tmp_path, llm)
    job_a, job_b = _background_tool("job_a"), _background_tool("job_b")
    agent.add_tool(job_a)
    agent.add_tool(job_b)
    told = []
    settled = asyncio.create_task(agent.run_until_settled("GO", on_wait=told.append))

    async def until(count):
        while len(told) < count:
            await asyncio.sleep(0)

    try:
        await asyncio.wait_for(until(1), 10)
        job_a.release.set()
        await asyncio.wait_for(until(2), 10)
        job_b.release.set()
        await asyncio.wait_for(settled, 10)
        (first, second), (last,) = told
        assert first.startswith("job_a[") and first.endswith("] (build it all)")
        assert second == last and last.startswith("job_b[") and last.endswith("]")
    finally:
        job_a.release.set()
        job_b.release.set()
        await asyncio.gather(settled, return_exceptions=True)
        await agent.stop()


async def test_an_unchanged_wait_is_announced_again_at_the_interval(tmp_path):
    agent = await _build(tmp_path, ScriptedLLM([BACKGROUND_CALL, "done"]))
    tool = _BlockingTool()
    agent.add_tool(tool)
    told = []
    settled = asyncio.create_task(
        agent.run_until_settled("GO", on_wait=told.append, wait_notice_every=0.02)
    )

    async def three_times():
        while len(told) < 3:
            await asyncio.sleep(0.01)

    try:
        await asyncio.wait_for(three_times(), 10)
        assert told[0] and told[0] == told[1] == told[2]
        tool.release.set()
        assert (await asyncio.wait_for(settled, 10)).ok
    finally:
        tool.release.set()
        await asyncio.gather(settled, return_exceptions=True)
        await agent.stop()


async def test_idle_timeout_ends_the_wait_and_leaves_the_job_running(tmp_path):
    llm = ScriptedLLM([BACKGROUND_CALL, "unused"])
    agent = await _build(tmp_path, llm)
    tool = _BlockingTool()
    agent.add_tool(tool)
    try:
        result = await asyncio.wait_for(
            agent.run_until_settled("GO", idle_timeout=0.05, raise_on_error=False), 10
        )
        assert result.status == "timeout"
        assert result.text.strip() == "Started it."
        (job_id,) = agent.awaited_background
        _, label = make_job_label(job_id)
        assert (
            result.error == f"background work still running after 0.05s idle: {label}"
        )
        assert not tool.cancelled.is_set()
        with pytest.raises(agent_turn.TurnTimeoutError, match="still running"):
            await agent.run_until_settled("AGAIN", idle_timeout=0.05)
    finally:
        tool.release.set()
        await agent.stop()


async def test_the_idle_timeout_starts_again_after_a_follow_up_turn(tmp_path):
    llm = ScriptedLLM(
        [
            "[/job_a]\n@@run_in_background=true\n[job_a/]\n"
            "[/job_b]\n@@run_in_background=true\n[job_b/]",
            "a is done",
            "unused",
        ]
    )
    agent = await _build(tmp_path, llm)
    job_a, job_b = _background_tool("job_a"), _background_tool("job_b")
    agent.add_tool(job_a)
    agent.add_tool(job_b)
    settled = asyncio.create_task(
        agent.run_until_settled("GO", idle_timeout=0.3, raise_on_error=False)
    )
    try:
        await asyncio.wait_for(job_b.entered.wait(), 10)
        job_a.release.set()
        result = await asyncio.wait_for(settled, 10)
        assert (result.status, result.text) == ("timeout", "a is done")
        assert "still running after 0.3s idle: job_b[" in result.error
    finally:
        job_a.release.set()
        job_b.release.set()
        settled.cancel()
        await asyncio.gather(settled, return_exceptions=True)
        await agent.stop()


async def test_the_timeout_covers_the_wait_for_background_work(tmp_path):
    llm = ScriptedLLM([BACKGROUND_CALL, "unused"])
    agent = await _build(tmp_path, llm)
    tool = _BlockingTool()
    agent.add_tool(tool)
    try:
        result = await asyncio.wait_for(
            agent.run_until_settled("GO", timeout=0.3, raise_on_error=False), 10
        )
        assert (result.status, result.error) == ("timeout", "exceeded timeout=0.3s")
        assert result.text.strip() == "Started it."
        assert 0.2 <= result.duration_s < 5
    finally:
        tool.release.set()
        await agent.stop()


async def test_the_timeout_interrupts_a_follow_up_turn_in_progress(tmp_path):
    llm = _GatedLLM(gate_request=2, script=[BACKGROUND_CALL, "never said"])
    agent = await _build(tmp_path, llm)
    tool = _BlockingTool()
    agent.add_tool(tool)
    tool.release.set()
    try:
        result = await asyncio.wait_for(
            agent.run_until_settled("GO", timeout=0.5, raise_on_error=False), 10
        )
        assert (result.status, result.error) == ("timeout", "exceeded timeout=0.5s")
        assert llm.entered.is_set() and llm.cancelled.is_set()
        assert result.text.strip() == "Started it."
        assert not agent.is_processing
    finally:
        llm.release.set()
        await agent.stop()


class _QuickTool(BaseTool):
    tool_name = "quick"
    description = "Answer at once."
    execution_mode = ExecutionMode.DIRECT
    supports_background = True

    def get_parameters_schema(self):
        return {"type": "object", "properties": {}}

    async def _execute(self, args, context=None):
        return ToolResult(output="quick result")


@pytest.mark.parametrize(("background_jobs", "turns"), [(True, 2), (False, 1)])
async def test_background_jobs_off_runs_a_background_call_in_the_foreground(
    tmp_path, background_jobs, turns
):
    call = "[/quick]\n@@run_in_background=true\n[quick/]"
    llm = ScriptedLLM([call, "saw it", "unused"])
    agent = await _build(tmp_path, llm, background_jobs=background_jobs)
    agent.add_tool(_QuickTool())
    started = []
    agent.output_router.add_secondary(_TurnCounter(started))
    try:
        result = await asyncio.wait_for(agent.run("GO"), 10)
        assert result.status == "ok"

        async def answered():
            while llm.call_count < 2 or agent.is_processing:
                await asyncio.sleep(0)

        await asyncio.wait_for(answered(), 10)
        assert len(started) == turns
        assert (result.text == "saw it") is (not background_jobs)
        names = [s.name for s in agent.controller._get_native_tool_schemas()]
        assert "quick" in names
        for schema in agent.controller._get_native_tool_schemas():
            if schema.name == "quick":
                offered = "run_in_background" in schema.parameters["properties"]
                assert offered is background_jobs
    finally:
        await agent.stop()


class _TurnCounter(BaseOutputModule):
    def __init__(self, started):
        super().__init__()
        self.started = started

    async def write(self, content):
        pass

    async def on_processing_start(self):
        self.started.append(1)


@pytest.mark.parametrize("background_jobs", [True, False])
async def test_background_jobs_off_starts_sub_agents_in_the_foreground(
    tmp_path, background_jobs
):
    call = ScriptEntry("[/explore]look[explore/]", match="GO")
    agent = await _build(
        tmp_path,
        ScriptedLLM([call, ScriptEntry("fine")]),
        background_jobs=background_jobs,
    )
    agent.subagent_manager.register(SubAgentConfig(name="explore", tools=[]))
    llm = agent.subagent_manager.llm = _GatedLLM()
    turn = asyncio.create_task(agent.run("GO", timeout=10))
    try:
        await asyncio.wait_for(llm.entered.wait(), 10)
        [scout] = agent.model_calls.values()
        assert scout.background is background_jobs
        if background_jobs:
            await turn
        assert not llm.release.is_set() and turn.done() is background_jobs
        llm.release.set()
        await turn
    finally:
        llm.release.set()
        await asyncio.gather(turn, return_exceptions=True)
        await agent.stop()
