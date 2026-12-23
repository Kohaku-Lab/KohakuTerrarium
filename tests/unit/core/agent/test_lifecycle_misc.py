"""Unit tests for small lifecycle / compat helper modules:
:mod:`agent_lifecycle`, :mod:`agent_budget_recovery`, :mod:`agent_compact`.
"""

import asyncio
import time
import types
from contextlib import closing
from unittest.mock import AsyncMock, MagicMock

import pytest

from kohakuterrarium.core.agent.turn.budget_recovery import (
    _message_to_conversation_json,
    _metadata_for_messages,
    sync_emergency_drop_conversation,
)
from kohakuterrarium.core.agent.history.compact import (
    AgentCompactMixin,
    restore_compact_state_from_session,
)
from kohakuterrarium.errors import (
    ConflictError,
    ConversationSealedError,
    InvalidRequestError,
    ShutdownIncompleteError,
)
from kohakuterrarium.core.agent.lifecycle import AgentLifecycleMixin
from kohakuterrarium.core.agent.tools.dispatch import AgentToolsMixin
from kohakuterrarium.core.agent.turn.interrupt import AgentInterruptMixin
from kohakuterrarium.core.jobs.job import JobState, JobStatus, JobStore, JobType
from kohakuterrarium.core.conversation.conversation import (
    Conversation,
    ConversationConfig,
)
from kohakuterrarium.core.conversation.pinned import PinnedContext
from kohakuterrarium.modules.output.router.router import OutputRouter
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.testing.output import OutputRecorder

# ── agent_lifecycle.AgentLifecycleMixin ──────────────────────────


class _Stopper:
    def __init__(self, fail=False):
        self.stopped = 0
        self.cancelled = 0
        self.fail = fail

    async def stop(self):
        self.stopped += 1

    async def cancel(self):
        self.cancelled += 1

    async def cancel_all(self):
        self.cancelled += 1

    async def stop_all(self):
        self.stopped += 1


def _build_lifecycle_agent(*, has_mcp=False, has_compact=True, compact_llm=None):
    """Build a duck-typed agent that satisfies the lifecycle mixin's surface."""

    class _Agent(AgentLifecycleMixin):
        pass

    a = _Agent()
    a.plugins = AsyncMock()
    a.plugins.notify = AsyncMock()
    a.plugins.unload_all = AsyncMock()
    a.compact_manager = (
        types.SimpleNamespace(
            cancel=AsyncMock(),
            _llm=compact_llm,
        )
        if has_compact
        else None
    )
    a.llm = AsyncMock()
    a.llm.close = AsyncMock()
    a.output_router = types.SimpleNamespace(stop=AsyncMock())
    a.subagent_manager = types.SimpleNamespace(cancel_all=AsyncMock())
    a.trigger_manager = types.SimpleNamespace(stop_all=AsyncMock())
    a.input = types.SimpleNamespace(stop=AsyncMock())
    a.config = types.SimpleNamespace(name="alice")
    a._running = True
    a._shutdown_event = asyncio.Event()
    a.executor = types.SimpleNamespace(_tasks={})
    if has_mcp:
        a._mcp_manager = types.SimpleNamespace(shutdown=AsyncMock())
    return a


