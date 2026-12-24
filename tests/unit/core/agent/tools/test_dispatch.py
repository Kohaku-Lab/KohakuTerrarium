"""Unit tests for :mod:`kohakuterrarium.core.agent.tools.dispatch`."""

import asyncio
from typing import Any
from unittest.mock import MagicMock

import pytest

from kohakuterrarium.core.agent.turn.event_loop import AgentEventLoopMixin
from kohakuterrarium.core.agent.turn.interrupt import AgentInterruptMixin
from kohakuterrarium.core.compact.splice import is_real_user_message
from kohakuterrarium.core.conversation.elide import (
    TOOL_FEEDBACK_KIND,
    _is_tool_feedback,
)
from kohakuterrarium.core.agent.tools.dispatch import AgentToolsMixin, _TurnResult
from kohakuterrarium.core.agent.turn.call_ends import AgentCallEndsMixin
from kohakuterrarium.core.jobs.backgroundify import BackgroundifyHandle
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.core.conversation.conversation import Conversation
from kohakuterrarium.core.event_inbox import EventEnvelope, EventInbox
from kohakuterrarium.core.events import create_user_input_event
from kohakuterrarium.core.jobs.job import JobResult
from kohakuterrarium.llm.message import ImagePart
from kohakuterrarium.modules.plugin.base import BasePlugin
from kohakuterrarium.modules.plugin.manager.manager import PluginManager
from kohakuterrarium.parsing import ToolCallEvent
from tests.helpers.waiting import DEFAULT_TIMEOUT, wait_until

# ── fake agent harness ───────────────────────────────────────────


class _Router:
    def __init__(self):
        self.activity_calls: list[tuple] = []

    def notify_activity(self, kind, msg, metadata=None):
        self.activity_calls.append((kind, msg, metadata))


class _Controller:
    def __init__(self):
        self.conversation = Conversation()
        self.conversation.append("system", "sys")


class _SubAgentJob:
    def __init__(self):
        self.subagent = MagicMock()
        self.subagent.cancel = MagicMock()


class _SubAgentManager:
    def __init__(self):
        self._jobs: dict[str, _SubAgentJob] = {}
        self._results: dict[str, Any] = {}

    def get_result(self, job_id):
        return self._results.get(job_id)


class _FakeExecutor:
    def __init__(self):
        self._results: dict[str, Any] = {}

    def get_result(self, jid):
        return self._results.get(jid)

    def background_note(self, jid):
        return f" Note on {jid}."


class _FakeAgent(AgentToolsMixin, AgentCallEndsMixin, AgentEventLoopMixin):
    def __init__(self):
        self.config = AgentConfig(name="fake")
        self._init_call_ends_state()
        self.output_router = _Router()
        self.subagent_manager = _SubAgentManager()
        self.executor = _FakeExecutor()
        self.controller = _Controller()
        self._event_inbox = EventInbox()
        self._direct_job_meta = {}
        self._active_handles = {}
        self._interrupt_finalizers = set()
        self._interrupt_fence_wakeup = asyncio.Event()
        self._interrupt_finalizer_error = None
        self._bg_controller_notify = {}
        self._termination_checker = None
        self._running = True


@pytest.fixture
def agent():
    return _FakeAgent()


@pytest.mark.parametrize("cancelled", [True, False])
async def test_text_cancellation_feedback_precedes_tracking_release(agent, cancelled):
    job_id = "bash_text_cancel"
    agent._register_direct_job(job_id, kind="tool", name="bash")
    result = JobResult(
        job_id=job_id,
        error="cancelled by user",
        cancelled=cancelled,
        metadata={} if cancelled else {"interrupted": True},
    )

    async def finish():
        return result

    task = asyncio.create_task(finish())
    agent._active_handles[job_id] = BackgroundifyHandle(task, job_id=job_id)
    await agent._finalize_interrupted_direct_job(job_id)
    feedback = agent.controller.conversation.get_messages()[-1]
    assert feedback.role == "user"
    assert "cancelled by user" in feedback.content
    assert feedback.metadata["kind"] == TOOL_FEEDBACK_KIND
    assert not is_real_user_message(feedback)
    assert _is_tool_feedback(feedback)
    assert feedback.metadata["job_ids"] == [job_id]
    assert feedback.metadata["origin_known"] is False
    assert job_id not in agent._direct_job_meta
    await agent._finalize_interrupted_direct_job(job_id)
    assert len(agent.controller.conversation.get_messages()) == 2


async def test_a_message_sent_as_the_wait_begins_promotes_the_job(agent):
    release = asyncio.Event()
    job = BackgroundifyHandle(asyncio.create_task(release.wait()), job_id="job")
    agent._active_handles["job"] = job
    agent._register_direct_job("job", kind="tool", name="work")

    async def send():
        agent._event_inbox.put(EventEnvelope(create_user_input_event("hello")))

    collector = asyncio.create_task(
        agent._wait_handles({"job": job}, ["job"], agent.controller, {}, False)
    )
    # Runs in the same tick as the collector's first step.
    sending = asyncio.create_task(send())
    try:
        assert await asyncio.wait_for(collector, 5) == ({}, True)
    finally:
        release.set()
        await sending


@pytest.mark.parametrize("legacy", [False, True])
async def test_collector_cancel_during_arrival_cleanup_releases_ownership(
    agent, legacy
):
    entered, release = asyncio.Event(), asyncio.Event()

    class Inbox:
        def has_event(self, predicate):
            return False

        async def wait_put(self):
            try:
                await asyncio.Future()
            except asyncio.CancelledError:
                entered.set()
                await release.wait()

    async def finish():
        return JobResult(job_id="job", output="done")

    agent._event_inbox = Inbox()
    task = asyncio.create_task(finish())
    handle = BackgroundifyHandle(task, job_id="job")
    agent._active_handles["job"] = handle
    agent.controller.conversation.append("assistant", "", tool_calls=[{"id": "call"}])
    agent._register_direct_job("job", kind="tool", name="work", tool_call_id="call")

    class LegacyTask(asyncio.Task):
        cancelling = None

    collector = (LegacyTask if legacy else asyncio.create_task)(
        agent._wait_handles(
            {"job": handle}, ["job"], agent.controller, {"job": "call"}, True
        )
    )
    try:
        await asyncio.wait_for(entered.wait(), DEFAULT_TIMEOUT)
        collector.cancel()
        with pytest.raises(asyncio.CancelledError):
            await collector
        await agent._finalize_interrupted_direct_job("job")
        assert len(agent.output_router.activity_calls) == 1
        assert (
            len(
                [
                    m
                    for m in agent.controller.conversation.get_messages()
                    if m.role == "tool"
                ]
            )
            == 1
        )
    finally:
        release.set()
        await asyncio.gather(collector, return_exceptions=True)


@pytest.mark.parametrize("scheduled", [False, True])
async def test_promotion_rechecks_finalizer_ownership(agent, monkeypatch, scheduled):
    async def work():
        await asyncio.Future()

    task = asyncio.create_task(work())
    handle = BackgroundifyHandle(task, job_id="job")
    agent._active_handles["job"] = handle
    agent._register_direct_job("job", kind="tool", name="work")
    if not scheduled:
        agent._start_interrupt_finalizer("job")
    callbacks = []
    try:
        if scheduled:
            loop = MagicMock()
            loop.is_closed.return_value = False
            loop.call_soon_threadsafe.side_effect = lambda fn, *args: callbacks.append(
                (fn, args)
            )
            agent._loop = loop
            with monkeypatch.context() as patch:
                patch.setattr(
                    asyncio, "get_running_loop", MagicMock(side_effect=RuntimeError)
                )
                AgentInterruptMixin._promote_handle(agent, "job")
            agent._start_interrupt_finalizer("job")
            for fn, args in callbacks:
                fn(*args)
        else:
            assert not AgentInterruptMixin._promote_handle(agent, "job")
        assert not handle.promoted
        assert agent.output_router.activity_calls == []
    finally:
        task.cancel()
        await asyncio.gather(task, *agent._interrupt_finalizers, return_exceptions=True)


