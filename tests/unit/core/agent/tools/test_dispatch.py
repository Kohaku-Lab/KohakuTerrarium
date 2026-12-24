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
from kohakuterrarium.core.agent.tools.dispatch import AgentToolsMixin
from kohakuterrarium.core.agent.turn.call_ends import AgentCallEndsMixin
from kohakuterrarium.core.jobs.backgroundify import BackgroundifyHandle
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.core.conversation.conversation import Conversation
from kohakuterrarium.core.event_inbox import EventEnvelope, EventInbox
from kohakuterrarium.core.events import create_user_input_event
from kohakuterrarium.core.jobs.job import JobResult
from kohakuterrarium.llm.message import ImagePart
from kohakuterrarium.modules.subagent.result import SubAgentResult
from tests.helpers.waiting import DEFAULT_TIMEOUT, wait_until
from kohakuterrarium.parsing import ToolCallEvent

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


class TestInterruptDirectJob:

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


# ── _emit_direct_completion_activity ─────────────────────────────


class TestEmitDirectCompletion:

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


# ── _add_native_results_to_conversation ──────────────────────────


class TestAddNativeResults:
    @pytest.mark.parametrize(
        "result, words",
        [
            (dict(output="hello", exit_code=0), ["hello"]),
            (dict(error="boom", output="partial"), ["Error", "boom", "partial"]),
            (RuntimeError("crash"), ["Error", "crash"]),
            (SubAgentResult(error="stopped", interrupted=True), ["Interrupted"]),
            (dict(error="stopped", cancelled=True), ["Cancelled"]),
        ],
    )
    def test_a_result_answers_its_call(self, agent, result, words):
        if isinstance(result, dict):
            result = JobResult(job_id="bash_x", **result)
        agent._add_native_results_to_conversation(
            agent.controller, ["bash_x"], {"bash_x": result}, {"bash_x": "call_1"}
        )
        last = agent.controller.conversation.get_messages()[-1]
        assert (last.role, last.tool_call_id) == ("tool", "call_1")
        assert all(word in last.content for word in words)


# ── _format_text_results ─────────────────────────────────────────


class TestFormatTextResults:
    @pytest.mark.parametrize(
        "result, words",
        [
            (dict(output="hello", exit_code=0), ["bash_x", "OK", "hello"]),
            (dict(output="bad", exit_code=2), ["exit=2", "bad"]),
            (dict(error="boom"), ["ERROR", "boom"]),
            (RuntimeError("oops"), ["FAILED", "oops"]),
            (SubAgentResult(error="stopped", interrupted=True), ["INTERRUPTED"]),
            (dict(error="stopped", cancelled=True), ["CANCELLED"]),
        ],
    )
    def test_a_result_as_text(self, agent, result, words):
        if isinstance(result, dict):
            result = JobResult(job_id="bash_x", **result)
        out = agent._format_text_results(["bash_x"], {"bash_x": result})
        assert all(word in out for word in words)


class TestHandlePromotion:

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


class TestOnBackgroundifyCompleteEdges:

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


class TestStartToolAsync:

    async def test_unknown_tool_returns_error_job(self, agent):
        from kohakuterrarium.core.jobs.executor import Executor

        agent.executor = Executor()
        evt = ToolCallEvent(name="ghost", args={}, raw="")
        job_id, task, is_direct = await agent._start_tool_async(evt)
        assert job_id.startswith("ghost_")
        assert is_direct is True
        result = await task
        assert result.error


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