class TestAgentLifecycle:
    @pytest.mark.parametrize("legacy", [False, True])
    async def test_stop_joins_processing_cleanup_after_interrupt(self, legacy):
        agent = _build_lifecycle_agent()
        agent.controller = types.SimpleNamespace(_interrupted=False)
        agent._active_handles = {}
        agent._interrupt_requested = False
        agent._interrupt_fence_wakeup = asyncio.Event()
        started, cleaning, release = asyncio.Event(), asyncio.Event(), asyncio.Event()
        outcomes = []

        class CountingTask(asyncio.Task):
            cancelling = None if legacy else getattr(asyncio.Task, "cancelling", None)
            requests = 0

            def cancel(self, *args, **kwargs):
                self.requests += 1
                return super().cancel(*args, **kwargs)

        async def processing():
            started.set()
            try:
                await asyncio.Future()
            except asyncio.CancelledError:
                cleaning.set()
                await release.wait()
                outcomes.append("settled")

        task = CountingTask(processing())
        agent._processing_task = task
        stop = None
        try:
            await started.wait()
            AgentInterruptMixin._interrupt_active_turn(agent)
            await cleaning.wait()
            AgentInterruptMixin._interrupt_active_turn(agent)
            stop = asyncio.create_task(agent.stop())
            await agent._shutdown_event.wait()
            assert task.requests == 1
            assert not stop.done()
            release.set()
            await asyncio.wait_for(stop, 2)
            assert outcomes == ["settled"]
            assert task.requests == 1
        finally:
            release.set()
            await asyncio.gather(
                task, *([stop] if stop else []), return_exceptions=True
            )

    async def test_full_stop_cascade(self):
        a = _build_lifecycle_agent()
        await a.stop()
        assert a._running is False
        assert a._shutdown_event.is_set()
        # Every dependency stopped.
        a.plugins.notify.assert_awaited_once_with("on_agent_stop")
        a.plugins.unload_all.assert_awaited_once()
        a.subagent_manager.cancel_all.assert_awaited()
        a.trigger_manager.stop_all.assert_awaited()
        a.input.stop.assert_awaited()
        a.compact_manager.cancel.assert_awaited()
        a.output_router.stop.assert_awaited()
        a.llm.close.assert_awaited()

    async def test_mcp_manager_shut_down_when_present(self):
        a = _build_lifecycle_agent(has_mcp=True)
        await a.stop()
        assert a._mcp_manager.shutdown.await_count == 1

    async def test_compact_llm_closed_when_distinct(self):
        compact_llm = AsyncMock()
        compact_llm.close = AsyncMock()
        a = _build_lifecycle_agent(compact_llm=compact_llm)
        await a.stop()
        assert compact_llm.close.await_count == 1
        assert a.llm.close.await_count == 1

    async def test_compact_llm_same_as_main_not_double_closed(self):
        a = _build_lifecycle_agent()
        # Same instance as main → not closed twice.
        a.compact_manager._llm = a.llm
        await a.stop()
        # llm.close was awaited exactly once (from the final llm.close call).
        assert a.llm.close.await_count == 1

    async def test_no_plugins_safe(self):
        a = _build_lifecycle_agent()
        a.plugins = None
        # Should not raise.
        await a.stop()

    async def test_no_compact_manager_safe(self):
        a = _build_lifecycle_agent(has_compact=False)
        await a.stop()
        assert a._running is False
        assert a.llm.close.await_count == 1

    async def test_stop_does_not_cancel_existing_direct_finalizer_twice(self):
        a = _build_lifecycle_agent()
        gate = asyncio.Event()

        async def finalizer():
            await gate.wait()

        task = asyncio.create_task(finalizer())
        a._interrupt_finalizers = {task}
        a._direct_job_meta = {"job": {}}
        await a._cancel_executor_tasks()
        assert not task.cancelled()
        gate.set()
        await task

    def test_stop_hands_direct_jobs_to_settlement_owner(self):
        a = _build_lifecycle_agent()
        a._direct_job_meta = {"direct": {"kind": "tool"}}
        a._active_handles = {"direct": types.SimpleNamespace(promoted=False)}
        a._start_interrupt_finalizer = MagicMock()

        a.executor.get_running_jobs = MagicMock(
            return_value=[types.SimpleNamespace(job_id="direct", job_type="tool")]
        )
        a._finalize_inflight_jobs_for_stop()

        a._start_interrupt_finalizer.assert_called_once_with("direct")

    @pytest.mark.parametrize("failure", ["finalizer failed", "finalizer cancelled"])
    async def test_settlement_failure_still_closes_resources(self, failure):
        a = _build_lifecycle_agent()
        a._interrupt_finalizer_error = failure
        for _ in range(2):
            with pytest.raises(RuntimeError, match=failure):
                await a.stop()
        assert a._interrupt_finalizer_error == failure
        assert not a._running
        for cleanup in (
            a.trigger_manager.stop_all,
            a.input.stop,
            a.compact_manager.cancel,
            a.output_router.stop,
            a.llm.close,
        ):
            assert cleanup.await_count >= 1

    @pytest.mark.parametrize("job_type", [JobType.TOOL, JobType.SUBAGENT])
    @pytest.mark.parametrize("retained_meta", [False, True])
    def test_stop_emits_promoted_terminal(self, job_type, retained_meta):
        a = _build_lifecycle_agent()
        store = JobStore()
        status = JobStatus("promoted", job_type, "worker", state=JobState.RUNNING)
        store.register(status)
        a.output_router.notify_activity = MagicMock()
        manager = a.executor if job_type == JobType.TOOL else a.subagent_manager
        manager.job_store = store
        manager.get_running_jobs = lambda: [status] if status.is_running else []
        a._active_handles = {"promoted": types.SimpleNamespace(promoted=True)}
        conversation = Conversation()
        conversation.append(
            "assistant",
            "",
            tool_calls=[
                {
                    "id": "native_promoted",
                    "type": "function",
                    "function": {"name": "worker", "arguments": "{}"},
                }
            ],
        )
        conversation.append("tool", "pending", tool_call_id="native_promoted")
        a.controller = types.SimpleNamespace(conversation=conversation)
        a._direct_job_meta = (
            {
                "promoted": {
                    "background": True,
                    "interruptible": False,
                    "tool_call_id": "native_promoted",
                }
            }
            if retained_meta
            else {}
        )
        a._start_interrupt_finalizer = MagicMock()
        a._finalize_inflight_jobs_for_stop()
        a._finalize_inflight_jobs_for_stop()
        a._start_interrupt_finalizer.assert_not_called()
        a.output_router.notify_activity.assert_called_once()
        call = a.output_router.notify_activity.call_args
        assert call.args[0] == (
            "tool_error" if job_type == JobType.TOOL else "subagent_error"
        )
        assert call.kwargs["metadata"]["final_state"] == "interrupted"
        assert status.state == JobState.CANCELLED
        assert [m.content for m in conversation.get_messages() if m.role == "tool"] == [
            "pending"
        ]

    @pytest.mark.parametrize("first", ["collector", "stop"])
    @pytest.mark.parametrize(
        "slot", ["unannounced", "open", "pending", "final", "closed", "stale_owner"]
    )
    def test_promotion_and_stop_share_current_response_slot(self, first, slot):
        a = _build_lifecycle_agent()
        a.plugins = None
        a.output_router.notify_activity = MagicMock()
        store = a.executor.job_store = JobStore()
        a.executor.background_note = lambda job_id: ""
        status = JobStatus("job", JobType.TOOL, "work", state=JobState.RUNNING)
        store.register(status)
        a.executor.get_running_jobs = lambda: [status] if status.is_running else []
        a._active_handles = {"job": types.SimpleNamespace(promoted=True)}
        a._direct_job_meta = {}
        conv = Conversation()
        a.controller = types.SimpleNamespace(conversation=conv)
        calls = [
            {
                "id": "id",
                "type": "function",
                "function": {"name": "work", "arguments": "{}"},
            }
        ]
        conv.append("assistant", "", tool_calls=calls)
        if slot == "stale_owner":
            AgentToolsMixin._register_direct_job(
                a, "job", kind="tool", name="work", tool_call_id="id"
            )
        conv.append("tool", "previous occurrence", tool_call_id="id")
        conv.append("user", "next")
        if slot != "unannounced":
            conv.append("assistant", "", tool_calls=calls)
        if slot != "stale_owner":
            AgentToolsMixin._register_direct_job(
                a, "job", kind="tool", name="work", tool_call_id="id"
            )
        if slot in ("pending", "final"):
            conv.append("tool", slot, tool_call_id="id")
        if slot == "closed":
            conv.append("assistant", "new round")

        def collect():
            AgentToolsMixin._handle_promotion(
                a, "job", a.controller, {"job": "id"}, True
            )

        if first == "collector":
            collect()
            a._finalize_inflight_jobs_for_stop()
        else:
            a._finalize_inflight_jobs_for_stop()
            collect()
        replies = [m.content for m in conv.get_messages() if m.role == "tool"]
        expected = ["previous occurrence"]
        if slot in ("pending", "final"):
            expected.append(slot)
        # PR3: the promotion ack is definitive — when the call's slot is
        # still open, promotion closes it with the background ack instead
        # of leaving a pending placeholder for a later completion to pair
        # into. A stop that settles the slot first wins (open+stop → the
        # stop message); when the stop's own pairing check fails on a
        # stale owner, promotion still closes the slot (stale_owner → ack
        # in both orders).
        if slot == "stale_owner":
            expected.append(
                "[job running in background as job job. "
                "The result will arrive as a separate message.]"
            )
        elif first == "collector" and slot == "open":
            expected.append(
                "[job running in background as job job. "
                "The result will arrive as a separate message.]"
            )
        elif first == "stop" and slot == "open":
            expected.append("Agent stopped while this job was still running.")
        assert replies == expected

    async def test_cancel_executor_tasks_no_executor(self):
        a = _build_lifecycle_agent()
        a.executor = None
        # Direct call — must not raise.
        await a._cancel_executor_tasks()

    async def test_cancel_executor_tasks_no_tasks(self):
        a = _build_lifecycle_agent()
        # Empty dict — nothing to cancel.
        await a._cancel_executor_tasks()

    async def test_cancel_executor_tasks_with_running(self):
        a = _build_lifecycle_agent()

        async def sleeper():
            await asyncio.sleep(5)

        t = asyncio.create_task(sleeper())
        a.executor._tasks["x"] = t
        await a._cancel_executor_tasks()
        assert t.cancelled() or t.done()