# ── _register_direct_job / _clear_direct_job_tracking ────────────


class TestRegisterAndClear:
    def test_register_records_metadata(self, agent):
        agent._register_direct_job(
            "bash_1", kind="tool", name="bash", tool_call_id="call_1"
        )
        meta = agent._direct_job_meta["bash_1"]
        assert meta["kind"] == "tool"
        assert meta["name"] == "bash"
        assert meta["tool_call_id"] == "call_1"
        assert meta["background"] is False
        assert meta["interruptible"] is True
        assert "started_at" in meta

    def test_clear_removes_all_traces(self, agent):
        agent._register_direct_job("x", kind="tool", name="t")
        agent._active_handles["x"] = MagicMock()
        agent._bg_controller_notify["x"] = True
        agent._clear_direct_job_tracking("x")
        assert "x" not in agent._direct_job_meta
        assert "x" not in agent._active_handles
        assert "x" not in agent._bg_controller_notify


# ── _interrupt_direct_job ────────────────────────────────────────


class TestInterruptDirectJob:
    def test_no_meta_returns_false(self, agent):
        assert agent._interrupt_direct_job("ghost") is False

    def test_promoted_returns_false(self, agent):
        agent._register_direct_job("x", kind="tool", name="t")
        h = MagicMock(spec=BackgroundifyHandle)
        h.promoted = True
        h.done = False
        agent._active_handles["x"] = h
        assert agent._interrupt_direct_job("x") is False

    def test_done_returns_false(self, agent):
        agent._register_direct_job("x", kind="tool", name="t")
        h = MagicMock(spec=BackgroundifyHandle)
        h.promoted = False
        h.done = True
        agent._active_handles["x"] = h
        assert agent._interrupt_direct_job("x") is False

    async def test_active_tool_cancelled(self, agent):
        agent._register_direct_job("x", kind="tool", name="t")
        h = MagicMock(spec=BackgroundifyHandle)
        h.promoted = False
        h.done = False
        h.task = MagicMock()
        h.task.cancelling.return_value = 0
        agent._active_handles["x"] = h
        ok = agent._interrupt_direct_job("x")
        assert ok is True
        h.task.cancel.assert_called_once()
        # Let the finalize task run.
        for _ in range(5):
            await asyncio.sleep(0)

    async def test_subagent_cancellation_also_cancels_subagent(self, agent):
        agent._register_direct_job("agent_x", kind="subagent", name="explore")
        h = MagicMock(spec=BackgroundifyHandle)
        h.promoted = False
        h.done = False
        h.task = MagicMock()
        h.task.cancelling.return_value = 0
        agent._active_handles["agent_x"] = h
        job = _SubAgentJob()
        agent.subagent_manager._jobs["agent_x"] = job
        ok = agent._interrupt_direct_job("agent_x")
        assert ok is True
        job.subagent.cancel.assert_called_once()


# ── _emit_direct_completion_activity ─────────────────────────────


class TestEmitDirectCompletion:
    def test_tool_ok(self, agent):
        agent._register_direct_job("bash_x", kind="tool", name="bash")
        result = JobResult(job_id="bash_x", output="hello", exit_code=0)
        agent._emit_direct_completion_activity("bash_x", result)
        kinds = [c[0] for c in agent.output_router.activity_calls]
        assert "tool_done" in kinds

    def test_tool_done_carries_full_output_and_preview(self, agent):
        # The event log must keep the full tool output (recoverable via
        # search_history) while UI rendering keeps using the bounded preview.
        agent._register_direct_job("bash_x", kind="tool", name="bash")
        big = "x" * 12000
        result = JobResult(job_id="bash_x", output=big, exit_code=0)
        agent._emit_direct_completion_activity("bash_x", result)
        meta = next(
            c[2] for c in agent.output_router.activity_calls if c[0] == "tool_done"
        )
        assert meta["output"] == big
        assert meta["output_preview"] == big[:5000]
        assert len(meta["output_preview"]) == 5000

    def test_tool_done_preserves_structured_media_result(self, agent):
        agent._register_direct_job(
            "grok_image_gen_x", kind="tool", name="grok_image_gen"
        )
        parts = [ImagePart(url="/api/sessions/g/artifacts/generated_images/a.jpeg")]
        result = JobResult(job_id="grok_image_gen_x", output=parts, exit_code=0)

        agent._emit_direct_completion_activity("grok_image_gen_x", result)

        meta = next(
            c[2] for c in agent.output_router.activity_calls if c[0] == "tool_done"
        )
        assert meta["result"] == [part.to_dict() for part in parts]
        assert meta["output"] == parts

    def test_tool_done_only_forwards_explicit_session_metadata(self, agent):
        agent._register_direct_job("web_search_x", kind="tool", name="web_search")
        result = JobResult(
            job_id="web_search_x",
            output="answer",
            exit_code=0,
            metadata={
                "secret": "must-not-persist",
                "session_metadata": {
                    "backend": "deepseek",
                    "citation_status": "verified",
                },
            },
        )

        agent._emit_direct_completion_activity("web_search_x", result)

        meta = next(
            c[2] for c in agent.output_router.activity_calls if c[0] == "tool_done"
        )
        assert meta["tool_metadata"] == {
            "backend": "deepseek",
            "citation_status": "verified",
        }
        assert "must-not-persist" not in repr(meta)

    def test_tool_error(self, agent):
        agent._register_direct_job("bash_x", kind="tool", name="bash")
        result = JobResult(job_id="bash_x", error="boom", output="")
        agent._emit_direct_completion_activity("bash_x", result)
        kinds = [c[0] for c in agent.output_router.activity_calls]
        assert "tool_error" in kinds

    def test_a_call_that_never_ran_ends_as_not_started(self, agent):
        said = {"error": "Not started. The lock is held."}
        for metadata, state, text in (
            ({"command_started": False}, "not_started", "[bash[x]] Not started. "),
            ({"command_started": True}, "error", "[bash[x]] ERROR: Not started. "),
        ):
            result = JobResult(job_id="bash_x", output="", metadata=metadata, **said)
            agent._register_direct_job("bash_x", kind="tool", name="bash")
            agent._emit_direct_completion_activity("bash_x", result)
            kind, detail, meta = agent.output_router.activity_calls[-1]
            assert (kind, meta["final_state"]) == ("tool_error", state)
            assert detail.startswith(text) and meta["error"] == said["error"]

    def test_nonzero_exit_code_emits_tool_error(self, agent):
        agent._register_direct_job("bash_x", kind="tool", name="bash")
        result = JobResult(job_id="bash_x", output="bad", exit_code=2)

        agent._emit_direct_completion_activity("bash_x", result)

        kind, _detail, metadata = agent.output_router.activity_calls[-1]
        assert kind == "tool_error"
        assert metadata["exit_code"] == 2

    def test_exception_result(self, agent):
        agent._register_direct_job("bash_x", kind="tool", name="bash")
        agent._emit_direct_completion_activity("bash_x", RuntimeError("oops"))
        kinds = [c[0] for c in agent.output_router.activity_calls]
        assert "tool_error" in kinds
        # final_state on metadata is 'error' for plain exceptions.
        meta = next(
            c[2] for c in agent.output_router.activity_calls if c[0] == "tool_error"
        )
        assert meta["final_state"] == "error"

    def test_cancelled_via_jobresult(self, agent):
        agent._register_direct_job("bash_x", kind="tool", name="bash")
        result = JobResult(
            job_id="bash_x",
            error="cancelled",
            output="",
            metadata={"interrupted": True, "final_state": "interrupted"},
        )
        # interrupted flag stored on the JobResult dataclass via direct setattr.
        object.__setattr__(result, "interrupted", True)
        agent._emit_direct_completion_activity("bash_x", result)
        meta = next(
            c[2] for c in agent.output_router.activity_calls if c[0] == "tool_error"
        )
        assert meta["interrupted"] is True

    def test_subagent_ok(self, agent):
        agent._register_direct_job("agent_x", kind="subagent", name="explore")
        result = MagicMock()
        result.output = "ok output"
        result.error = None
        result.exit_code = 0
        result.turns = 3
        result.duration = 1.5
        result.total_tokens = 100
        result.prompt_tokens = 60
        result.completion_tokens = 40
        result.cached_tokens = 20
        result.metadata = {
            "tools_used": ["bash"],
            "subagent": "explore",
            "llm_name": "openai/worker",
            "model": "gpt-worker",
        }
        result.get_text_output = lambda: "ok output"
        agent._emit_direct_completion_activity("agent_x", result)
        kinds = [c[0] for c in agent.output_router.activity_calls]
        assert "subagent_done" in kinds
        meta = next(
            c[2] for c in agent.output_router.activity_calls if c[0] == "subagent_done"
        )
        assert meta["subagent"] == "explore"
        assert meta["llm_name"] == "openai/worker"
        assert meta["model"] == "gpt-worker"