# ── agent_lifecycle warm pause/resume ────────────────────────────


class TestPauseResumeMixin:
    def _agent(self):
        class _Agent(AgentLifecycleMixin):
            pass

        a = _Agent()
        a.config = types.SimpleNamespace(name="alice")
        a._paused = False
        a._running = True
        a._restore_hold = None
        a._suspended = []
        a._resumed = []
        a._gate_calls = []
        a._woke = []
        a.trigger_manager = types.SimpleNamespace(
            suspend_all=lambda: a._suspended.append(True),
            resume_all=lambda: a._resumed.append(True),
        )
        a._consumer_resume = types.SimpleNamespace(
            clear=lambda: a._gate_calls.append("clear"),
            set=lambda: a._gate_calls.append("set"),
        )
        a._event_inbox = types.SimpleNamespace(wake=lambda: a._woke.append(True))
        a._schedule_waiting = lambda: None
        return a

    def test_a_held_agent_stays_gated_through_pause_and_resume(self):
        a = self._agent()
        store = types.SimpleNamespace(state={"saved": 1})
        a.hold_turns(store)
        a.pause()
        a.resume()
        assert a._gate_calls == ["clear", "clear"]
        a._restore_hold["new"] = 2
        assert (a._restore_hold.get("saved"), store.state) == (1, {"saved": 1})
        a.release_turns()
        assert a._gate_calls[-1] == "set"
        assert store.state == {"saved": 1, "new": 2}

    def test_releasing_a_paused_agent_keeps_it_paused(self):
        a = self._agent()
        a.hold_turns(types.SimpleNamespace(state={}))
        a.pause()
        a.release_turns()
        assert "set" not in a._gate_calls
        a.resume()
        assert a._gate_calls[-1] == "set"

    def test_pause_sets_flag_and_suspends_triggers(self):
        a = self._agent()
        a.pause()
        assert a.paused is True
        assert a._suspended == [True]
        # Consumer gate cleared so the consumer parks.
        assert a._gate_calls == ["clear"]
        # Idempotent — a second pause does not re-suspend.
        a.pause()
        assert a._suspended == [True]

    def test_resume_clears_flag_resumes_and_drains(self):
        a = self._agent()
        a.pause()
        a.resume()
        assert a.paused is False
        assert a._resumed == [True]
        # Resume releases the consumer gate and wakes the inbox so the
        # consumer drains everything queued while paused.
        assert a._gate_calls == ["clear", "set"]
        assert a._woke == [True]
        # Idempotent — resume when not paused is a no-op.
        a.resume()
        assert a._resumed == [True]


# ── agent_budget_recovery ────────────────────────────────────────


class TestSyncEmergencyDropConversation:
    def test_no_controller_no_op(self):
        agent = types.SimpleNamespace()  # no controller
        sync_emergency_drop_conversation(agent, [])  # must not raise

    def test_replaces_messages_in_place_and_keeps_the_agents_settings(self):
        original = Conversation(
            ConversationConfig(
                max_messages=7, keep_system=False, sanitize_orphan_tool_calls=False
            )
        )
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
        assert original.config == ConversationConfig(
            max_messages=7, keep_system=False, sanitize_orphan_tool_calls=False
        )
        assert original._metadata.message_count == 2

    def test_failure_swallowed(self):
        # A controller whose conversation can't supply metadata triggers
        # an exception that the helper swallows.
        agent = types.SimpleNamespace(
            controller=types.SimpleNamespace(conversation=None)
        )
        # The helper crashes trying to read conversation._metadata; should not raise.
        sync_emergency_drop_conversation(agent, [{"role": "user", "content": "x"}])


class TestMessageToConversationJson:
    def test_known_fields_preserved(self):
        m = {
            "role": "assistant",
            "content": "hi",
            "name": "n",
            "tool_call_id": None,
            "tool_calls": [{"id": "1"}],
        }
        out = _message_to_conversation_json(m)
        assert out["role"] == "assistant"
        assert out["content"] == "hi"
        assert out["tool_calls"] == [{"id": "1"}]
        assert out["extra_fields"] == {}

    def test_extra_fields_captured(self):
        m = {"role": "assistant", "content": "x", "reasoning_content": "secret"}
        out = _message_to_conversation_json(m)
        assert out["extra_fields"] == {"reasoning_content": "secret"}


class TestMetadataForMessages:
    def test_total_chars(self):
        conv = Conversation()
        conv.append("user", "")
        msgs = [{"content": "abc"}, {"content": "de"}]
        meta = _metadata_for_messages(conv, msgs)
        assert meta["message_count"] == 2
        assert meta["total_chars"] == 5


# ── agent_compact ────────────────────────────────────────────────