# ── _emit_interrupted_activity ───────────────────────────────────


class TestEmitInterruptedActivity:
    def test_tool_interrupt(self, agent):
        agent._register_direct_job("bash_x", kind="tool", name="bash")
        result = JobResult(job_id="bash_x", error="User manually interrupted this job.")
        agent._emit_interrupted_activity("bash_x", result)
        kinds = [c[0] for c in agent.output_router.activity_calls]
        assert "tool_error" in kinds
        meta = next(
            c[2] for c in agent.output_router.activity_calls if c[0] == "tool_error"
        )
        assert meta["interrupted"] is True

    def test_subagent_interrupt(self, agent):
        agent._register_direct_job("agent_x", kind="subagent", name="explore")
        result = MagicMock()
        result.error = "interrupted"
        result.output = ""
        result.turns = 1
        result.duration = 0.5
        result.total_tokens = 0
        result.prompt_tokens = 0
        result.completion_tokens = 0
        result.cached_tokens = 0
        result.metadata = {}
        agent._emit_interrupted_activity("agent_x", result)
        kinds = [c[0] for c in agent.output_router.activity_calls]
        assert "subagent_error" in kinds


# ── _add_native_results_to_conversation ──────────────────────────


class TestAddNativeResults:
    def test_ok_result_appended(self, agent):
        result = JobResult(job_id="bash_x", output="hello", exit_code=0)
        agent._add_native_results_to_conversation(
            agent.controller,
            ["bash_x"],
            {"bash_x": result},
            {"bash_x": "call_1"},
        )
        last = agent.controller.conversation.get_messages()[-1]
        assert last.role == "tool"
        assert last.tool_call_id == "call_1"
        assert "hello" in last.content

    def test_error_result_prefixed(self, agent):
        result = JobResult(job_id="bash_x", error="boom", output="")
        agent._add_native_results_to_conversation(
            agent.controller,
            ["bash_x"],
            {"bash_x": result},
            {"bash_x": "call_1"},
        )
        last = agent.controller.conversation.get_messages()[-1]
        assert "Error" in last.content
        assert "boom" in last.content

    def test_exception_result(self, agent):
        agent._add_native_results_to_conversation(
            agent.controller,
            ["bash_x"],
            {"bash_x": RuntimeError("crash")},
            {"bash_x": "call_1"},
        )
        last = agent.controller.conversation.get_messages()[-1]
        assert "Error" in last.content
        assert "crash" in last.content

    def test_interrupted_jobresult_prefixed(self, agent):
        result = JobResult(job_id="bash_x", error="cancelled", output="")
        object.__setattr__(result, "interrupted", True)
        agent._add_native_results_to_conversation(
            agent.controller,
            ["bash_x"],
            {"bash_x": result},
            {"bash_x": "call_1"},
        )
        last = agent.controller.conversation.get_messages()[-1]
        assert "Interrupted" in last.content

    def test_promoted_jobs_skipped(self, agent):
        # No result entry for "x" → loop skips.
        before = len(agent.controller.conversation.get_messages())
        agent._add_native_results_to_conversation(
            agent.controller,
            ["x"],
            {},  # promoted
            {},
        )
        after = len(agent.controller.conversation.get_messages())
        assert after == before


# ── _format_text_results ─────────────────────────────────────────


class TestFormatTextResults:
    def test_ok_result(self, agent):
        result = JobResult(job_id="bash_x", output="hello", exit_code=0)
        out = agent._format_text_results(["bash_x"], {"bash_x": result})
        assert "bash_x" in out
        assert "hello" in out
        assert "OK" in out

    def test_error_result(self, agent):
        result = JobResult(job_id="bash_x", error="boom")
        out = agent._format_text_results(["bash_x"], {"bash_x": result})
        assert "ERROR" in out
        assert "boom" in out

    def test_exception_result(self, agent):
        out = agent._format_text_results(["bash_x"], {"bash_x": RuntimeError("oops")})
        assert "FAILED" in out
        assert "oops" in out

    def test_promoted_skipped(self, agent):
        out = agent._format_text_results(["x"], {})
        assert out == ""

    def test_interrupted_jobresult_state(self, agent):
        result = JobResult(job_id="x", error="cancelled", output="")
        object.__setattr__(result, "interrupted", True)
        out = agent._format_text_results(["x"], {"x": result})
        assert "INTERRUPTED" in out

    def test_nonzero_exit_code(self, agent):
        result = JobResult(job_id="x", output="bad", exit_code=2)
        out = agent._format_text_results(["x"], {"x": result})
        assert "exit=2" in out


# ── _handle_promotion ────────────────────────────────────────────


class TestHandlePromotion:
    def test_native_mode_appends_placeholder(self, agent):
        agent.controller.conversation.append(
            "assistant", "", tool_calls=[{"id": "call_1"}]
        )
        agent._register_direct_job(
            "bash_x", kind="tool", name="bash", tool_call_id="call_1"
        )
        agent._handle_promotion(
            "bash_x",
            agent.controller,
            tool_call_ids={"bash_x": "call_1"},
            native_mode=True,
        )
        last = agent.controller.conversation.get_messages()[-1]
        assert last.role == "tool"
        assert "running in background as job" in last.content
        assert "separate message" in last.content
        # PR3: the slot closes immediately with a definitive ack.
        assert last.metadata["tool_result_phase"] == "final"
        assert "bash_x" in last.content
        assert last.content.endswith("Note on bash_x.]")

    def test_promoted_slot_closed_no_later_pairing(self, agent):
        """PR3: the promotion ack is definitive — no response slot stays
        open, so a later completion cannot (and need not) pair."""
        agent.controller.conversation.append(
            "assistant", "", tool_calls=[{"id": "call_1"}]
        )
        agent._register_direct_job(
            "bash_x", kind="tool", name="bash", tool_call_id="call_1"
        )
        agent._handle_promotion(
            "bash_x",
            agent.controller,
            tool_call_ids={"bash_x": "call_1"},
            native_mode=True,
        )
        announcement = agent._direct_job_meta["bash_x"].get("announcement")
        assert announcement is not None
        assert (
            agent.controller.conversation.owes_tool_response("call_1", announcement)
            is False
        )
        # Unanswered tool call no longer exists after the ack.
        assert agent.controller.conversation.unanswered_tool_call("call_1") is None

    def test_non_native_no_append(self, agent):
        before = len(agent.controller.conversation.get_messages())
        agent._handle_promotion(
            "bash_x",
            agent.controller,
            tool_call_ids={},
            native_mode=False,
        )
        # No tool message appended.
        after_messages = agent.controller.conversation.get_messages()
        # The activity is emitted but no conversation append.
        assert all(m.role != "tool" for m in after_messages[before:])

    def test_meta_marked_background(self, agent):
        agent._register_direct_job("bash_x", kind="tool", name="bash")
        agent._handle_promotion(
            "bash_x",
            agent.controller,
            tool_call_ids={},
            native_mode=False,
        )
        assert agent._direct_job_meta["bash_x"]["background"] is True
        assert agent._direct_job_meta["bash_x"]["interruptible"] is False


# ── _wait_handles ────────────────────────────────────────────────


class TestWaitHandles:
    async def test_empty_returns_empty(self, agent):
        results, promotions = await agent._wait_handles(
            {}, [], agent.controller, {}, False
        )
        assert results == {}
        assert promotions is False

    async def test_completes_normally(self, agent):
        async def coro():
            return JobResult(job_id="x", output="hi")

        task = asyncio.create_task(coro())
        handle = BackgroundifyHandle(job_id="x", task=task)
        await asyncio.sleep(0.01)
        agent._register_direct_job("x", kind="tool", name="t")
        results, _ = await agent._wait_handles(
            {"x": handle}, ["x"], agent.controller, {}, False
        )
        assert "x" in results

    @pytest.mark.parametrize("notify", [True, False])
    async def test_promotion_recorded(self, agent, notify):
        release, admitted = asyncio.Event(), asyncio.Event()

        async def coro():
            await release.wait()
            return JobResult(job_id="x", output="finished")

        async def complete(job_id, result):
            await agent._on_backgroundify_complete(job_id, result)
            admitted.set()

        task = asyncio.create_task(coro())
        handle = BackgroundifyHandle(task, "x", on_bg_complete=complete)
        agent._active_handles["x"] = handle
        agent._bg_controller_notify["x"] = notify
        agent.controller.conversation.append(
            "assistant", "", tool_calls=[{"id": "call_1"}]
        )
        agent._register_direct_job("x", kind="tool", name="t", tool_call_id="call_1")
        assert handle.promote()
        try:
            results, promotions = await agent._wait_handles(
                {"x": handle}, ["x"], agent.controller, {"x": "call_1"}, True
            )
            assert promotions is True
            assert results == {}
            assert agent._active_handles == {"x": handle}
            assert agent._direct_job_meta == {}
            assert agent._bg_controller_notify == {"x": notify}
            placeholder = agent.controller.conversation.get_messages()[-1]
            assert placeholder.tool_call_id == "call_1"
            assert placeholder.metadata == {
                "job_id": "x",
                "tool_result_phase": "final",
            }
            assert "running in background as job x" in placeholder.content
            release.set()
            await asyncio.wait_for(admitted.wait(), DEFAULT_TIMEOUT)
            queued = agent._event_inbox.drain_all()
            assert [(env.event.job_id, env.event.content) for env in queued] == (
                [("x", "finished")] if notify else []
            )
            assert agent._active_handles == {}
            assert agent._bg_controller_notify == {}
        finally:
            release.set()
            await task


# ── _on_backgroundify_complete ───────────────────────────────────


class TestOnBackgroundifyComplete:
    async def test_jobresult(self, agent):
        result = JobResult(job_id="x", output="ok", exit_code=0)
        await agent._on_backgroundify_complete("x", result)
        assert len(agent._event_inbox) == 1
        evt = agent._event_inbox.drain_all()[0].event
        assert evt.job_id == "x"
        assert evt.content == "ok"

    async def test_exception(self, agent):
        await agent._on_backgroundify_complete("x", RuntimeError("boom"))
        assert len(agent._event_inbox) == 1
        evt = agent._event_inbox.drain_all()[0].event
        assert evt.context["error"] == "boom"

    async def test_cancelled_exception(self, agent):
        # Regression test for B-at-1 (fixed): asyncio.CancelledError is a
        # BaseException (not Exception) since Python 3.8; the handler now
        # checks for it explicitly before the generic exception arm, so a
        # cancelled background task is reported as an interrupt.
        await agent._on_backgroundify_complete("x", asyncio.CancelledError())
        assert len(agent._event_inbox) == 1
        evt = agent._event_inbox.drain_all()[0].event
        assert evt.context.get("interrupted") is True
        assert evt.context.get("final_state") == "interrupted"
        assert evt.context.get("error") == "User manually interrupted this job."

    async def test_non_cancelled_exception_is_plain_error(self, agent):
        # The contrast case: a real exception (still a BaseException, but
        # NOT a CancelledError) is reported as a plain error — NOT marked
        # interrupted. This pins the boundary the B-at-1 fix introduced.
        await agent._on_backgroundify_complete("y", RuntimeError("boom"))
        assert len(agent._event_inbox) == 1
        evt = agent._event_inbox.drain_all()[0].event
        assert "boom" in evt.context.get("error", "")
        assert evt.context.get("interrupted") is not True

    async def test_subagent_result_with_metadata(self, agent):
        result = MagicMock()
        result.output = "ok"
        result.error = None
        result.exit_code = 0
        result.turns = 3
        result.duration = 1.5
        result.total_tokens = 100
        result.prompt_tokens = 60
        result.completion_tokens = 40
        result.cached_tokens = 20
        result.interrupted = False
        result.cancelled = False
        result.metadata = {"tools_used": ["bash"]}
        await agent._on_backgroundify_complete("agent_x", result)
        assert len(agent._event_inbox) == 1
        sa = agent._event_inbox.drain_all()[0].event.context["subagent_metadata"]
        assert sa["turns"] == 3
        assert sa["tools_used"] == ["bash"]


# ── _TurnResult dataclass ────────────────────────────────────────


class TestTurnResult:
    def test_default_factory_lists_independent(self):
        a = _TurnResult()
        b = _TurnResult()
        a.text_output.append("x")
        assert b.text_output == []


# ── _finalize_interrupted_direct_job ─────────────────────────────