class TestRestoreCompactState:
    def test_no_state_no_op(self):
        mgr = types.SimpleNamespace()
        store = types.SimpleNamespace(state=None)
        restore_compact_state_from_session(mgr, store, "alice")
        assert not hasattr(mgr, "_compact_count")

    def test_loads_compact_count(self):
        mgr = types.SimpleNamespace()
        store = types.SimpleNamespace(state={"alice:compact_count": "5"})
        restore_compact_state_from_session(mgr, store, "alice")
        assert mgr._compact_count == 5

    def test_loads_last_compact_time(self, tmp_path):
        mgr = types.SimpleNamespace()
        store = types.SimpleNamespace(
            state={
                "alice:compact_count": 2,
                "alice:last_compact_time": "1234.5",
            }
        )
        restore_compact_state_from_session(mgr, store, "alice")
        assert mgr._last_compact_time == 1234.5
        with closing(SessionStore(tmp_path / "state.kohakutr")) as store:
            store.append_event(
                "alice",
                "user_message",
                {"content": "original"},
                turn_index=1,
                branch_id=1,
            )
            conv = Conversation()
            conv.append("user", "original", metadata={"turn_index": 1, "branch_id": 1})
            store.save_branch_snapshot(
                "alice",
                conv.snapshot_messages(),
                branch={"turn_index": 1, "branch_id": 1},
                watermark=store.max_event_id("alice"),
                compact_state={"compact_count": 2, "last_compact_time": 1234.5},
            )
            store.state["alice:compact_count"] = 9
            store.state["alice:last_compact_time"] = 9999.0
            conv.append("user", "new tail", metadata={"turn_index": 2, "branch_id": 1})
            agent = types.SimpleNamespace(
                _turn_index=2,
                _branch_id=1,
                _parent_branch_path=[(1, 1)],
                controller=types.SimpleNamespace(conversation=conv),
            )
            mgr = types.SimpleNamespace(_agent=agent)
            restore_compact_state_from_session(mgr, store, "alice")
            assert (mgr._compact_count, mgr._last_compact_time) == (2, 1234.5)

    def test_bad_value_silently_ignored(self):
        mgr = types.SimpleNamespace()
        store = types.SimpleNamespace(state={"alice:compact_count": "not-a-num"})
        restore_compact_state_from_session(mgr, store, "alice")
        assert not hasattr(mgr, "_compact_count")


class TestCompactOverflowRescue:
    def _agent(self):
        class _Agent(AgentCompactMixin):
            pass

        a = _Agent()
        a.config = types.SimpleNamespace(name="alice")
        return a

    async def test_starts_compact_when_none_running_and_returns_spliced(self):
        a = self._agent()
        spliced = [{"role": "system", "content": "summary"}]
        calls = []

        def trigger():
            calls.append("trigger")
            manager.is_compacting = True
            return True

        async def wait():
            calls.append("wait")
            manager.is_compacting = False

        manager = types.SimpleNamespace(
            is_compacting=False,
            config=types.SimpleNamespace(enabled=True),
            trigger_compact=trigger,
            wait_for_current=wait,
        )
        a.compact_manager = manager
        a.controller = types.SimpleNamespace(
            conversation=types.SimpleNamespace(to_messages=lambda **_: spliced)
        )
        assert await a._compact_overflow_rescue() == spliced
        assert calls == ["trigger", "wait"]

    async def test_returns_none_when_compact_cannot_start(self):
        a = self._agent()
        waited = []

        async def wait():  # pragma: no cover - must not be awaited
            waited.append(True)

        a.compact_manager = types.SimpleNamespace(
            is_compacting=False,
            config=types.SimpleNamespace(enabled=True),
            trigger_compact=lambda: False,
            wait_for_current=wait,
        )
        assert await a._compact_overflow_rescue() is None
        assert waited == []

    async def test_does_not_start_compact_when_compaction_disabled(self):
        a = self._agent()
        triggered = []
        a.compact_manager = types.SimpleNamespace(
            is_compacting=False,
            config=types.SimpleNamespace(enabled=False),
            trigger_compact=lambda: triggered.append(True) or True,
            wait_for_current=None,
        )
        assert await a._compact_overflow_rescue() is None
        assert triggered == []

    async def test_rescue_from_inside_compact_task_returns_none(self):
        # Compactor fell back to the ACTIVE provider: the overflow hook
        # fires from within the compact task — waiting on ourselves
        # deadlocks. The drop path must run instead.
        import asyncio

        a = self._agent()

        async def probe():
            a.compact_manager = types.SimpleNamespace(
                is_compacting=True,
                _compact_task=asyncio.current_task(),
                wait_for_current=None,
            )
            return await a._compact_overflow_rescue()

        assert await asyncio.wait_for(asyncio.ensure_future(probe()), 2) is None

    async def test_waits_for_compact_and_returns_spliced_messages(self):
        a = self._agent()
        waited = []

        async def wait():
            waited.append(True)

        spliced = [{"role": "system", "content": "s"}]
        a.compact_manager = types.SimpleNamespace(
            is_compacting=True, wait_for_current=wait
        )
        a.controller = types.SimpleNamespace(
            conversation=types.SimpleNamespace(to_messages=lambda **_: spliced)
        )
        assert await a._compact_overflow_rescue() == spliced
        assert waited == [True]

    async def test_rescue_retry_carries_the_pins(self):
        a = self._agent()

        async def wait():
            return None

        pins = PinnedContext()
        pins.pin("persona", "user", "PIN")
        a.compact_manager = types.SimpleNamespace(
            is_compacting=True, wait_for_current=wait
        )
        a.controller = types.SimpleNamespace(
            pinned=pins,
            conversation=types.SimpleNamespace(
                to_messages=lambda **_: [
                    {"role": "system", "content": "s"},
                    {"role": "user", "content": "summary"},
                ]
            ),
        )
        retried = await a._compact_overflow_rescue()
        assert [m["content"] for m in retried] == ["s", "PIN", "summary"]

    async def test_rescue_retry_carries_the_slips_for_the_model(self):
        a = self._agent()

        async def wait():
            return None

        conversation = Conversation()
        conversation.append("system", "s")
        conversation.append("user", "also this", metadata={"slips": [[0, "<note>"]]})
        a.compact_manager = types.SimpleNamespace(
            is_compacting=True, wait_for_current=wait
        )
        a.controller = types.SimpleNamespace(conversation=conversation)
        retried = await a._compact_overflow_rescue()
        assert [m["content"] for m in retried] == ["s", "<note>also this"]
        assert conversation.get_messages()[1].content == "also this"

    def test_wire_overflow_rescue_attaches_hook(self):
        a = self._agent()
        a.llm = types.SimpleNamespace()
        a.compact_manager = types.SimpleNamespace()
        a._wire_overflow_rescue()
        assert a.llm._overflow_rescue == a._compact_overflow_rescue

    def test_wire_overflow_rescue_tolerates_slotted_provider(self):
        # The injected-LLM contract is the LLMProvider protocol, which
        # does not guarantee writable attributes — a __slots__ provider
        # must not blow up Agent.start().
        class _SlottedLLM:
            __slots__ = ("config",)

            async def chat(self, messages, **kwargs):
                yield "x"

        a = self._agent()
        a.llm = _SlottedLLM()
        a.compact_manager = types.SimpleNamespace()
        a._wire_overflow_rescue()
        assert not hasattr(a.llm, "_overflow_rescue")