class TestFinalizeInterruptedDirectJob:
    async def test_cancelled_error_is_not_reported_as_success(self, agent):
        job_id = "bash_preentry"
        agent._register_direct_job(
            job_id, kind="tool", name="bash", tool_call_id="call_preentry"
        )
        result = asyncio.CancelledError()
        agent._emit_direct_completion_activity(job_id, result)
        assert [call[0] for call in agent.output_router.activity_calls] == [
            "tool_error"
        ]
        agent._add_native_results_to_conversation(
            agent.controller, [job_id], {job_id: result}, {job_id: "call_preentry"}
        )
        assert "Interrupted" in agent.controller.conversation.get_messages()[-1].content
        assert "INTERRUPTED" in agent._format_text_results([job_id], {job_id: result})

    async def test_full_turn_finalizer_preserves_failure_after_cancel(self, agent):
        agent.controller.conversation.append(
            "assistant", "", tool_calls=[{"id": "call_fail"}]
        )
        agent._register_direct_job(
            "bash_fail", kind="tool", name="bash", tool_call_id="call_fail"
        )

        async def runner():
            return JobResult(job_id="bash_fail", error="real failure")

        task = asyncio.create_task(runner())
        agent._active_handles["bash_fail"] = BackgroundifyHandle(
            task=task, job_id="bash_fail"
        )
        await agent._finalize_interrupted_direct_job("bash_fail")
        message = agent.controller.conversation.get_messages()[-1]
        assert "real failure" in message.content
        assert "Interrupted" not in message.content
        activity = agent.output_router.activity_calls[-1]
        assert activity[0] == "tool_error"
        assert activity[2]["final_state"] == "error"

    @pytest.mark.parametrize("stream_failed", [False, True])
    async def test_full_interrupt_recovers_completed_uncollected_job(
        self, agent, stream_failed
    ):
        job_id = "bash_done"
        agent.controller.conversation.append(
            "assistant", "", tool_calls=[{"id": "call_done"}]
        )
        agent._register_direct_job(
            job_id, kind="tool", name="bash", tool_call_id="call_done"
        )

        async def runner():
            return JobResult(job_id=job_id, output="finished")

        task = asyncio.create_task(runner())
        agent._active_handles[job_id] = BackgroundifyHandle(task=task, job_id=job_id)
        await task
        if stream_failed:
            agent._release_direct_collectors(settle_uncollected=True)
        else:
            agent._interrupt_requested = True
            agent._interrupt_direct_job(job_id)
        await wait_until(lambda: job_id not in agent._direct_job_meta)
        assert agent.controller.conversation.get_messages()[-1].content == "finished"
        assert job_id not in agent._active_handles
        assert [call[0] for call in agent.output_router.activity_calls] == ["tool_done"]

    def test_interrupted_message_does_not_match_previous_turn_id(self, agent):
        agent.controller.conversation.append(
            "assistant",
            "",
            tool_calls=[
                {
                    "id": "shared",
                    "type": "function",
                    "function": {"name": "bash", "arguments": "{}"},
                }
            ],
        )
        agent.controller.conversation.append("tool", "old", tool_call_id="shared")
        agent.controller.conversation.append("user", "next")
        agent.controller.conversation.append(
            "assistant",
            "",
            tool_calls=[
                {
                    "id": "shared",
                    "type": "function",
                    "function": {"name": "bash", "arguments": "{}"},
                }
            ],
        )
        agent._register_direct_job(
            "bash_new", kind="tool", name="bash", tool_call_id="shared"
        )
        agent._append_interrupted_tool_message(
            "bash_new",
            agent._direct_job_meta["bash_new"],
            JobResult(job_id="bash_new", error="cancelled", cancelled=True),
        )
        assert agent.controller.conversation.get_messages()[-1].role == "tool"
        assert "Interrupted" in agent.controller.conversation.get_messages()[-1].content

    async def test_repeated_full_interrupt_finalizes_once(self, agent):
        job_id = "bash_twice"
        agent.controller.conversation.append(
            "assistant", "", tool_calls=[{"id": "call_twice"}]
        )
        agent._register_direct_job(
            job_id, kind="tool", name="bash", tool_call_id="call_twice"
        )
        release = asyncio.Event()

        async def runner():
            try:
                await asyncio.Event().wait()
            except asyncio.CancelledError:
                await release.wait()
                return JobResult(job_id=job_id, output="finished")

        task = asyncio.create_task(runner())
        agent._active_handles[job_id] = BackgroundifyHandle(task=task, job_id=job_id)
        await asyncio.sleep(0)
        agent._interrupt_requested = True
        agent._interrupt_direct_job(job_id)
        await asyncio.sleep(0)
        agent._interrupt_direct_job(job_id)
        await asyncio.sleep(0)
        release.set()
        await wait_until(lambda: job_id not in agent._direct_job_meta)
        await asyncio.sleep(0)
        assert len(agent.output_router.activity_calls) == 1
        assert (
            len(
                [
                    m
                    for m in agent.controller.conversation.get_messages()
                    if m.role == "tool"
                ]
            )
            == 1
        )

    @pytest.mark.parametrize("native", [True, False])
    async def test_interrupt_keeps_already_collected_results(self, agent, native):
        release = asyncio.Event()

        async def first():
            return JobResult(job_id="first", output="first result")

        async def second():
            await release.wait()

        tasks = {
            "first": asyncio.create_task(first()),
            "second": asyncio.create_task(second()),
        }
        handles = {
            job: BackgroundifyHandle(task=task, job_id=job)
            for job, task in tasks.items()
        }
        ids = {"first": "call_first", "second": "call_second"}
        if native:
            agent.controller.conversation.append(
                "assistant", "", tool_calls=[{"id": i} for i in ids.values()]
            )
        for job, handle in handles.items():
            agent._register_direct_job(
                job, kind="tool", name=job, tool_call_id=ids[job] if native else None
            )
            agent._active_handles[job] = handle
        collector = asyncio.create_task(
            agent._wait_handles(handles, list(handles), agent.controller, ids, native)
        )
        try:
            await wait_until(
                lambda: any(
                    call[0] == "tool_done"
                    for call in agent.output_router.activity_calls
                )
            )
            agent._interrupt_requested = True
            collector.cancel()
            agent._interrupt_direct_job("second")
            await asyncio.gather(collector, return_exceptions=True)
            if agent._interrupt_finalizers:
                await asyncio.wait(tuple(agent._interrupt_finalizers))
            tool_messages = [
                m
                for m in agent.controller.conversation.get_messages()
                if m.role == "tool"
            ]
            if native:
                assert [m.tool_call_id for m in tool_messages].count("call_first") == 1
                assert [m.tool_call_id for m in tool_messages].count("call_second") == 1
            else:
                assert tool_messages == []
                feedback = [
                    m
                    for m in agent.controller.conversation.get_messages()
                    if m.metadata.get("kind") == TOOL_FEEDBACK_KIND
                ]
                assert sum("first result" in m.content for m in feedback) == 1
                assert any(m.metadata.get("job_ids") == ["first"] for m in feedback)
        finally:
            release.set()
            await asyncio.gather(*tasks.values(), return_exceptions=True)

    async def test_stopped_agent_does_not_finalize_owned_interrupted_job(self, agent):
        job_id = "bash_stopped"
        agent.controller.conversation.append(
            "assistant", "", tool_calls=[{"id": "call_stop"}]
        )
        agent._register_direct_job(
            job_id, kind="tool", name="bash", tool_call_id="call_stop"
        )
        release = asyncio.Event()

        async def runner():
            await release.wait()
            return JobResult(job_id=job_id, output="late")

        task = asyncio.create_task(runner())
        agent._active_handles[job_id] = BackgroundifyHandle(task=task, job_id=job_id)
        finalizer = asyncio.create_task(agent._finalize_interrupted_direct_job(job_id))
        await asyncio.sleep(0)
        agent._running = False
        release.set()
        await finalizer
        assert any(
            call[0] == "tool_done" for call in agent.output_router.activity_calls
        )
        assert agent.controller.conversation.get_messages()[-1].content == "late"

    @pytest.mark.parametrize("legacy", [False, True])
    @pytest.mark.parametrize("child", ["running", "success", "cancelled"])
    async def test_cancelling_finalizer_does_not_settle_running_job(
        self, agent, legacy, child
    ):
        job_id = "bash_finalizer_cancelled"
        agent.controller.conversation.append(
            "assistant", "", tool_calls=[{"id": "call_live"}]
        )
        agent._register_direct_job(
            job_id, kind="tool", name="bash", tool_call_id="call_live"
        )
        release = asyncio.Event()

        async def runner():
            await release.wait()
            return JobResult(job_id=job_id, output="late")

        task = asyncio.create_task(runner())
        agent._active_handles[job_id] = BackgroundifyHandle(task=task, job_id=job_id)

        class LegacyTask(asyncio.Task):
            cancelling = None

        finalizer = (LegacyTask if legacy else asyncio.create_task)(
            agent._finalize_interrupted_direct_job(job_id)
        )
        agent._interrupt_finalizers.add(finalizer)
        finalizer.add_done_callback(agent._finish_interrupt_finalizer)
        try:
            await asyncio.sleep(0)
            if child == "success":
                release.set()
            elif child == "cancelled":
                task.cancel()
            finalizer.cancel()
            await asyncio.gather(finalizer, return_exceptions=True)
            await asyncio.sleep(0)
            assert agent._interrupt_finalizer_error
            assert not agent.output_router.activity_calls
            assert not any(
                m.role == "tool" for m in agent.controller.conversation.get_messages()
            )
            assert job_id in agent._direct_job_meta
            if child == "running":
                assert not task.done()
            elif child == "success":
                assert task.result().output == "late"
            else:
                assert task.cancelled()
        finally:
            release.set()
            await asyncio.gather(task, return_exceptions=True)

    async def test_interrupt_after_promotion_preserves_native_placeholder(self, agent):
        release = asyncio.Event()

        async def runner():
            await release.wait()
            return JobResult(job_id="direct", output="finished")

        task = asyncio.create_task(runner())
        handle = BackgroundifyHandle(task=task, job_id="direct")
        agent.controller.conversation.append(
            "assistant", "", tool_calls=[{"id": "call_direct"}]
        )
        agent._register_direct_job(
            "direct", kind="tool", name="work", tool_call_id="call_direct"
        )
        agent._active_handles["direct"] = handle
        collector = asyncio.create_task(
            agent._wait_handles(
                {"direct": handle},
                ["direct"],
                agent.controller,
                {"direct": "call_direct"},
                True,
            )
        )
        try:
            await asyncio.sleep(0)
            assert handle.promote()
            agent._interrupt_requested = True
            collector.cancel()
            agent._interrupt_direct_job("direct")
            await asyncio.gather(collector, return_exceptions=True)
            replies = [
                m
                for m in agent.controller.conversation.get_messages()
                if m.role == "tool" and m.tool_call_id == "call_direct"
            ]
            assert len(replies) == 1
            assert "background" in replies[0].content.lower()
        finally:
            release.set()
            await asyncio.gather(task, return_exceptions=True)

    async def test_cancel_handles_does_not_interrupt_existing_cleanup(self, agent):
        started, cleanup, release = asyncio.Event(), asyncio.Event(), asyncio.Event()

        async def runner():
            started.set()
            try:
                await asyncio.Event().wait()
            except asyncio.CancelledError:
                cleanup.set()
                await release.wait()
                return "finished"

        task = asyncio.create_task(runner())
        handle = BackgroundifyHandle(task=task, job_id="direct")
        try:
            await started.wait()
            task.cancel()
            await cleanup.wait()
            agent._cancel_handles({"direct": handle})
            release.set()
            assert await task == "finished"
        finally:
            release.set()
            await asyncio.gather(task, return_exceptions=True)

    @pytest.mark.parametrize("child", ["success", "error", "cancelled"])
    @pytest.mark.parametrize("slot", ["stale", "paired", "open"])
    async def test_finalizer_writes_only_its_own_open_slot(self, agent, child, slot):
        conv = agent.controller.conversation
        calls = [{"id": "id"}]
        conv.append("assistant", "", tool_calls=calls)
        agent._register_direct_job("job", kind="tool", name="work", tool_call_id="id")
        if slot == "stale":
            conv.append("user", "new request")
            conv.append("assistant", "", tool_calls=calls)
        if slot == "paired":
            conv.append("tool", "original", tool_call_id="id")

        async def work():
            if child == "error":
                raise ValueError("error outcome")
            if child == "cancelled":
                raise asyncio.CancelledError
            return JobResult(job_id="job", output="success outcome")

        task = asyncio.create_task(work())
        agent._active_handles["job"] = BackgroundifyHandle(task, "job")
        await agent._finalize_interrupted_direct_job("job")
        replies = [m for m in conv.get_messages() if m.role == "tool"]
        if slot == "open":
            assert len(replies) == 1
            assert (
                "Interrupted" if child == "cancelled" else child + " outcome"
            ) in replies[0].content
            assert replies[0].metadata == {
                "job_id": "job",
                "tool_result_phase": "final",
            }
        else:
            assert [m.content for m in replies] == (
                ["original"] if slot == "paired" else []
            )
        assert len(agent.output_router.activity_calls) == 1

    async def test_no_handle_returns(self, agent):
        # Not registered → returns silently.
        await agent._finalize_interrupted_direct_job("ghost")

    async def test_tool_finalisation(self, agent):
        agent._register_direct_job("bash_x", kind="tool", name="bash")

        async def runner():
            await asyncio.sleep(0.5)
            return JobResult(job_id="bash_x", output="late")

        task = asyncio.create_task(runner())
        h = BackgroundifyHandle(job_id="bash_x", task=task)
        agent._active_handles["bash_x"] = h
        task.cancel()
        try:
            await asyncio.wait_for(task, timeout=0.2)
        except (asyncio.CancelledError, Exception):
            pass
        await agent._finalize_interrupted_direct_job("bash_x")
        # Activity emitted.
        kinds = [c[0] for c in agent.output_router.activity_calls]
        assert "tool_error" in kinds

    async def test_subagent_finalisation_falls_back_to_manager_result(self, agent):
        agent._register_direct_job("agent_x", kind="subagent", name="explore")
        sa_result = MagicMock()
        sa_result.output = ""
        sa_result.error = "stopped"
        sa_result.turns = 0
        sa_result.duration = 0
        sa_result.total_tokens = 0
        sa_result.prompt_tokens = 0
        sa_result.completion_tokens = 0
        sa_result.cached_tokens = 0
        sa_result.metadata = {}
        agent.subagent_manager._results["agent_x"] = sa_result

        async def runner():
            raise asyncio.CancelledError()

        task = asyncio.create_task(runner())
        h = BackgroundifyHandle(job_id="agent_x", task=task)
        agent._active_handles["agent_x"] = h
        try:
            await task
        except (asyncio.CancelledError, Exception):
            pass
        await agent._finalize_interrupted_direct_job("agent_x")
        kinds = [c[0] for c in agent.output_router.activity_calls]
        assert "subagent_error" in kinds

    async def test_appends_role_tool_message_so_llm_apis_dont_400(self, agent):
        # Bug 2 regression: when ``agent.interrupt()`` cancels the
        # controller task mid-tool, the controller loop dies BEFORE
        # ``_add_native_results_to_conversation`` runs. Without a
        # synthesised ``role=tool`` message paired to the assistant
        # turn's ``tool_calls``, the next LLM request ships orphan
        # tool_calls and most providers (OpenAI / Anthropic-compat)
        # 400 the call. ``_finalize_interrupted_direct_job`` MUST
        # therefore append the matching tool message itself.
        agent.controller.conversation.append(
            "assistant",
            "",
            tool_calls=[
                {
                    "id": "call_user_42",
                    "type": "function",
                    "function": {"name": "ask_user", "arguments": "{}"},
                }
            ],
        )
        agent._register_direct_job(
            "ask_user_42", kind="tool", name="ask_user", tool_call_id="call_user_42"
        )

        async def runner():
            raise asyncio.CancelledError()

        task = asyncio.create_task(runner())
        h = BackgroundifyHandle(job_id="ask_user_42", task=task)
        agent._active_handles["ask_user_42"] = h
        try:
            await task
        except (asyncio.CancelledError, Exception):
            pass
        await agent._finalize_interrupted_direct_job("ask_user_42")

        msgs = agent.controller.conversation.get_messages()
        tool_msg = next(
            (m for m in msgs if getattr(m, "role", None) == "tool"),
            None,
        )
        assert tool_msg is not None, "interrupt path must emit a paired tool message"
        assert tool_msg.tool_call_id == "call_user_42"
        # Content must mention the interruption so the LLM understands.
        assert (
            "Interrupted" in tool_msg.content or "interrupt" in tool_msg.content.lower()
        )

    async def test_synthetic_tool_message_is_idempotent(self, agent):
        # Defensive: if the controller loop happened to append the
        # tool message before the interrupt-finalize task ran, we
        # must NOT append a duplicate (the next LLM call would have
        # two tool messages for one tool_call id, which most providers
        # also reject).
        agent.controller.conversation.append(
            "assistant",
            "",
            tool_calls=[
                {
                    "id": "call_double",
                    "type": "function",
                    "function": {"name": "bash", "arguments": "{}"},
                }
            ],
        )
        agent.controller.conversation.append(
            "tool",
            "already-here",
            tool_call_id="call_double",
            name="bash",
        )
        agent._register_direct_job(
            "bash_double", kind="tool", name="bash", tool_call_id="call_double"
        )

        async def runner():
            raise asyncio.CancelledError()

        task = asyncio.create_task(runner())
        h = BackgroundifyHandle(job_id="bash_double", task=task)
        agent._active_handles["bash_double"] = h
        try:
            await task
        except (asyncio.CancelledError, Exception):
            pass
        await agent._finalize_interrupted_direct_job("bash_double")

        msgs = agent.controller.conversation.get_messages()
        tool_msgs = [m for m in msgs if getattr(m, "role", None) == "tool"]
        assert len(tool_msgs) == 1
        assert tool_msgs[0].content == "already-here"