class TestBuildCompactLLM:
    def test_falls_back_to_main_when_profile_resolution_fails(self, monkeypatch):
        # When no profile name is resolvable, falls back to ``self.llm``.
        from kohakuterrarium.core.agent.history import compact as ac

        monkeypatch.setattr(ac, "resolve_controller_llm", lambda *a, **k: None)

        class _Agent(AgentCompactMixin):
            pass

        a = _Agent()
        a.llm = object()  # sentinel
        a.config = types.SimpleNamespace(
            llm_profile="",
            model="",
            provider="",
            variation_selections={},
            name="alice",
        )
        a._llm_selector = None
        from kohakuterrarium.core.compact.manager import CompactConfig

        out = a._build_compact_llm(CompactConfig())
        assert out is a.llm

    def test_uses_explicit_compact_model(self, monkeypatch):
        from kohakuterrarium.core.agent.history import compact as ac

        seen = []

        def fake_create(name):
            seen.append(name)
            return "compact-llm-instance"

        monkeypatch.setattr(ac, "create_llm_from_profile_name", fake_create)

        class _Agent(AgentCompactMixin):
            pass

        a = _Agent()
        a.llm = object()
        a.config = types.SimpleNamespace(
            llm_profile="",
            model="",
            provider="",
            variation_selections={},
            name="alice",
        )
        a._llm_selector = None
        from kohakuterrarium.core.compact.manager import CompactConfig

        out = a._build_compact_llm(CompactConfig(compact_model="my-profile"))
        assert out == "compact-llm-instance"
        assert seen == ["my-profile"]

    def test_create_failure_falls_back(self, monkeypatch):
        from kohakuterrarium.core.agent.history import compact as ac

        def boom(name):
            raise RuntimeError("create failed")

        monkeypatch.setattr(ac, "create_llm_from_profile_name", boom)

        class _Agent(AgentCompactMixin):
            pass

        a = _Agent()
        a.llm = object()
        a.config = types.SimpleNamespace(
            llm_profile="",
            model="",
            provider="",
            variation_selections={},
            name="alice",
        )
        a._llm_selector = None
        from kohakuterrarium.core.compact.manager import CompactConfig

        out = a._build_compact_llm(CompactConfig(compact_model="bad-profile"))
        assert out is a.llm

    def test_resolves_via_controller_data(self, monkeypatch):
        """When no explicit compact_model / override / profile, falls back to
        resolve_controller_llm and uses its result (covers line 46)."""
        from kohakuterrarium.core.agent.history import compact as ac

        called = []

        def fake_resolve(data, **kw):
            called.append(data)
            return object()  # Truthy "profile"

        def fake_id(p):
            return "resolved/profile"

        def fake_create(name):
            return "compact-llm"

        monkeypatch.setattr(ac, "resolve_controller_llm", fake_resolve)
        monkeypatch.setattr(ac, "profile_to_identifier", fake_id)
        monkeypatch.setattr(ac, "create_llm_from_profile_name", fake_create)

        class _Agent(AgentCompactMixin):
            pass

        a = _Agent()
        a.llm = object()
        # All identifiers empty → falls through to resolve_controller_llm.
        a.config = types.SimpleNamespace(
            llm_profile="",
            model="m",
            provider="p",
            variation_selections={"k": "v"},
            name="alice",
        )
        a._llm_selector = None
        from kohakuterrarium.core.compact.manager import CompactConfig

        out = a._build_compact_llm(CompactConfig())
        # resolve_controller_llm was invoked.
        assert called
        # profile_to_identifier was invoked, returning "resolved/profile",
        # then create_llm_from_profile_name was called with that name.
        assert out == "compact-llm"