# ── _on_backgroundify_complete subagent metadata ─────────────────


class TestOnBackgroundifyCompleteEdges:
    async def test_subagent_metadata_attached_to_event(self, agent):
        result = MagicMock()
        result.output = "ok"
        result.error = None
        result.exit_code = 0
        result.turns = 2
        result.duration = 0.7
        result.total_tokens = 50
        result.prompt_tokens = 30
        result.completion_tokens = 20
        result.cached_tokens = 5
        result.interrupted = False
        result.cancelled = False
        result.metadata = {"tools_used": ["read"]}
        await agent._on_backgroundify_complete("agent_x", result)
        captured = [env.event for env in agent._event_inbox.drain_all()]
        assert len(captured) == 1
        evt = captured[0]
        assert "subagent_metadata" in evt.context
        sa = evt.context["subagent_metadata"]
        assert sa["turns"] == 2
        assert sa["tools_used"] == ["read"]

    async def test_jobresult_interrupted_flag(self, agent):
        result = JobResult(job_id="x", output="", error="boom")
        object.__setattr__(result, "interrupted", True)
        await agent._on_backgroundify_complete("x", result)
        captured = [env.event for env in agent._event_inbox.drain_all()]
        assert len(captured) == 1
        assert captured[0].context.get("interrupted") is True
        assert captured[0].context.get("final_state") == "interrupted"

    async def test_jobresult_cancelled_flag(self, agent):
        result = JobResult(job_id="x", output="ok")
        object.__setattr__(result, "cancelled", True)
        await agent._on_backgroundify_complete("x", result)
        captured = [env.event for env in agent._event_inbox.drain_all()]
        assert len(captured) == 1
        assert captured[0].context.get("cancelled") is True

    async def test_truthy_non_object_result(self, agent):
        await agent._on_backgroundify_complete("x", "plain string")
        await asyncio.sleep(0.01)

    async def test_falsy_result(self, agent):
        await agent._on_backgroundify_complete("x", None)
        await asyncio.sleep(0.01)


# ── exception-typed handles via JobResult-with-error path ─────────


class TestEmitDirectCompletionSubagentError:
    def test_subagent_error_metadata_includes_existing_result(self, agent):
        agent._register_direct_job("agent_x", kind="subagent", name="explore")
        existing = MagicMock()
        existing.turns = 5
        existing.duration = 3.0
        existing.total_tokens = 100
        existing.prompt_tokens = 60
        existing.completion_tokens = 40
        existing.cached_tokens = 10
        existing.metadata = {"tools_used": ["bash"]}
        agent.subagent_manager._results["agent_x"] = existing
        # Result is a plain exception.
        agent._emit_direct_completion_activity("agent_x", RuntimeError("oops"))
        meta = next(
            c[2] for c in agent.output_router.activity_calls if c[0] == "subagent_error"
        )
        assert meta["turns"] == 5
        assert meta["tools_used"] == ["bash"]


# ── _start_tool_async ────────────────────────────────────────────


class TestStartToolAsync:
    async def test_basic_start(self, agent):
        # Wire a real executor + tool.
        from kohakuterrarium.core.jobs.executor import Executor
        from kohakuterrarium.modules.tool.base import (
            BaseTool,
            ExecutionMode,
            ToolResult,
        )

        class _Echo(BaseTool):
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
                return ToolResult(output=str(args.get("msg", "")))

        agent.executor = Executor()
        agent.executor.register_tool(_Echo())
        evt = ToolCallEvent(name="echo", args={"msg": "hi"}, raw="")
        job_id, task, is_direct = await agent._start_tool_async(evt)
        assert job_id.startswith("echo_")
        assert is_direct is True
        await task

    async def test_unknown_tool_returns_error_job(self, agent):
        from kohakuterrarium.core.jobs.executor import Executor

        agent.executor = Executor()
        evt = ToolCallEvent(name="ghost", args={}, raw="")
        job_id, task, is_direct = await agent._start_tool_async(evt)
        assert job_id.startswith("ghost_")
        assert is_direct is True
        result = await task
        assert result.error

    async def test_start_tool_fallback_when_executor_task_missing(self, agent):
        """When ``executor.get_task`` returns None right after submit,
        the helper wraps a synthetic coro that yields the cached
        result."""
        from kohakuterrarium.core.jobs.executor import Executor
        from kohakuterrarium.modules.tool.base import (
            BaseTool,
            ExecutionMode,
            ToolResult,
        )

        class _Echo(BaseTool):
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
                return ToolResult(output="ok")

        ex = Executor()
        ex.register_tool(_Echo())
        ex.job_store.store_result(JobResult(job_id="pre", output="cached"))

        # Stub submit_from_event to return our pre-cached job id, with
        # no Task entry in ``_tasks`` — exercising the synthetic-task path.

        async def _fake_submit(event, is_direct=False):
            return "pre"

        ex.submit_from_event = _fake_submit
        agent.executor = ex
        evt = ToolCallEvent(name="echo", args={}, raw="")
        job_id, task, is_direct = await agent._start_tool_async(evt)
        result = await task
        assert result.output == "cached"


# ── _handle_promotion plugin notify ──────────────────────────────


class TestHandlePromotionPlugins:
    async def test_plugin_notify_fires(self, agent):
        promoted = []

        class _Recorder(BasePlugin):
            name = "recorder"

            async def on_task_promoted(self, job_id, tool_name):
                promoted.append((job_id, tool_name))

        manager = PluginManager()
        manager.register(_Recorder())
        agent.plugins = manager
        agent._register_direct_job("bash_x", kind="tool", name="bash")
        agent._handle_promotion("bash_x", agent.controller, {}, False)
        await wait_until(lambda: promoted, what="on_task_promoted")
        assert promoted == [("bash_x", "bash")]

    def test_no_plugins_no_op(self, agent):
        # ``plugins`` attribute missing means the notify branch is skipped.
        agent._register_direct_job("bash_x", kind="tool", name="bash")
        agent._handle_promotion("bash_x", agent.controller, {}, False)