# ── bounded shutdown (issue #587) ────────────────────────────────


class _CountingTask(asyncio.Task):
    """Task that counts every ``cancel()`` it receives."""

    requests = 0

    def cancel(self, *args, **kwargs):
        self.requests += 1
        return super().cancel(*args, **kwargs)


def _stubborn(release: asyncio.Event, *, yield_after: int | None = None):
    """Suppress cancellation until released, or until ``yield_after`` cancels."""

    async def body():
        seen = 0
        while True:
            try:
                await release.wait()
                return "released"
            except asyncio.CancelledError:
                seen += 1
                if yield_after is not None and seen >= yield_after:
                    raise

    return body()


def _shutdown_agent():
    """A lifecycle agent with a real conversation and output router."""
    agent = _build_lifecycle_agent()
    agent.controller = types.SimpleNamespace(
        _interrupted=False, conversation=Conversation()
    )
    agent.output = OutputRecorder()
    agent.output_router = OutputRouter(agent.output)
    agent._active_handles = {}
    agent._interrupt_requested = False
    agent._interrupt_fence_wakeup = asyncio.Event()
    return agent


class TestBoundedShutdown:
    async def test_default_stop_returns_settled_report_once(self):
        agent = _shutdown_agent()
        report = await agent.stop()
        assert report.settled and report.terminated and not report.timed_out
        again = await agent.stop()
        assert again.settled
        assert agent.input.stop.await_count == 1
        assert agent.trigger_manager.stop_all.await_count == 1

    async def test_unbounded_stop_cancels_turn_before_it_can_progress(self):
        agent = _shutdown_agent()
        gate = asyncio.Event()
        steps = []

        async def turn():
            await gate.wait()
            steps.append("progressed")

        task = asyncio.create_task(turn())
        await asyncio.sleep(0)
        agent._processing_task = task
        gate.set()
        report = await agent.stop()
        assert report.settled
        assert steps == [] and task.cancelled()

    async def test_joiner_timeout_revokes_sinks_of_a_stuck_unbounded_stop(self):
        agent = _shutdown_agent()
        release = asyncio.Event()
        agent.trigger_manager.stop_all = release.wait
        owner = asyncio.create_task(agent.stop())
        await agent._shutdown_event.wait()
        await asyncio.sleep(0.01)
        try:
            with pytest.raises(ShutdownIncompleteError) as info:
                await asyncio.wait_for(agent.stop(grace=0.02), 3)
            assert info.value.report.timed_out
            assert agent.output_router.revoked
            assert agent.controller.conversation.sealed
        finally:
            release.set()
            await asyncio.gather(owner, return_exceptions=True)

    async def test_invalid_requests_are_rejected(self):
        agent = _shutdown_agent()
        with pytest.raises(InvalidRequestError):
            await agent.stop(grace=-1)
        with pytest.raises(InvalidRequestError):
            await agent.stop(force=True)
        assert agent._running is True

    async def test_interrupt_then_bounded_stop_settles_cleanup_in_time(self):
        agent = _shutdown_agent()
        release = asyncio.Event()
        task = _CountingTask(_stubborn(release))
        agent._processing_task = task
        await asyncio.sleep(0)
        AgentInterruptMixin._interrupt_active_turn(agent)
        AgentInterruptMixin._interrupt_active_turn(agent)
        stop = asyncio.create_task(agent.stop(grace=5))
        await agent._shutdown_event.wait()
        release.set()
        report = await asyncio.wait_for(stop, 2)
        assert report.settled and not report.timed_out
        assert task.requests == 1
        assert task.result() == "released"
        assert not agent.output_router.revoked

    async def test_never_ending_cleanup_returns_bounded_and_honest(self):
        agent = _shutdown_agent()
        release = asyncio.Event()
        task = _CountingTask(_stubborn(release))
        agent._processing_task = task
        await asyncio.sleep(0)
        try:
            started = time.monotonic()
            with pytest.raises(ShutdownIncompleteError) as info:
                await agent.stop(grace=0.05)
            assert time.monotonic() - started < 2
            report = info.value.report
            assert isinstance(info.value, TimeoutError)
            assert not report.settled and not report.terminated
            assert report.timed_out and not report.forced
            assert report.expired_stage == "processing"
            assert "processing" in report.abandoned
            assert task.requests == 1 and not task.done()
            assert agent.output_router.revoked
            assert agent.controller.conversation.sealed
            agent.output_router.notify_activity("tool_done", "late")
            assert agent.output.activities == []
            with pytest.raises(ConversationSealedError):
                agent.controller.conversation.append("tool", "late", tool_call_id="c")
            assert "stage:provider_close" in report.abandoned
            await asyncio.sleep(0.01)
            assert agent.llm.close.await_count == 1
            with pytest.raises(ShutdownIncompleteError):
                await agent.stop()
            with pytest.raises(ShutdownIncompleteError):
                await agent.stop(grace=0)
            assert task.requests == 1
            with pytest.raises(ConflictError):
                agent._prepare_restart()
        finally:
            release.set()
            await asyncio.gather(task, return_exceptions=True)
        agent._prepare_restart()
        assert not agent.output_router.revoked
        assert not agent.controller.conversation.sealed

    async def test_force_escalates_once_and_reports_incomplete_settlement(self):
        agent = _shutdown_agent()
        release = asyncio.Event()
        task = _CountingTask(_stubborn(release, yield_after=2))
        agent._processing_task = task
        await asyncio.sleep(0)
        try:
            with pytest.raises(ShutdownIncompleteError) as info:
                await agent.stop(grace=0.05, force=True)
            report = info.value.report
            assert report.forced and report.terminated and not report.settled
            assert task.requests == 2 and task.cancelled()
        finally:
            release.set()
            await asyncio.gather(task, return_exceptions=True)

    async def test_force_after_incomplete_stop_escalates_abandoned_work(self):
        agent = _shutdown_agent()
        release = asyncio.Event()
        task = _CountingTask(_stubborn(release, yield_after=2))
        agent._processing_task = task
        await asyncio.sleep(0)
        try:
            with pytest.raises(ShutdownIncompleteError):
                await agent.stop(grace=0.02)
            assert task.requests == 1
            with pytest.raises(ShutdownIncompleteError) as info:
                await agent.stop(force=True)
            assert info.value.report.forced
            assert info.value.report.terminated
            assert task.requests == 2
        finally:
            release.set()
            await asyncio.gather(task, return_exceptions=True)

    async def test_second_caller_tightens_an_unbounded_stop(self):
        agent = _shutdown_agent()
        release = asyncio.Event()
        task = _CountingTask(_stubborn(release))
        agent._processing_task = task
        await asyncio.sleep(0)
        try:
            first = asyncio.create_task(agent.stop())
            await agent._shutdown_event.wait()
            await asyncio.sleep(0.02)
            assert not first.done()
            with pytest.raises(ShutdownIncompleteError):
                await asyncio.wait_for(agent.stop(grace=0.02), 3)
            with pytest.raises(ShutdownIncompleteError):
                await asyncio.wait_for(first, 3)
            assert task.requests == 1
        finally:
            release.set()
            await asyncio.gather(task, return_exceptions=True)

    async def test_hanging_cleanup_stage_is_abandoned_uncancelled(self):
        agent = _shutdown_agent()
        release = asyncio.Event()
        cancelled = []

        async def slow_stop_all():
            try:
                await release.wait()
            except asyncio.CancelledError:
                cancelled.append(True)
                raise

        agent.trigger_manager.stop_all = slow_stop_all
        try:
            with pytest.raises(ShutdownIncompleteError) as info:
                await agent.stop(grace=0.05)
            assert "stage:triggers" in info.value.report.abandoned
            assert info.value.report.expired_stage == "triggers"
            assert not cancelled
        finally:
            release.set()
            await asyncio.sleep(0.01)

    async def test_settlement_error_is_the_cause_of_incomplete_shutdown(self):
        agent = _shutdown_agent()
        agent._interrupt_finalizer_error = "boom"
        release = asyncio.Event()
        task = _CountingTask(_stubborn(release))
        agent._processing_task = task
        await asyncio.sleep(0)
        try:
            with pytest.raises(ShutdownIncompleteError) as info:
                await agent.stop(grace=0.02)
            assert isinstance(info.value.__cause__, RuntimeError)
            assert "settlement failed" in info.value.report.errors[0]
        finally:
            release.set()
            await asyncio.gather(task, return_exceptions=True)

    async def test_failed_provider_close_allows_retry(self):
        agent = _shutdown_agent()
        agent.llm.close = AsyncMock(side_effect=[OSError("close"), None])
        with pytest.raises(OSError):
            await agent.stop()
        assert agent._retired_llms == [agent.llm]
        report = await agent.stop()
        assert report.settled
        assert agent._retired_llms == []

    async def test_lock_holding_abandoned_turn_is_reported_once(self):
        agent = _shutdown_agent()
        agent._processing_lock = asyncio.Lock()
        release = asyncio.Event()

        async def turn():
            async with agent._processing_lock:
                agent._turn_lock_holder = asyncio.current_task()
                return await _stubborn(release)

        task = _CountingTask(turn())
        agent._processing_task = task
        await asyncio.sleep(0)
        try:
            with pytest.raises(ShutdownIncompleteError) as info:
                await agent.stop(grace=0.02)
            report = info.value.report
            assert report.abandoned.count("processing") == 1
            assert "turn_finalization" not in report.abandoned
        finally:
            release.set()
            await asyncio.gather(task, return_exceptions=True)
        assert not agent._processing_lock.locked()