# ── _emit_direct_completion_activity edge cases ──────────────────


class TestEmitDirectCompletionRecordTermination:
    def test_termination_checker_records_tool_result(self, agent):
        from kohakuterrarium.core.termination import (
            TerminationChecker,
            TerminationConfig,
        )

        agent._termination_checker = TerminationChecker(TerminationConfig(max_turns=10))
        agent._register_direct_job("bash_x", kind="tool", name="bash")
        result = JobResult(job_id="bash_x", output="ok", exit_code=0)
        agent._emit_direct_completion_activity("bash_x", result)
        # Checker has the result recorded.
        assert agent._termination_checker._recent_tool_results

    def test_checker_record_failure_swallowed(self, agent):
        class _BadChecker:
            def record_tool_result(self, r):
                raise RuntimeError("boom")

        agent._termination_checker = _BadChecker()
        agent._register_direct_job("bash_x", kind="tool", name="bash")
        result = JobResult(job_id="bash_x", output="ok", exit_code=0)
        # Must not raise — exception swallowed.
        agent._emit_direct_completion_activity("bash_x", result)


# ── _format_text_results result with cancelled flag ──────────────


class TestFormatTextCancelled:
    def test_cancelled_jobresult_state(self, agent):
        result = JobResult(job_id="x", error="stopped", output="")
        object.__setattr__(result, "cancelled", True)
        out = agent._format_text_results(["x"], {"x": result})
        assert "CANCELLED" in out


class TestAddNativeResultsCancelled:
    def test_cancelled_jobresult_prefix(self, agent):
        result = JobResult(job_id="bash_x", error="stopped", output="")
        object.__setattr__(result, "cancelled", True)
        agent._add_native_results_to_conversation(
            agent.controller,
            ["bash_x"],
            {"bash_x": result},
            {"bash_x": "call_1"},
        )
        last = agent.controller.conversation.get_messages()[-1]
        assert "Cancelled" in last.content

    def test_error_with_output_appends_both(self, agent):
        """When result has both error AND output, content includes
        the output appended after the error (line 523)."""
        result = JobResult(
            job_id="bash_x", error="something went wrong", output="partial output"
        )
        agent._add_native_results_to_conversation(
            agent.controller,
            ["bash_x"],
            {"bash_x": result},
            {"bash_x": "call_1"},
        )
        last = agent.controller.conversation.get_messages()[-1]
        assert "something went wrong" in last.content
        assert "partial output" in last.content

    def test_none_result_appends_empty(self, agent):
        """A None result yields an empty tool message (line 528)."""
        agent._add_native_results_to_conversation(
            agent.controller,
            ["bash_x"],
            {"bash_x": None},
            {"bash_x": "call_1"},
        )
        last = agent.controller.conversation.get_messages()[-1]
        assert last.content == ""


class TestWaitHandlesTaskException:
    async def test_task_raises_exception(self, agent, monkeypatch):
        """When ``future.result()`` raises an exception, _wait_handles
        captures it (lines 118-119). We force this by creating a handle
        whose wait() raises.
        """

        # Build a handle whose wait coroutine raises.
        class _FailHandle:
            def __init__(self):
                self.task = MagicMock()

            async def wait(self):
                raise RuntimeError("from wait")

        agent._register_direct_job("x", kind="tool", name="t")
        h = _FailHandle()
        results, _ = await agent._wait_handles(
            {"x": h}, ["x"], agent.controller, {}, False
        )
        # The exception was caught and stored.
        assert isinstance(results["x"], Exception)


class TestOnBackgroundifyCompleteEventContextInit:
    async def test_event_context_initialized_when_none(self, agent):
        """A result with sub-agent metadata but event.context=None triggers
        the ``event.context = {}`` initialization (line 323)."""
        # Build a SubAgent-like result with turns.
        from unittest.mock import MagicMock

        result = MagicMock()
        result.output = "ok"
        result.error = None
        result.exit_code = 0
        result.turns = 1
        result.duration = 0.5
        result.total_tokens = 10
        result.prompt_tokens = 6
        result.completion_tokens = 4
        result.cached_tokens = 0
        result.interrupted = False
        result.cancelled = False
        result.metadata = {"tools_used": []}

        # Patch create_tool_complete_event to return an event with
        # context=None so line 323 fires.
        from kohakuterrarium.core.agent.tools import dispatch as at
        from kohakuterrarium.core.events import TriggerEvent, EventType

        def make_evt(**kwargs):
            return TriggerEvent(
                type=EventType.TOOL_COMPLETE,
                content=kwargs.get("content", ""),
                job_id=kwargs.get("job_id", ""),
                context=None,
            )

        # Replace within agent_tools module.
        original = at.create_tool_complete_event
        at.create_tool_complete_event = make_evt
        try:
            await agent._on_backgroundify_complete("agent_x", result)
            await asyncio.sleep(0.01)
        finally:
            at.create_tool_complete_event = original
        captured = [env.event for env in agent._event_inbox.drain_all()]
        assert len(captured) == 1
        assert "subagent_metadata" in captured[0].context


class TestEmitDirectCompletionSubagentErrorMetadata:
    def test_subagent_error_with_result_having_error_attribute(self, agent):
        """Lines 426-432: subagent-mode metadata fill when result.error
        is set (not a raw exception)."""
        agent._register_direct_job("agent_x", kind="subagent", name="explore")
        from unittest.mock import MagicMock

        result = MagicMock()
        result.error = "subagent failed"
        result.output = "partial"
        result.turns = 2
        result.duration = 1.0
        result.total_tokens = 50
        result.prompt_tokens = 30
        result.completion_tokens = 20
        result.cached_tokens = 5
        result.interrupted = False
        result.cancelled = False
        result.metadata = {"tools_used": ["bash"]}
        result.get_text_output = lambda: "partial"
        agent._emit_direct_completion_activity("agent_x", result)
        # subagent_error emitted with full metadata.
        kinds = [c[0] for c in agent.output_router.activity_calls]
        assert "subagent_error" in kinds
        meta = next(
            c[2] for c in agent.output_router.activity_calls if c[0] == "subagent_error"
        )
        assert meta["turns"] == 2
        assert meta["tools_used"] == ["bash"]


class TestPR3PromotionInterrupt:
    async def test_interrupt_keeps_promoted_slot_closed(self, agent):
        """Interrupting the turn after a promotion leaves the closed slot
        closed: the promoted job keeps running and its result later
        arrives via _on_bg_complete, unpaired."""
        agent.controller.conversation.append(
            "assistant", "", tool_calls=[{"id": "call_1"}]
        )
        agent._register_direct_job(
            "bash_x", kind="tool", name="bash", tool_call_id="call_1"
        )
        agent._handle_promotion(
            "bash_x",
            agent.controller,
            tool_call_ids={"bash_x": "call_1"},
            native_mode=True,
        )
        assert agent.controller.conversation.unanswered_tool_call("call_1") is None

        # Interrupt: non-promoted handles get cancelled, promoted survive.
        release = asyncio.Event()

        async def finish():
            await release.wait()
            return JobResult(job_id="bash_x", output="late result")

        task = asyncio.create_task(finish())
        handle = BackgroundifyHandle(task, job_id="bash_x")
        assert handle.promote()
        agent._active_handles["bash_x"] = handle
        agent._cancel_handles({"bash_x": handle})
        assert not task.cancelled(), "promoted job must survive the interrupt"

        # The late completion goes through the bg path, unpaired.
        release.set()
        result = await task
        assert (
            agent.controller.conversation.owes_tool_response("call_1", None) is False
            or agent.controller.conversation.unanswered_tool_call("call_1") is None
        )
        assert result.output == "late result"
