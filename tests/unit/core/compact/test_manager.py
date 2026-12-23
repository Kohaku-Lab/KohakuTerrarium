"""Unit tests for :mod:`kohakuterrarium.core.compact.manager`."""

import asyncio
import threading
import types
from typing import Any

import pytest


from kohakuterrarium.errors import ConversationSealedError, HistoryMutationConflictError
from kohakuterrarium.core.compact import manager as compact_module
from kohakuterrarium.core.compact import splice as splice_module
from kohakuterrarium.core.compact import text as compact_text
from kohakuterrarium.core.compact.branch import (
    compact_rule_from_event,
    compute_replaced_range,
    job_origin_pairs,
    persist_compacted_async,
    summary_result_event_ids,
    summary_source_path,
    current_path,
)
from kohakuterrarium.core.compact.carry import CARRIED
from kohakuterrarium.core.compact.manager import (
    DEFAULT_KEEP_RECENT,
    DEFAULT_MAX_TOKENS,
    DEFAULT_TARGET,
    DEFAULT_THRESHOLD,
    CompactConfig,
    CompactManager,
)
from kohakuterrarium.core.compact.splice import (
    count_keep_messages,
    select_compact_boundary,
    splice_conversation,
)
from kohakuterrarium.core.compact.text import (
    EARLIER_SUMMARY_PREFIX,
    format_messages_for_summary,
    split_for_summary,
    summary_prompt,
)
from kohakuterrarium.core.compact.writing import MAX_SUMMARY_SPLITS
from kohakuterrarium.core.conversation.conversation import Conversation
from kohakuterrarium.core.conversation.elide import estimate_messages_tokens
from kohakuterrarium.core.conversation.slips import WORKING_SLIP
from kohakuterrarium.core.conversation.text_size import text_tokens
from kohakuterrarium.core.token_ledger import ledger_for
from kohakuterrarium.llm.message import create_message
from kohakuterrarium.session.store import SessionStore

import tests.helpers.compact_protocol as compact_protocol
from tests.helpers.compact_protocol import (
    CompactState,
    compact_successors,
    compact_traces,
    exercise_compact_trace,
)

# ── stubs ────────────────────────────────────────────────────────


class _Router:
    def __init__(self):
        self.calls: list[tuple] = []

    def notify_activity(self, kind, msg, metadata=None):
        self.calls.append((kind, msg, metadata))


class _LLM:
    """Async streaming LLM mock."""

    def __init__(self, chunks=None, raises=None, chunk_delay=0.0):
        self.chunks = chunks if chunks is not None else ["sum", "mary"]
        self.raises = raises
        self.chunk_delay = chunk_delay
        self.calls: list = []

    async def chat(self, messages, **kwargs):
        self.calls.append((messages, kwargs))
        if self.raises is not None:
            raise self.raises
        for c in self.chunks:
            if self.chunk_delay:
                await asyncio.sleep(self.chunk_delay)
            yield c


class _Store:
    def __init__(self):
        self.state: dict[str, Any] = {}
        self.saved_conversations: list = []
        self.events: list = []
        self.saved_state_calls: list = []

    def save_conversation(self, name, msgs):
        self.saved_conversations.append((name, msgs))

    def save_state(self, name, **kwargs):
        self.saved_state_calls.append((name, kwargs))
        for k, v in kwargs.items():
            self.state[f"{name}:{k}"] = v

    def get_events(self, name):
        return list(self.events)


class _Plugins:
    def __init__(self, proceed=True):
        self.proceed_value = proceed
        self.should_proceed_calls: list = []
        self.notify_calls: list = []

    async def should_proceed(self, hook, **kwargs):
        self.should_proceed_calls.append((hook, kwargs))
        return self.proceed_value

    async def notify(self, hook, **kwargs):
        self.notify_calls.append((hook, kwargs))


def _build_conversation(n_user=8, with_tools=False, system_only=False):
    conv = Conversation()
    conv.append("system", "sys")
    if system_only:
        return conv
    for i in range(n_user):
        conv.append("user", f"u{i}")
        conv.append("assistant", f"a{i}")
        if with_tools:
            conv.append("tool", f"t{i}" * 200, tool_call_id=f"tc_{i}")
    return conv


def _build_mgr(*, conversation=None, llm=None, router=None, store=None, plugins=None):
    mgr = CompactManager()
    mgr._controller = types.SimpleNamespace(conversation=conversation or Conversation())
    mgr._llm = llm
    mgr._output_router = router
    mgr._session_store = store
    mgr._plugins = plugins
    mgr._agent_name = "alice"
    return mgr


def test_compact_model_complete_paths_cover_reachable_graph():
    pending, reachable, edges = [CompactState()], {CompactState()}, set()
    while pending:
        source = pending.pop()
        for action, target in compact_successors(source).items():
            edges.add((source, action, target))
            if target not in reachable:
                reachable.add(target)
                pending.append(target)
    seen, exercised = {CompactState()}, set()
    traces = compact_traces()
    assert len(traces) == len(set(traces))
    assert (len(reachable), len(edges), len(traces)) == (25, 41, 64)
    for trace in traces:
        state = CompactState()
        for action in trace:
            target = compact_successors(state)[action]
            exercised.add((state, action, target))
            seen.add(target)
            state = target
        assert len(state.attempts) == 2 and not state.active
        assert not compact_successors(state)
        assert len(state.lifecycle) == 4
    assert seen == reachable
    assert exercised == edges
    assert any(state.completed == 2 for state in seen)
    assert any(
        state.lifecycle
        == [
            ("compact_start", 1),
            ("compact_skipped", 1),
            ("compact_start", 1),
            ("compact_complete", 1),
        ]
        for state in seen
    )
    assert compact_traces() == traces


@pytest.mark.parametrize(
    "trace", [pytest.param(trace, id="-".join(trace)) for trace in compact_traces()]
)
async def test_compact_model_conformance(tmp_path, monkeypatch, trace):
    await exercise_compact_trace(tmp_path, monkeypatch, trace)


@pytest.mark.parametrize(
    "prefix", [("start",), ("start", "enter"), ("start", "enter", "apply")]
)
@pytest.mark.parametrize(
    "fault,diagnostic",
    [
        ("release", "active single-flight ownership"),
        ("task", "active task ownership"),
        ("lease", "active lease ownership"),
    ],
)
async def test_compact_model_rejects_stale_cleanup(
    tmp_path, monkeypatch, prefix, fault, diagnostic
):
    original = CompactManager.cancel

    async def stale_cleanup(self):
        await original(self)
        match fault:
            case "release":
                self._dispatch.force_release()
            case "task":
                self._compact_task = None
            case "lease":
                self._active_lease = None

    monkeypatch.setattr(CompactManager, "cancel", stale_cleanup)
    trace = prefix + ("cancel_handoff", "enter", "apply", "flush")
    with pytest.raises(AssertionError, match="compact divergent prefix") as caught:
        await exercise_compact_trace(tmp_path, monkeypatch, trace)
    assert " -> ".join(prefix + ("cancel_handoff",)) in str(caught.value)
    assert isinstance(caught.value.__cause__, AssertionError)
    assert diagnostic in str(caught.value.__cause__)


@pytest.mark.parametrize("fault", ["system", "assistant", "order"])
@pytest.mark.parametrize("window", ["apply", "cancel_second"])
async def test_compact_model_prompt_oracle(tmp_path, monkeypatch, fault, window):
    original = compact_protocol._CompactRuntime.act

    async def corrupt_prompt(self, action):
        await original(self, action)
        if (window == "apply" and action == "apply") or (
            window == "cancel_second" and action == "cancel"
        ):
            messages = self.agent.controller.conversation._messages
            match fault:
                case "system":
                    messages[0].content = "wrong system"
                case "assistant":
                    messages[-1].content = "wrong assistant"
                case "order":
                    messages[-2:] = reversed(messages[-2:])

    monkeypatch.setattr(compact_protocol._CompactRuntime, "act", corrupt_prompt)
    trace = ("start", "enter", "apply", "flush", "start", "cancel")
    with pytest.raises(AssertionError, match="compact divergent prefix") as caught:
        await exercise_compact_trace(tmp_path, monkeypatch, trace)
    prefix = trace[:3] if window == "apply" else trace
    assert " -> ".join(prefix) in str(caught.value)
    assert isinstance(caught.value.__cause__, AssertionError)
    assert "system/summary/live-tail prompt" in str(caught.value.__cause__)


# ── CompactConfig defaults ───────────────────────────────────────


class TestCompactConfig:
    def test_defaults_match_constants(self):
        c = CompactConfig()
        assert c.max_tokens == DEFAULT_MAX_TOKENS
        assert c.threshold == DEFAULT_THRESHOLD
        assert c.target == DEFAULT_TARGET
        assert c.keep_recent_turns == DEFAULT_KEEP_RECENT
        assert c.enabled is True
        assert c.cooldown_seconds == 30.0
        assert c.compact_model is None


# ── should_compact ───────────────────────────────────────────────


class TestShouldCompact:
    def test_disabled(self):
        mgr = CompactManager(CompactConfig(enabled=False))
        assert mgr.should_compact(prompt_tokens=999_999) is False

    def test_under_threshold(self):
        mgr = CompactManager(CompactConfig(max_tokens=1000, threshold=0.8))
        assert mgr.should_compact(prompt_tokens=500) is False

    def test_over_threshold(self):
        mgr = CompactManager(CompactConfig(max_tokens=1000, threshold=0.8))
        assert mgr.should_compact(prompt_tokens=900) is True

    def test_no_tokens_returns_false(self):
        mgr = CompactManager(CompactConfig(max_tokens=1000, threshold=0.8))
        assert mgr.should_compact(prompt_tokens=0) is False

    def test_cooldown_blocks(self):
        import time as _t

        mgr = CompactManager(CompactConfig(max_tokens=1000, cooldown_seconds=30.0))
        mgr._last_compact_time = _t.time()  # just now
        assert mgr.should_compact(prompt_tokens=900) is False

    @pytest.mark.parametrize(
        "window,at_most,starts,aims",
        [
            (1_000_000, None, 800_000, 500_000),
            (1_000_000, 100_000, 100_000, 50_000),
            (100_000, 400_000, 80_000, 50_000),
        ],
    )
    def test_the_smaller_of_share_and_number_counts(
        self, window, at_most, starts, aims
    ):
        config = CompactConfig(max_tokens=window, at_most=at_most)
        mgr = CompactManager(config)
        assert not mgr.should_compact(prompt_tokens=starts - 1)
        assert mgr.should_compact(prompt_tokens=starts)
        assert config.aims_at == aims

    async def test_what_no_compaction_removes_is_not_compacted_every_turn(self):
        # The tools and the system prompt alone are larger than ``at_most``.
        fixed = 5000
        conv = _build_conversation(n_user=12)
        mgr = _build_mgr(conversation=conv, llm=_LLM(chunks=["S"]))
        mgr.config.at_most, mgr.config.cooldown_seconds = 1000, -1
        mgr._controller._last_usage = {"prompt_tokens": fixed + 1000}
        await mgr._run_compact()
        assert mgr._compact_count == 1
        mgr._last_compact_time -= 3600
        assert not mgr.should_compact(prompt_tokens=fixed)
        assert not mgr.should_compact(prompt_tokens=int(fixed * 1.4))
        assert mgr.should_compact(prompt_tokens=int(fixed * 1.5))

    def test_running_blocks(self):
        mgr = CompactManager()
        # Acquire the single-flight lease to mark "running".
        mgr._dispatch.try_acquire()
        try:
            assert mgr.should_compact(prompt_tokens=999_999) is False
        finally:
            mgr._dispatch.force_release()


# ── trigger_compact ──────────────────────────────────────────────


class TestTriggerCompact:
    def test_no_controller_skip(self):
        mgr = CompactManager()
        mgr._controller = None
        assert mgr.trigger_compact() is False
        assert mgr._last_skip_reason == "no_controller"

    def test_too_short_skipped(self):
        conv = _build_conversation(system_only=True)
        router = _Router()
        mgr = _build_mgr(conversation=conv, router=router)
        result = mgr.trigger_compact()
        assert result is False
        assert mgr._last_skip_reason == "too_short"
        kinds = [c[0] for c in router.calls]
        assert "compact_skipped" in kinds
        assert "compact_decision" in kinds

    async def test_busy_returns_false_and_emits_decision(self):
        conv = _build_conversation(n_user=12)
        router = _Router()
        mgr = _build_mgr(conversation=conv, router=router, llm=_LLM())
        # Pre-acquire the lease to simulate concurrent compact.
        first = mgr._dispatch.try_acquire()
        try:
            result = mgr.trigger_compact()
            assert result is False
            assert mgr._last_skip_reason == "busy"
            decisions = [c for c in router.calls if c[0] == "compact_decision"]
            assert any("busy" in d[1] for d in decisions)
        finally:
            mgr._dispatch.release(first)

    async def test_success_emits_start_and_dispatches(self):
        conv = _build_conversation(n_user=10)
        router = _Router()
        mgr = _build_mgr(conversation=conv, llm=_LLM(), router=router)
        result = mgr.trigger_compact()
        assert result is True
        # compact_start activity emitted.
        kinds = [c[0] for c in router.calls]
        assert "compact_start" in kinds
        # Wait for the background task to complete.
        if mgr._compact_task is not None:
            await mgr._compact_task
        # Compact ran to completion.
        assert mgr._compact_count == 1

    async def test_manual_trigger_remains_available_when_auto_is_disabled(self):
        conv = _build_conversation(n_user=10)
        mgr = _build_mgr(conversation=conv, llm=_LLM())
        mgr.config.enabled = False

        assert mgr.should_compact(prompt_tokens=999_999) is False
        assert mgr.trigger_compact() is True
        if mgr._compact_task is not None:
            await mgr._compact_task
        assert mgr._compact_count == 1


# ── count_keep_messages ─────────────────────────────────────────


class TestCountKeepMessages:
    def test_empty(self):
        assert count_keep_messages([], DEFAULT_KEEP_RECENT) == 0

    def test_single(self):
        assert (
            count_keep_messages(
                [types.SimpleNamespace(role="user")], DEFAULT_KEEP_RECENT
            )
            == 0
        )

    def test_keeps_recent_turns(self):
        msgs = []
        for i in range(5):
            msgs.append(types.SimpleNamespace(role="user"))
            msgs.append(types.SimpleNamespace(role="assistant"))
        # 5 user turns, want to keep last 2 — counts back until 2 user msgs hit.
        keep = count_keep_messages(msgs, 2)
        # Walking from the end, we find 2 "user" within the last 4 entries.
        assert keep == 4

    def test_half_cap_fallback_when_few_user_turns(self):
        # 1 user + 10 assistant/tool messages (no more users).
        msgs = [types.SimpleNamespace(role="user")]
        for _ in range(10):
            msgs.append(types.SimpleNamespace(role="assistant"))
        # Phase 1 finds only 1 user → fallback to half-cap.
        keep = count_keep_messages(msgs, DEFAULT_KEEP_RECENT)
        # n = 11; half-cap = 5; n-1 = 10 → min = 5.
        assert keep == 5

    def test_tiny_conversation_no_fallback(self):
        # 3 messages total — below MIN_COMPACTABLE (8).
        msgs = [
            types.SimpleNamespace(role="user"),
            types.SimpleNamespace(role="assistant"),
            types.SimpleNamespace(role="user"),
        ]
        keep = count_keep_messages(msgs, DEFAULT_KEEP_RECENT)
        # Returns by_turn_count or n-1 — whichever is smaller.
        assert keep == 2  # n-1

    def test_tool_feedback_does_not_count_as_user_turn(self):
        msgs = [types.SimpleNamespace(role="user", metadata={})]
        for _ in range(12):
            msgs.append(
                types.SimpleNamespace(role="user", metadata={"kind": "tool_results"})
            )
        assert count_keep_messages(msgs, 2) == len(msgs) // 2

    def test_target_tightens_only_an_oversized_live_zone(self):
        conv = Conversation()
        conv.append("system", "sys")
        for index in range(8):
            conv.append("user", f"goal-{index}")
            conv.append("assistant", "done")
        for _ in range(2_984):
            conv.append("assistant", "x" * 350)

        mgr = CompactManager(
            CompactConfig(
                max_tokens=400_000,
                threshold=0.8,
                target=0.5,
                keep_recent_turns=8,
            )
        )
        mgr._controller = types.SimpleNamespace(
            conversation=conv,
            _last_usage={"prompt_tokens": 370_000},
        )
        boundary = mgr._compact_boundary(conv.get_messages())
        assert boundary > len(conv.get_messages()) // 2

    def test_target_keeps_the_existing_boundary_when_it_already_fits(self):
        conv = _build_conversation(n_user=5)
        mgr = CompactManager(CompactConfig(max_tokens=10_000, target=0.5))
        mgr._controller = types.SimpleNamespace(
            conversation=conv,
            _last_usage={"prompt_tokens": 8_500},
        )
        messages = conv.get_messages()
        assert mgr._compact_boundary(messages) == (
            len(messages) - count_keep_messages(messages, DEFAULT_KEEP_RECENT)
        )

    def test_target_can_summarize_a_completed_500_call_tool_round(self):
        conv = Conversation()
        conv.append("system", "sys")
        conv.append("user", "run the batch")
        calls = [
            {
                "id": f"tc_{index}",
                "type": "function",
                "function": {"name": "work", "arguments": "{}"},
            }
            for index in range(500)
        ]
        conv.append("assistant", "", tool_calls=calls)
        for index in range(500):
            conv.append("tool", "x" * 350, tool_call_id=f"tc_{index}")

        messages = conv.get_messages()
        completed_boundary = select_compact_boundary(
            messages,
            8,
            target_tokens=10_000,
            prompt_tokens=50_000,
            summary_tokens=1_000,
        )
        assert completed_boundary == len(messages)

        conv._messages.pop()
        pending_boundary = select_compact_boundary(
            conv.get_messages(),
            8,
            target_tokens=10_000,
            prompt_tokens=50_000,
            summary_tokens=1_000,
        )
        assert pending_boundary == 2

    def test_missing_usage_keeps_the_target_budget(self):
        conv = Conversation()
        conv.append("system", "sys")
        for index in range(10):
            conv.append("user", f"u{index} " + "x" * 3500)
            conv.append("assistant", "ok")
        messages = conv.get_messages()
        boundary = select_compact_boundary(
            messages, 8, target_tokens=5_000, prompt_tokens=0, summary_tokens=500
        )
        live = estimate_messages_tokens(messages[boundary:])
        assert 0 < live <= 4_500

    def test_reattached_user_message_counts_against_the_target(self):
        conv = Conversation()
        conv.append("system", "sys")
        conv.append("user", "x" * 7_000)
        for _ in range(20):
            conv.append("assistant", "y" * 700)
        messages = conv.get_messages()
        boundary = select_compact_boundary(messages, 8, target_tokens=4_000)
        kept = [messages[1], *messages[boundary:]]
        assert boundary < len(messages)
        assert estimate_messages_tokens(kept) <= 4_000

    async def test_half_cap_boundary_retains_the_newest_user_message(self):
        conv = Conversation()
        conv.append("system", "sys")
        conv.append("user", "the only request")
        for index in range(30):
            conv.append("assistant", f"step {index}")
        mgr = _build_mgr(conversation=conv, llm=_LLM(chunks=["S"]))
        await mgr._run_compact()
        messages = conv.get_messages()
        assert mgr._compact_count == 1
        assert [m.content for m in messages if m.role == "user"] == ["the only request"]
        assert messages[-1].content == "step 29"

    async def test_target_compaction_retains_latest_real_user_message(self):
        conv = Conversation()
        conv.append("system", "sys")
        for index in range(8):
            conv.append("user", f"goal-{index}")
            conv.append("assistant", "done")
        for _ in range(100):
            conv.append("assistant", "x" * 350)

        store, router = _Store(), _Router()
        for turn, msg in enumerate(
            (m for m in conv.get_messages() if m.role == "user"), 1
        ):
            msg.metadata.update(turn_index=turn, branch_id=1)
            store.events.append(
                {
                    "event_id": 2 * turn - 1,
                    "type": "user_message",
                    "turn_index": turn,
                    "branch_id": 1,
                }
            )
            store.events.append(
                {
                    "event_id": 2 * turn,
                    "type": "text_chunk",
                    "turn_index": turn,
                    "branch_id": 1,
                }
            )
        mgr = _build_mgr(
            conversation=conv, llm=_LLM(chunks=["S"]), store=store, router=router
        )
        mgr._agent = types.SimpleNamespace(
            _turn_index=8,
            _branch_id=1,
            _parent_branch_path=[(t, 1) for t in range(1, 8)],
        )
        mgr.config = CompactConfig(max_tokens=10_000, target=0.5)
        mgr._controller._last_usage = {"prompt_tokens": 9_000}
        await mgr._run_compact()

        assert mgr._compact_count == 1
        user_text = [msg.content for msg in conv.get_messages() if msg.role == "user"]
        assert "goal-7" in user_text
        metadata = next(
            data for kind, _, data in router.calls if kind == "compact_complete"
        )
        assert metadata["compact_source_path"] == [[t, 1] for t in range(1, 9)]
        assert metadata["replaced_to_event_id"] == 14
        assert "goal-7" in mgr._llm.calls[0][0][-1]["content"]

    async def test_growth_during_compact_cannot_expand_coverage(self):
        conv, store, router = _build_conversation(n_user=5), _Store(), _Router()
        for turn, msg in enumerate(
            (m for m in conv.get_messages() if m.role == "user"), 1
        ):
            msg.metadata.update(turn_index=turn, branch_id=1)
            for offset, kind in enumerate(("user_message", "text_chunk")):
                store.events.append(
                    {
                        "event_id": 2 * turn - 1 + offset,
                        "type": kind,
                        "turn_index": turn,
                        "branch_id": 1,
                    }
                )
        mgr = _build_mgr(
            conversation=conv,
            llm=_LLM(),
            store=store,
            router=router,
            plugins=_Plugins(),
        )
        mgr.config.keep_recent_turns = 2
        mgr._agent = types.SimpleNamespace(
            _turn_index=5,
            _branch_id=1,
            _parent_branch_path=[(t, 1) for t in range(1, 5)],
        )

        async def grow(hook, **kwargs):
            conv.append("user", "later", metadata={"turn_index": 6, "branch_id": 1})
            conv.append("assistant", "later reply")
            store.events.append(
                {
                    "event_id": 11,
                    "type": "user_message",
                    "turn_index": 6,
                    "branch_id": 1,
                }
            )
            mgr._agent._parent_branch_path.append((5, 1))
            mgr._agent._turn_index = 6
            return True

        mgr._plugins.should_proceed = grow
        await mgr._run_compact()
        metadata = next(
            data for kind, _, data in router.calls if kind == "compact_complete"
        )
        assert metadata["replaced_to_event_id"] == 6
        assert metadata["compact_source_path"] == [[1, 1], [2, 1], [3, 1]]
        assert [m.content for m in conv.get_messages() if m.role == "user"] == [
            "u3",
            "u4",
            "later",
        ]
        assert "later" not in mgr._llm.calls[0][0][-1]["content"]

    @pytest.mark.parametrize("unknown", [False, True])
    def test_summary_inherits_only_proven_inputs(self, unknown):
        inherited = create_message(
            "assistant",
            "[Previous context summary (compact round 1)]\n\nold",
            metadata=(
                {}
                if unknown
                else {"compact_summary": True, "compact_source_path": [[1, 2]]}
            ),
        )
        messages = [
            inherited,
            create_message(
                "user",
                "feedback",
                metadata={
                    "turn_index": 3,
                    "branch_id": 1,
                    "kind": "tool_results",
                    "job_ids": ["bg"],
                },
            ),
        ]
        assert summary_source_path(messages, origins={"bg": (2, 2)}) == (
            None if unknown else {(1, 2), (2, 2), (3, 1)}
        )
        messages.append(create_message("user", "legacy input"))
        assert summary_source_path(messages, origins={"bg": (2, 2)}) is None

    def test_consumed_result_ids_keep_call_ownership_and_leave_later_result(self):
        events = [
            {
                "event_id": 1,
                "type": "user_message",
                "turn_index": 1,
                "branch_id": 1,
            },
            {
                "event_id": 2,
                "type": "tool_call",
                "call_id": "c_old",
                "job_id": "c_old",
                "turn_index": 1,
                "branch_id": 1,
            },
            {
                "event_id": 3,
                "type": "tool_result",
                "call_id": "c_old",
                "job_id": "c_old",
                "output": [{"type": "image_url", "image_url": {"url": "data:old"}}],
                "turn_index": 1,
                "branch_id": 1,
            },
            {
                "event_id": 4,
                "type": "user_message",
                "turn_index": 2,
                "branch_id": 1,
            },
            {
                "event_id": 5,
                "type": "tool_call",
                "call_id": "c_live",
                "job_id": "c_live",
                "turn_index": 2,
                "branch_id": 1,
            },
            {
                "event_id": 6,
                "type": "tool_result",
                "call_id": "c_live",
                "job_id": "c_live",
                "output": [{"type": "image_url", "image_url": {"url": "data:live"}}],
                "turn_index": 2,
                "branch_id": 1,
            },
        ]
        captured = [
            create_message(
                "user",
                "ask",
                metadata={"turn_index": 1, "branch_id": 1},
            ),
            create_message(
                "tool",
                "consumed-media",
                tool_call_id="c_old",
                metadata={"job_id": "c_old", "result_event_id": 3},
            ),
        ]
        origins = job_origin_pairs(events)
        assert origins == {"c_old": (1, 1), "c_live": (2, 1)}
        assert summary_source_path(captured, origins=origins) == {(1, 1)}
        consumed = summary_result_event_ids(captured, events)
        assert consumed == {3}
        assert 6 not in consumed
        rule = compact_rule_from_event(
            {
                "type": "compact_complete",
                "replaced_from_event_id": 1,
                "replaced_to_event_id": 2,
                "compact_path": [[1, 1]],
                "compact_source_path": [[1, 1]],
                "compact_result_event_ids": sorted(consumed),
                "summary": "S",
            }
        )
        assert rule is not None
        assert rule.result_event_ids == frozenset({3})
        assert rule.covers(3, 1, 1) is True
        assert rule.covers(2, 1, 1) is True
        assert rule.covers(6, 2, 1) is False
        assert rule.covers(5, 2, 1) is False


# ── format_messages_for_summary ─────────────────────────────────


class TestFormatMessagesForSummary:
    def test_simple(self):
        msgs = [
            types.SimpleNamespace(role="user", content="hello"),
            types.SimpleNamespace(role="assistant", content="hi"),
        ]
        out = format_messages_for_summary(msgs)
        assert "[user]: hello" in out
        assert "[assistant]: hi" in out

    def test_truncates_long_tool_output(self):
        big = "x" * 1000
        msgs = [types.SimpleNamespace(role="tool", content=big)]
        out = format_messages_for_summary(msgs)
        # Truncated with summary note.
        assert "1000 chars total" in out
        assert len(out) < 1000

    def test_empty_content_skipped(self):
        msgs = [
            types.SimpleNamespace(role="user", content=""),
            types.SimpleNamespace(role="assistant", content="ok"),
        ]
        out = format_messages_for_summary(msgs)
        # Empty user not included.
        assert "[user]:" not in out
        assert "[assistant]: ok" in out


# ── _summary_max_tokens ──────────────────────────────────────────


class TestSummaryMaxTokens:
    def test_default_leaves_room_for_reasoning(self):
        assert CompactManager()._summary_max_tokens() == 16_000

    def test_floor(self):
        mgr = CompactManager(CompactConfig(max_tokens=1024))
        assert mgr._summary_max_tokens() == 512

    def test_ceiling(self):
        mgr = CompactManager(CompactConfig(max_tokens=10_000_000))
        assert mgr._summary_max_tokens() == 16_384

    def test_scales_with_a_small_window(self):
        mgr = CompactManager(CompactConfig(max_tokens=32_000))
        assert mgr._summary_max_tokens() == 2_000


# ── _summarize ───────────────────────────────────────────────────


class TestSummarize:
    async def test_no_llm_returns_empty(self):
        mgr = _build_mgr(llm=None)
        out = await mgr._summarize("text")
        assert out == ""
        assert "No LLM" in mgr._last_summary_error

    async def test_streams_and_concatenates(self):
        llm = _LLM(chunks=["sum", "mary", " text"])
        mgr = _build_mgr(llm=llm)
        out = await mgr._summarize("anything")
        assert out == "summary text"
        # Compact prompt prepended.
        sent_messages = llm.calls[0][0]
        assert sent_messages[0]["content"] == summary_prompt(16_000)
        assert llm.calls[0][1]["max_tokens"] == 16_000

    async def test_summary_never_quotes_a_note_meant_for_the_model(self):
        llm = _LLM(
            chunks=["### Goal\n", WORKING_SLIP[:40], WORKING_SLIP[40:], "\n\nTASK B"]
        )
        out = await _build_mgr(llm=llm)._summarize("anything")
        assert out == "### Goal\n\n\nTASK B"

    async def test_exception_records_error(self):
        llm = _LLM(raises=RuntimeError("API down"))
        mgr = _build_mgr(llm=llm)
        out = await mgr._summarize("x")
        assert out == ""
        assert "API down" in mgr._last_summary_error


class _WindowLLM:
    """Refuses a request whose user text is longer than ``window`` characters."""

    def __init__(self, window: int, error: str = "prompt is too long: 9 tokens > 5"):
        self.window = window
        self.error = error
        self.texts: list[str] = []

    async def chat(self, messages, **kwargs):
        text = messages[1]["content"].removeprefix("Summarize this conversation:\n\n")
        self.texts.append(text)
        if len(text) > self.window:
            raise RuntimeError(self.error)
        yield f"<{len(self.texts)}>"


class TestSummarizeOversized:
    async def test_an_input_over_the_window_is_summarized_in_parts(self):
        lines = [f"line {i:03d} " + "x" * 30 for i in range(40)]
        text = "\n".join(lines)
        llm = _WindowLLM(window=len(text) // 2 + 120)
        mgr = _build_mgr(llm=llm)
        out = await mgr._summarize(text)
        assert mgr._last_summary_error == ""
        accepted = [t for t in llm.texts if len(t) <= llm.window]
        assert out == f"<{len(llm.texts)}>" and len(accepted) == 2
        head, tail = accepted
        assert tail.startswith(EARLIER_SUMMARY_PREFIX + "<2>\n")
        # Every line reaches the model exactly once, in order.
        sent = head + tail.removeprefix(EARLIER_SUMMARY_PREFIX + "<2>")
        assert sent == text

    async def test_splitting_stops_at_the_limit_and_reports_the_refusal(self):
        llm = _WindowLLM(window=0)
        mgr = _build_mgr(llm=llm)
        out = await mgr._summarize("a\n" * 4000)
        assert out == "" and "prompt is too long" in mgr._last_summary_error
        assert len(llm.texts) == MAX_SUMMARY_SPLITS + 1

    async def test_other_failures_are_not_retried_in_parts(self):
        llm = _WindowLLM(window=0, error="API down")
        mgr = _build_mgr(llm=llm)
        assert await mgr._summarize("a\nb\nc\nd") == ""
        assert len(llm.texts) == 1 and "API down" in mgr._last_summary_error


class TestSplitForSummary:
    def test_cuts_at_the_line_break_nearest_the_middle(self):
        assert split_for_summary("aaaa\nbb\ncccccccc") == ("aaaa\nbb", "\ncccccccc")
        assert split_for_summary("abcdef") == ("abc", "def")

    def test_text_too_short_to_split_has_no_tail(self):
        assert split_for_summary("a") == ("a", "")
        assert split_for_summary("") == ("", "")


# ── _splice_conversation ─────────────────────────────────────────


class TestSpliceConversation:
    def test_replaces_zone_with_summary(self):
        conv = Conversation()
        conv.append("system", "SYS")
        conv.append("user", "u1")
        conv.append("assistant", "a1")
        conv.append("user", "u2")
        conv.append("assistant", "a2")
        mgr = CompactManager()
        mgr._splice_conversation(conv, boundary=3, summary="SUMMARY")
        msgs = conv.get_messages()
        # Layout: [system, summary, live_zone...]
        assert msgs[0].role == "system"
        assert msgs[1].role == "assistant"
        assert "SUMMARY" in msgs[1].content
        # Live zone preserved: messages[3:] from before splice.
        assert msgs[2].content == "u2"


# ── _run_compact full flow ───────────────────────────────────────


class TestRunCompact:
    async def test_full_success_flow(self):
        conv = _build_conversation(n_user=10)
        store = _Store()
        store.events = [{"event_id": 1}, {"event_id": 5}]
        router = _Router()
        llm = _LLM(chunks=["summary"])
        plugins = _Plugins(proceed=True)
        mgr = _build_mgr(
            conversation=conv,
            llm=llm,
            router=router,
            store=store,
            plugins=plugins,
        )
        await mgr._run_compact()
        # Counter bumped, time recorded.
        assert mgr._compact_count == 1
        assert mgr._last_compact_time > 0
        # compact_complete emitted.
        kinds = [c[0] for c in router.calls]
        assert "compact_complete" in kinds
        # Plugin notified.
        assert plugins.notify_calls
        # Session store persisted.
        assert store.saved_conversations
        # snapshot_event_id set to max event_id.
        assert store.state["alice:snapshot_event_id"] == 5
        assert "alice:last_compact_time" in store.state

    async def test_the_summarizer_is_told_how_the_conversation_goes_on(self):
        conv, llm = _build_conversation(n_user=10), _LLM(chunks=["S"])
        await _build_mgr(conversation=conv, llm=llm)._run_compact()
        asked = llm.calls[0][0][1]["content"]
        summarized, after = asked.split("the conversation goes on")
        # The cut lies before a user message: the next turn is none of its business.
        kept = conv.get_messages()[2]
        assert kept.role == "user"
        assert f"[user]: {kept.content}" not in asked and "They begin" not in after

    async def test_a_fact_the_next_summary_leaves_out_is_carried_over(self):
        conv, store = _build_conversation(n_user=10), _Store()
        router = _Router()
        llm = _LLM(chunks=["### Key Facts\n- Serial K12179\n- Valve 4002 EUR"])
        mgr = _build_mgr(conversation=conv, llm=llm, store=store, router=router)
        await mgr._run_compact()
        first = conv.get_messages()[1].content
        assert CARRIED not in first

        for number in range(10, 20):
            conv.append("user", f"u{number}")
            conv.append("assistant", f"a{number}")
        llm.chunks = ["### Key Facts\n- Valve 4002 EUR"]
        await mgr._run_compact()
        second = conv.get_messages()[1].content
        assert "K12179" in second.split(CARRIED)[1]
        assert second.count("4002 EUR") == 1

        # What the output shows and the session keeps is the text the model reads.
        shown = [meta["summary"] for kind, _, meta in router.calls if "summary" in meta]
        assert "K12179" in shown[-1]

    async def test_a_carried_list_keeps_to_a_part_of_the_summary_room(self):
        conv = _build_conversation(n_user=10)
        facts = "\n".join(f"- Part {n} serial K{n}" for n in range(10_000, 12_000))
        llm = _LLM(chunks=["### Key Facts\n" + facts])
        mgr = _build_mgr(conversation=conv, llm=llm)
        mgr.config.max_tokens = 32_000
        await mgr._run_compact()
        for number in range(10, 20):
            conv.append("user", f"u{number}")
            conv.append("assistant", f"a{number}")
        llm.chunks = ["Nothing."]
        await mgr._run_compact()
        text = conv.get_messages()[1].content
        assert "K10000" in text and "K11999" not in text
        assert text_tokens(text.split("Nothing.")[1]) <= 500

    async def test_plugin_veto(self):
        conv = _build_conversation(n_user=10)
        router = _Router()
        plugins = _Plugins(proceed=False)
        mgr = _build_mgr(
            conversation=conv,
            llm=_LLM(),
            router=router,
            plugins=plugins,
        )
        await mgr._run_compact()
        # Vetoed → no compact.
        assert mgr._compact_count == 0
        # Cooldown still set (so we don't retry immediately).
        assert mgr._last_compact_time > 0
        kinds = [c[0] for c in router.calls]
        assert "compact_skipped" in kinds

    async def test_summary_failure_preserves_context(self):
        conv = _build_conversation(n_user=10)
        snapshot = [m.content for m in conv.get_messages()]
        router = _Router()
        llm = _LLM(raises=RuntimeError("api err"))
        mgr = _build_mgr(conversation=conv, llm=llm, router=router)
        await mgr._run_compact()
        # Context unchanged.
        assert [m.content for m in conv.get_messages()] == snapshot
        assert mgr._compact_count == 0
        # processing_error emitted.
        kinds = [c[0] for c in router.calls]
        assert "processing_error" in kinds

    async def test_too_short_in_run_compact(self):
        conv = _build_conversation(system_only=True)
        mgr = _build_mgr(conversation=conv, llm=_LLM())
        await mgr._run_compact()
        # Nothing happened.
        assert mgr._compact_count == 0

    async def test_full_flow_clears_stale_last_usage(self):
        # The next round's usage still measures the pre-splice prompt —
        # it must not be able to re-trigger on that stale number.
        conv = _build_conversation(n_user=12)
        mgr = _build_mgr(conversation=conv, llm=_LLM(chunks=["S"]))
        mgr._controller._last_usage = {"prompt_tokens": 999_999}
        await mgr._run_compact()
        assert mgr._compact_count == 1
        assert mgr._controller._last_usage == {}

    async def test_full_flow_zeroes_reported_context_fill(self):
        conv = _build_conversation(n_user=12)
        router = _Router()
        mgr = _build_mgr(conversation=conv, llm=_LLM(chunks=["S"]), router=router)
        agent = types.SimpleNamespace(config=types.SimpleNamespace(name="alice"))
        ledger_for(agent).add({"prompt_tokens": 90_000, "completion_tokens": 10})
        mgr._agent = agent
        await mgr._run_compact()
        assert mgr._compact_count == 1
        assert ledger_for(agent).context_tokens == 0
        assert ledger_for(agent).totals()["prompt"] == 90_000
        complete = next(c for c in router.calls if c[0] == "compact_complete")
        assert complete[2]["context_tokens"] == 0


# ── stale-usage guard (compact double-fire) ──────────────────────


class TestStaleUsageGuard:
    def _mgr_with_conv(self, conv):
        mgr = _build_mgr(conversation=conv)
        mgr.config.max_tokens = 100_000
        return mgr

    def test_post_splice_stale_usage_suppressed(self):
        import time as _t

        # A round that started pre-splice can deliver its huge
        # prompt_tokens after the cooldown expired — the tiny spliced
        # conversation must veto the re-fire.
        conv = Conversation()
        conv.append("system", "sys")
        conv.append("assistant", "[summary]")
        conv.append("user", "next")
        mgr = self._mgr_with_conv(conv)
        mgr._last_compact_time = _t.time() - mgr.config.cooldown_seconds - 1
        assert mgr.should_compact(prompt_tokens=999_999) is False

    def test_post_splice_genuinely_large_conversation_fires(self):
        import time as _t

        conv = Conversation()
        conv.append("system", "sys")
        for _ in range(20):
            conv.append("user", "x" * 20_000)
        mgr = self._mgr_with_conv(conv)
        mgr._last_compact_time = _t.time() - mgr.config.cooldown_seconds - 1
        assert mgr.should_compact(prompt_tokens=95_000) is True

    def test_stale_window_expiry_restores_trust(self):
        import time as _t

        conv = Conversation()
        conv.append("system", "sys")
        conv.append("user", "small")
        mgr = self._mgr_with_conv(conv)
        mgr._last_compact_time = _t.time() - 10_000
        assert mgr.should_compact(prompt_tokens=95_000) is True


# ── splice safety ────────────────────────────────────────────────


class TestSpliceSafety:
    def test_splice_aborts_when_conversation_shrank(self):
        conv = _build_conversation(n_user=6)
        msgs = conv.get_messages()
        boundary = 9
        expected_last = msgs[boundary - 1]
        # Rewind / emergency drop landed while the summary LLM ran.
        conv._messages = conv._messages[:4]
        mgr = _build_mgr(conversation=conv)
        before = list(conv.get_messages())
        assert (
            mgr._splice_conversation(conv, boundary, "S", expected_last=expected_last)
            is False
        )
        assert conv.get_messages() == before

    def test_splice_rejects_boundary_on_tool_result(self):
        # The boundary is made tool-safe BEFORE summarization; a
        # tool-result head reaching the splice means the conversation
        # changed shape — silently walking it back would keep
        # already-summarized content raw (duplicated).
        conv = Conversation()
        conv.append("system", "sys")
        for i in range(4):
            conv.append("user", f"u{i}")
            conv.append(
                "assistant",
                "",
                tool_calls=[
                    {
                        "id": f"tc_{i}",
                        "type": "function",
                        "function": {"name": "t", "arguments": "{}"},
                    }
                ],
            )
            conv.append("tool", f"r{i}", tool_call_id=f"tc_{i}")
        msgs = conv.get_messages()
        boundary = next(i for i, m in enumerate(msgs) if m.role == "tool" and i > 3)
        mgr = _build_mgr(conversation=conv)
        before = list(conv.get_messages())
        assert (
            mgr._splice_conversation(
                conv, boundary, "S", expected_last=msgs[boundary - 1]
            )
            is False
        )
        assert conv.get_messages() == before

    async def test_boundary_walkback_happens_before_summary(self):
        # The tool-safe adjustment must run BEFORE the summarizer:
        # content kept raw in the live zone must never also appear in
        # the summarizer's input (double representation).
        conv = Conversation()
        conv.append("system", "sys")
        conv.append("user", "u0")
        conv.append("assistant", "a0")
        conv.append("user", "u1")
        conv.append(
            "assistant",
            "I will run bash now",
            tool_calls=[
                {
                    "id": "tc_x",
                    "type": "function",
                    "function": {"name": "bash", "arguments": "{}"},
                }
            ],
        )
        conv.append("tool", "done", tool_call_id="tc_x")
        conv.append("user", "u2")
        conv.append("assistant", "a2")
        conv.append("user", "u3")
        conv.append("assistant", "a3")
        llm = _LLM(chunks=["S"])
        mgr = _build_mgr(conversation=conv, llm=llm)
        # keep_recent_turns high → half-cap fallback puts the raw
        # boundary exactly ON the tool result (index 5 of 10).
        mgr.config.keep_recent_turns = 99
        await mgr._run_compact()
        assert mgr._compact_count == 1
        summary_inputs = "".join(str(messages) for messages, _kw in llm.calls)
        summarized, after = summary_inputs.split("the conversation goes on")
        assert "I will run bash now" in after
        assert "I will run bash now" not in summarized, (
            "announcement kept raw in the live zone must not ALSO be " "summarized"
        )
        final = [str(m.content) for m in conv.get_messages()]
        assert sum("I will run bash now" in c for c in final) == 1

    async def test_an_edit_while_the_input_is_built_is_not_summarized(
        self, monkeypatch
    ):
        conv = _build_conversation(n_user=10)
        router, llm = _Router(), _LLM(["S"])
        loop, loop_thread = asyncio.get_running_loop(), threading.get_ident()
        build = compact_module.summary_input

        async def edit():
            conv._messages[1].content = "EDITED while capturing"
            conv.append("user", "sent meanwhile")

        def build_during_an_edit(messages):
            assert threading.get_ident() != loop_thread
            asyncio.run_coroutine_threadsafe(edit(), loop).result(10)
            return build(messages)

        monkeypatch.setattr(compact_module, "summary_input", build_during_an_edit)
        mgr = _build_mgr(conversation=conv, llm=llm, router=router)
        await mgr._run_compact()
        [(request, _)] = llm.calls
        assert "[user]: u0" in request[1]["content"]
        assert "EDITED" not in request[1]["content"]
        assert "sent meanwhile" not in request[1]["content"]
        assert mgr._compact_count == 0
        assert conv.get_messages()[1].content == "EDITED while capturing"
        assert router.calls[-1][2]["reason"] == "conversation_changed"

    @pytest.mark.parametrize("first_capture_fails", [False, True])
    async def test_a_store_replaced_during_the_capture_is_read_with_its_own_ids(
        self, monkeypatch, first_capture_fails
    ):
        conv = _build_conversation(n_user=10)
        for message in conv.get_messages():
            message.metadata["event_id"] = "old"
        old, new = _Store(), _Store()
        seen = []
        capture = compact_module.capture_compact_metadata

        async def capture_during_a_handoff(store, name, agent, messages, *rest):
            seen.append((store, {m.metadata["event_id"] for m in messages}))
            if len(seen) == 1:
                for message in conv.get_messages():
                    message.metadata["event_id"] = "new"
                mgr._session_store = new
                if first_capture_fails:
                    raise RuntimeError("the old store closed")
            return await capture(store, name, agent, messages, *rest)

        monkeypatch.setattr(
            compact_module, "capture_compact_metadata", capture_during_a_handoff
        )
        mgr = _build_mgr(conversation=conv, llm=_LLM(["S"]), router=_Router())
        mgr._session_store = old
        await mgr._run_compact()
        assert seen == [(old, {"old"}), (new, {"new"})]
        assert mgr._compact_count == 1

    async def test_a_store_replaced_while_copying_never_gets_mixed_ids(
        self, monkeypatch
    ):
        conv = _build_conversation(n_user=10)
        for message in conv.get_messages():
            message.metadata["event_id"] = "old"
        old, new = _Store(), _Store()
        seen = []
        capture = compact_module.capture_compact_metadata
        copy = splice_module.deepcopy

        async def recorded_capture(store, name, agent, messages, *rest):
            seen.append((store, {m.metadata["event_id"] for m in messages}))
            return await capture(store, name, agent, messages, *rest)

        def copy_during_a_handoff(messages):
            copies = copy(messages)
            for message in conv.get_messages():
                message.metadata["event_id"] = "new"
            mgr._session_store = new
            return copies

        monkeypatch.setattr(splice_module, "_COPY_SLICE", 2)
        monkeypatch.setattr(splice_module, "deepcopy", copy_during_a_handoff)
        monkeypatch.setattr(
            compact_module, "capture_compact_metadata", recorded_capture
        )
        mgr = _build_mgr(conversation=conv, llm=_LLM(["S"]), router=_Router())
        mgr._session_store = old
        await mgr._run_compact()
        assert seen == [(old, {"old", "new"}), (new, {"new"})]
        assert mgr._compact_count == 1

    async def test_metadata_a_turn_updates_does_not_stop_the_splice(self):
        conv = _build_conversation(n_user=10)

        class _TaggingLLM(_LLM):
            async def chat(self, messages, **kwargs):
                conv._messages[1].metadata["event_id"] = 7
                yield "S"

        mgr = _build_mgr(conversation=conv, llm=_TaggingLLM(), router=_Router())
        await mgr._run_compact()
        assert mgr._compact_count == 1
        assert "[Previous context summary" in conv.get_messages()[1].content

    async def test_inplace_prefix_edit_aborts_splice(self):
        # An edit that rewrites a summarized message IN PLACE keeps
        # object identity — only a content comparison catches it.
        conv = _build_conversation(n_user=10)
        router = _Router()

        class _MutatingLLM(_LLM):
            async def chat(self, messages, **kwargs):
                conv._messages[1].content = "EDITED while summarizing"
                yield "S"

        mgr = _build_mgr(conversation=conv, llm=_MutatingLLM(), router=router)
        await mgr._run_compact()
        assert mgr._compact_count == 0
        contents = [str(m.content) for m in conv.get_messages()]
        assert "EDITED while summarizing" in contents, (
            "the in-place edit must survive — not be discarded under a "
            "summary generated from the old content"
        )
        terminals = [
            (k, (m or {}).get("reason"))
            for k, _msg, m in router.calls
            if k in ("compact_complete", "compact_skipped")
        ]
        assert terminals == [("compact_skipped", "conversation_changed")]

    def test_splice_preserves_inflight_tail_announcement(self):
        # The splice runs mid-turn: the live tail can end with an
        # assistant tool announcement whose results are still
        # executing. Pruning it orphans the results when they arrive.
        conv = _build_conversation(n_user=6)
        conv.append(
            "assistant",
            "",
            tool_calls=[
                {
                    "id": "pending_1",
                    "type": "function",
                    "function": {"name": "bash", "arguments": "{}"},
                }
            ],
        )
        msgs = conv.get_messages()
        boundary = 5
        mgr = _build_mgr(conversation=conv)
        assert (
            mgr._splice_conversation(
                conv, boundary, "S", expected_last=msgs[boundary - 1]
            )
            is True
        )
        tail = conv.get_messages()[-1]
        assert getattr(tail, "role", None) == "assistant"
        calls = getattr(tail, "tool_calls", None)
        assert (
            calls and calls[0]["id"] == "pending_1"
        ), "in-flight announcement must survive the splice"

    def test_splice_preserves_partially_answered_tail(self):
        # Two calls announced, one result landed, one still running —
        # the pending id must stay in the announcement's tool_calls.
        conv = _build_conversation(n_user=6)
        conv.append(
            "assistant",
            "",
            tool_calls=[
                {
                    "id": "done_1",
                    "type": "function",
                    "function": {"name": "bash", "arguments": "{}"},
                },
                {
                    "id": "pending_2",
                    "type": "function",
                    "function": {"name": "grep", "arguments": "{}"},
                },
            ],
        )
        conv.append("tool", "result", tool_call_id="done_1")
        msgs = conv.get_messages()
        boundary = 5
        mgr = _build_mgr(conversation=conv)
        assert (
            mgr._splice_conversation(
                conv, boundary, "S", expected_last=msgs[boundary - 1]
            )
            is True
        )
        announce = conv.get_messages()[-2]
        ids = {tc["id"] for tc in (getattr(announce, "tool_calls", None) or [])}
        assert ids == {"done_1", "pending_2"}

    async def test_persisted_snapshot_keeps_inflight_tail(self):
        # to_messages() re-sanitizes for the WIRE (correctly dropping
        # unanswered tool_calls) — the persisted snapshot must not, or
        # resume can't reconstruct the active native round.
        conv = _build_conversation(n_user=10)
        conv.append(
            "assistant",
            "",
            tool_calls=[
                {
                    "id": "pending_1",
                    "type": "function",
                    "function": {"name": "bash", "arguments": "{}"},
                }
            ],
        )
        store = _Store()
        mgr = _build_mgr(conversation=conv, llm=_LLM(chunks=["s"]), store=store)
        await mgr._run_compact()
        assert store.saved_conversations, "compact must persist a snapshot"
        _, saved = store.saved_conversations[-1]
        announced = [
            tc["id"]
            for m in saved
            if m.get("role") == "assistant" and m.get("tool_calls")
            for tc in m["tool_calls"]
        ]
        assert "pending_1" in announced

    async def test_replaced_conversation_aborts_without_success(self):
        # /clear or attach can swap controller.conversation while the
        # summarizer runs — the captured object must NOT be spliced,
        # persisted, or counted as a successful round.
        conv = _build_conversation(n_user=10)
        router = _Router()
        store = _Store()

        replacement = _build_conversation(n_user=2)
        mgr = _build_mgr(conversation=conv, router=router, store=store)

        class _SwappingLLM(_LLM):
            async def chat(self, messages, **kwargs):
                mgr._controller.conversation = replacement
                yield "s"

        mgr._llm = _SwappingLLM()
        await mgr._run_compact()
        assert mgr._compact_count == 0
        assert store.saved_conversations == []
        terminals = [
            (k, (m or {}).get("reason"))
            for k, _msg, m in router.calls
            if k in ("compact_complete", "compact_skipped")
        ]
        assert terminals == [("compact_skipped", "conversation_replaced")]
        # Neither object carries a summary splice.
        assert all(
            "Previous context summary" not in str(m.content)
            for m in conv.get_messages() + replacement.get_messages()
        )

    async def test_inplace_tool_call_id_edit_aborts_splice(self, monkeypatch):
        # The check must cover the CANONICAL message dict — a
        # role=tool message's ``tool_call_id`` is provider-relevant but
        # absent from (role, content, tool_calls); mutating it in place
        # must still abort the splice.
        conv = _build_conversation(n_user=10)
        conv._messages[2].tool_calls = [
            {
                "id": "orig_1",
                "type": "function",
                "function": {"name": "bash", "arguments": "{}"},
            },
            {
                "id": "unfinished_2",
                "type": "function",
                "function": {"name": "read", "arguments": "{}"},
            },
        ]
        conv._messages.insert(
            3, create_message("tool", "r", tool_call_id="orig_1", name="bash")
        )
        conv._messages[3].metadata = {
            "tool_result_phase": "pending",
            "nested": {"source": "original"},
        }
        conv._messages[2].extra_fields = {"reasoning": {"signature": "original"}}
        captured = []

        def record_summary_input(messages):
            captured.extend(messages)
            return format_messages_for_summary(messages)

        monkeypatch.setattr(
            compact_text, "format_messages_for_summary", record_summary_input
        )
        router = _Router()

        class _MutatingLLM(_LLM):
            async def chat(self, messages, **kwargs):
                conv._messages[3].tool_call_id = "swapped_1"
                yield "S"

        mgr = _build_mgr(conversation=conv, llm=_MutatingLLM(), router=router)
        boundary = mgr._compact_boundary(conv.get_messages())
        originals = conv.get_messages()[1:boundary]
        await mgr._run_compact()
        conv._messages[3].metadata["nested"]["source"] = "changed"
        conv._messages[2].tool_calls[0]["function"]["arguments"] = '{"changed": true}'
        conv._messages[2].extra_fields["reasoning"]["signature"] = "changed"
        assert len(captured) == boundary - 1
        assert all(
            detached is not original for detached, original in zip(captured, originals)
        )
        assert [call["id"] for call in captured[1].tool_calls] == [
            "orig_1",
            "unfinished_2",
        ]
        assert captured[1].tool_calls[0]["function"]["arguments"] == "{}"
        assert captured[1].extra_fields == {"reasoning": {"signature": "original"}}
        assert captured[2].tool_call_id == "orig_1"
        assert captured[2].name == "bash"
        assert captured[2].metadata == {
            "tool_result_phase": "pending",
            "nested": {"source": "original"},
        }
        assert mgr._compact_count == 0
        terminals = [
            (k, (m or {}).get("reason"))
            for k, _msg, m in router.calls
            if k in ("compact_complete", "compact_skipped")
        ]
        assert terminals == [("compact_skipped", "conversation_changed")]

    async def test_lease_acquired_when_caller_passes_none(self):
        conv = _build_conversation(n_user=10)
        mgr = _build_mgr(conversation=conv, llm=_LLM(chunks=["s"]))
        # Pre-acquire to block: lease=None path inside should bail.
        first = mgr._dispatch.try_acquire()
        try:
            await mgr._run_compact()
            # Did not run (already held).
            assert mgr._compact_count == 0
        finally:
            mgr._dispatch.release(first)


class TestCompactTerminalGuarantee:
    """Every started round must emit exactly one terminal
    (``compact_complete`` or ``compact_skipped``) — FE / TUI / rich CLI
    keep a "compacting…" indicator open until one lands."""

    @staticmethod
    def _terminals(router):
        return [
            (k, (m or {}).get("reason"))
            for k, _msg, m in router.calls
            if k in ("compact_complete", "compact_skipped")
        ]

    @staticmethod
    def _lifecycle(router):
        return [
            (kind, metadata["round"])
            for kind, _message, metadata in router.calls
            if kind in ("compact_start", "compact_complete", "compact_skipped")
        ]

    @pytest.mark.parametrize("via_manager", [False, True])
    async def test_cancel_before_entry_closes_start_and_allows_retry(self, via_manager):
        conv = _build_conversation(n_user=10)
        original = conv.get_messages()
        router, llm = _Router(), _LLM(chunks=["summary"])
        mgr = _build_mgr(conversation=conv, llm=llm, router=router)
        assert mgr.trigger_compact()
        task = mgr._compact_task
        if via_manager:
            await mgr.cancel()
        else:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        assert self._lifecycle(router) == [
            ("compact_start", 1),
            ("compact_skipped", 1),
        ]
        assert self._terminals(router) == [("compact_skipped", "cancelled")]
        assert conv.get_messages() == original
        assert llm.calls == []
        assert not mgr.is_compacting
        assert mgr._active_lease is None
        assert mgr._compact_task is None
        await mgr.cancel()
        assert len(self._terminals(router)) == 1
        assert mgr.trigger_compact()
        await mgr.wait_for_current()
        assert self._lifecycle(router) == [
            ("compact_start", 1),
            ("compact_skipped", 1),
            ("compact_start", 1),
            ("compact_complete", 1),
        ]
        assert mgr._compact_count == 1
        assert len(llm.calls) == 1
        assert not mgr.is_compacting

    @pytest.mark.parametrize("outcome", ["cancel", "error"])
    async def test_complete_is_terminal_before_flush_settles(self, outcome):
        entered, release = asyncio.Event(), asyncio.Event()
        router = _Router()

        class FlushStore(_Store):
            async def run(self, function, *args, **kwargs):
                if any(kind == "compact_complete" for kind, _, _ in router.calls):
                    entered.set()
                    await release.wait()
                    if outcome == "error":
                        raise OSError("flush failed")
                return function(*args, **kwargs)

        conv = _build_conversation(n_user=10)
        mgr = _build_mgr(
            conversation=conv,
            llm=_LLM(chunks=["summary"]),
            router=router,
            store=FlushStore(),
        )
        assert mgr.trigger_compact()
        task = mgr._compact_task
        try:
            await asyncio.wait_for(entered.wait(), 3)
            assert self._lifecycle(router) == [
                ("compact_start", 1),
                ("compact_complete", 1),
            ]
            assert mgr.is_compacting
            assert mgr._compact_count == 1
            if outcome == "cancel":
                await mgr.cancel()
            else:
                release.set()
                await task
            assert self._terminals(router) == [("compact_complete", None)]
            assert self._lifecycle(router) == [
                ("compact_start", 1),
                ("compact_complete", 1),
            ]
            assert "summary" in str(conv.get_messages()[1].content)
            assert not mgr.is_compacting
            assert mgr._active_lease is None
            assert mgr._compact_task is None
        finally:
            release.set()
            await asyncio.gather(task, return_exceptions=True)

    @pytest.mark.parametrize("started", [False, True])
    async def test_cancel_does_not_release_a_successor_started_before_it_resumes(
        self, started
    ):
        entered, release = asyncio.Event(), asyncio.Event()
        router = _Router()

        class BlockingLLM(_LLM):
            async def chat(self, messages, **kwargs):
                entered.set()
                await release.wait()
                yield "summary"

        mgr = _build_mgr(
            conversation=_build_conversation(n_user=10),
            llm=BlockingLLM(),
            router=router,
        )
        assert mgr.trigger_compact()
        task = mgr._compact_task
        successors = []

        def start_successor(_task):
            accepted = mgr.trigger_compact()
            successors.append((accepted, mgr._compact_task, mgr._active_lease))

        try:
            if started:
                await asyncio.wait_for(entered.wait(), 3)
            task.add_done_callback(start_successor)
            await mgr.cancel()
            accepted, successor, lease = successors[0]
            assert accepted
            assert mgr.is_compacting
            assert mgr._compact_task is successor
            assert mgr._active_lease is lease
            assert not mgr.trigger_compact()
            release.set()
            await successor
            assert self._lifecycle(router) == [
                ("compact_start", 1),
                ("compact_skipped", 1),
                ("compact_start", 1),
                ("compact_complete", 1),
            ]
            assert not mgr.is_compacting
            assert mgr._compact_count == 1
        finally:
            release.set()
            await asyncio.gather(
                task,
                *(entry[1] for entry in successors if entry[0]),
                return_exceptions=True,
            )

    async def test_success_emits_single_complete_terminal(self):
        conv = _build_conversation(n_user=10)
        router = _Router()
        mgr = _build_mgr(conversation=conv, llm=_LLM(chunks=["s"]), router=router)
        await mgr._run_compact()
        assert [k for k, _ in self._terminals(router)] == ["compact_complete"]

    async def test_insufficient_boundary_emits_skipped(self):
        conv = _build_conversation(n_user=1)
        router = _Router()
        mgr = _build_mgr(conversation=conv, llm=_LLM(), router=router)
        await mgr._run_compact()
        assert self._terminals(router) == [("compact_skipped", "nothing_to_compact")]

    async def test_summary_failure_emits_skipped(self):
        conv = _build_conversation(n_user=10)
        router = _Router()
        mgr = _build_mgr(
            conversation=conv, llm=_LLM(raises=RuntimeError("boom")), router=router
        )
        await mgr._run_compact()
        assert self._terminals(router) == [("compact_skipped", "summary_failed")]

    async def test_splice_race_emits_skipped(self):
        conv = _build_conversation(n_user=10)
        router = _Router()

        class _MutatingLLM(_LLM):
            async def chat(self, messages, **kwargs):
                conv._messages = conv._messages[:3]
                yield "s"

        mgr = _build_mgr(conversation=conv, llm=_MutatingLLM(), router=router)
        await mgr._run_compact()
        assert self._terminals(router) == [("compact_skipped", "conversation_changed")]

    async def test_cancel_emits_skipped(self):
        conv = _build_conversation(n_user=10)
        router = _Router()
        gate = asyncio.Event()

        class _BlockingLLM(_LLM):
            async def chat(self, messages, **kwargs):
                await gate.wait()
                yield "s"

        mgr = _build_mgr(conversation=conv, llm=_BlockingLLM(), router=router)
        task = asyncio.create_task(mgr._run_compact())
        await asyncio.sleep(0.05)
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        assert self._terminals(router) == [("compact_skipped", "cancelled")]

    async def test_plugin_veto_emits_skipped(self):
        conv = _build_conversation(n_user=10)
        router = _Router()
        mgr = _build_mgr(
            conversation=conv,
            llm=_LLM(),
            router=router,
            plugins=_Plugins(proceed=False),
        )
        await mgr._run_compact()
        assert self._terminals(router) == [("compact_skipped", "plugin_veto")]


# ── sealed conversation (abandoned compaction after shutdown) ────


def _issue_604_conversation():
    conv = Conversation()
    for role, body in [
        ("system", "SYSTEM"),
        ("user", "OLD_REQUEST"),
        ("assistant", "OLD_ANSWER"),
        ("user", "NEW_REQUEST"),
        ("assistant", "NEW_ANSWER"),
    ]:
        conv.append(role, body)
    return conv


class TestSealedConversationGuard:
    """A compaction abandoned by a bounded shutdown must neither splice
    nor persist the conversation that shutdown sealed."""

    @staticmethod
    def _terminals(router):
        return [
            (k, (m or {}).get("reason"))
            for k, _msg, m in router.calls
            if k in ("compact_complete", "compact_skipped")
        ]

    def test_splice_rejects_sealed_conversation_untouched(self):
        conv = _issue_604_conversation()
        before = [(m.role, m.content) for m in conv.get_messages()]
        metadata_before = (conv._metadata.message_count, conv._metadata.total_chars)
        conv.seal()
        with pytest.raises(ConversationSealedError):
            splice_conversation(conv, 3, "ABANDONED_SUMMARY", 1)
        assert conv.sealed
        assert [(m.role, m.content) for m in conv.get_messages()] == before
        assert (
            conv._metadata.message_count,
            conv._metadata.total_chars,
        ) == metadata_before

    def test_splice_is_all_or_nothing_when_building_fails(self, monkeypatch):
        conv = _issue_604_conversation()
        before = conv.get_messages()

        def broken_create_message(*args, **kwargs):
            raise RuntimeError("summary message build failed")

        monkeypatch.setattr(splice_module, "create_message", broken_create_message)
        with pytest.raises(RuntimeError):
            splice_conversation(conv, 3, "SUMMARY", 1)
        assert conv.get_messages() == before
        assert conv._metadata.message_count == len(before)

    def test_unsealed_splice_still_applies(self):
        conv = _issue_604_conversation()
        conv.seal()
        conv.unseal()
        assert splice_conversation(conv, 3, "SUMMARY", 1)
        assert [m.content for m in conv.get_messages()][2:] == [
            "NEW_REQUEST",
            "NEW_ANSWER",
        ]
        assert "SUMMARY" in conv.get_messages()[1].content

    async def test_persist_refuses_sealed_conversation(self, tmp_path):
        store = SessionStore(tmp_path / "sealed.kohakutr")
        try:
            conv = _issue_604_conversation()
            agent = types.SimpleNamespace(
                _turn_index=1, _branch_id=1, _parent_branch_path=[]
            )
            conv.seal()
            with pytest.raises(ConversationSealedError):
                await persist_compacted_async(store, "alice", agent, conv, 1, 10.0)
            assert store.load_conversation("alice") is None
            assert store.load_branch_snapshot("alice", {1: 1}) is None
        finally:
            store.close()

    async def test_persist_refuses_seal_landing_while_queued(
        self, tmp_path, monkeypatch
    ):
        store = SessionStore(tmp_path / "queued.kohakutr")
        entered, release = asyncio.Event(), asyncio.Event()
        original_run = store.run

        async def gated_run(fn, *args, **kwargs):
            entered.set()
            await release.wait()
            return await original_run(fn, *args, **kwargs)

        monkeypatch.setattr(store, "run", gated_run)
        conv = _issue_604_conversation()
        agent = types.SimpleNamespace(
            _turn_index=1, _branch_id=1, _parent_branch_path=[]
        )
        task = asyncio.create_task(
            persist_compacted_async(store, "alice", agent, conv, 1, 10.0)
        )
        try:
            await asyncio.wait_for(entered.wait(), 3)
            conv.seal()
            release.set()
            with pytest.raises(ConversationSealedError):
                await task
            assert store.load_conversation("alice") is None
            assert store.load_branch_snapshot("alice", {1: 1}) is None
        finally:
            release.set()
            await asyncio.gather(task, return_exceptions=True)
            store.close()

    async def test_seal_during_cancel_suppressing_summary_abandons_round(self):
        """Issue #604: shutdown cancels the round, the summarizer swallows
        the cancellation, the deadline seals the conversation, and the
        summarizer then finishes."""
        entered, release = asyncio.Event(), asyncio.Event()

        class StubbornLLM(_LLM):
            async def chat(self, messages, **kwargs):
                self.calls.append((messages, kwargs))
                entered.set()
                while not release.is_set():
                    try:
                        await release.wait()
                    except asyncio.CancelledError:
                        continue
                yield "ABANDONED_SUMMARY"

        conv = _build_conversation(n_user=10)
        before = conv.snapshot_messages()
        router, store, plugins = _Router(), _Store(), _Plugins()
        mgr = _build_mgr(
            conversation=conv,
            llm=StubbornLLM(),
            router=router,
            store=store,
            plugins=plugins,
        )
        assert mgr.trigger_compact()
        task = mgr._compact_task
        try:
            await asyncio.wait_for(entered.wait(), 3)
            task.cancel()
            await asyncio.sleep(0)
            conv.seal()
            release.set()
            await asyncio.wait_for(task, 3)
        finally:
            release.set()
            await asyncio.gather(task, return_exceptions=True)
        assert conv.snapshot_messages() == before
        assert "ABANDONED_SUMMARY" not in str(before)
        assert store.saved_conversations == []
        assert store.saved_state_calls == []
        assert self._terminals(router) == [("compact_skipped", "sealed")]
        assert [hook for hook, _ in plugins.notify_calls] == []
        assert mgr._compact_count == 0
        assert not mgr.is_compacting
        assert mgr._active_lease is None
        assert mgr._compact_task is None

        conv.unseal()
        release.clear()
        mgr._llm = _LLM(chunks=["FRESH_SUMMARY"])
        assert mgr.trigger_compact()
        await mgr.wait_for_current()
        assert mgr._compact_count == 1
        assert "FRESH_SUMMARY" in conv.get_messages()[1].content
        assert store.saved_conversations

    async def test_seal_during_post_splice_flush_skips_snapshot(self):
        entered, release = asyncio.Event(), asyncio.Event()
        router = _Router()

        class FlushStore(_Store):
            async def run(self, function, *args, **kwargs):
                if any(kind == "compact_complete" for kind, _, _ in router.calls):
                    entered.set()
                    await release.wait()
                return function(*args, **kwargs)

        conv = _build_conversation(n_user=10)
        store, plugins = FlushStore(), _Plugins()
        mgr = _build_mgr(
            conversation=conv,
            llm=_LLM(chunks=["summary"]),
            router=router,
            store=store,
            plugins=plugins,
        )
        assert mgr.trigger_compact()
        task = mgr._compact_task
        try:
            await asyncio.wait_for(entered.wait(), 3)
            spliced = conv.snapshot_messages()
            conv.seal()
            release.set()
            await asyncio.wait_for(task, 3)
        finally:
            release.set()
            await asyncio.gather(task, return_exceptions=True)
        assert conv.snapshot_messages() == spliced
        assert store.saved_conversations == []
        assert store.saved_state_calls == []
        assert self._terminals(router) == [("compact_complete", None)]
        assert [hook for hook, _ in plugins.notify_calls] == []
        assert not mgr.is_compacting
        assert mgr._active_lease is None
        assert mgr._compact_task is None


# ── cancel ───────────────────────────────────────────────────────


class TestCancel:
    async def test_cancel_pending_task(self):
        mgr = CompactManager()

        async def slow():
            await asyncio.sleep(10)

        mgr._compact_task = asyncio.create_task(slow())
        await asyncio.sleep(0.01)
        await mgr.cancel()
        assert mgr._compact_task is None

    async def test_cancel_idle(self):
        mgr = CompactManager()
        # No active task — must not crash.
        await mgr.cancel()


class TestCancelCompaction:
    async def test_idle_when_no_round_runs(self):
        mgr = _build_mgr(conversation=_build_conversation())
        assert await mgr.cancel_compaction() == "idle"

    async def test_cancelled_before_splice_and_waiter_settles(self):
        """cancel_compaction stops a running round; a waiter on it returns.

        The waiter must settle even though the round was cancelled by the
        manager — and a SECOND genuine cancellation of a later waiter must
        still re-raise (no sticky cancel flag)."""
        conv = _build_conversation(n_user=10)
        router, llm = _Router(), _LLM(chunks=["summary"], chunk_delay=0.05)
        mgr = _build_mgr(conversation=conv, llm=llm, router=router)
        assert mgr.trigger_compact()
        task = mgr._compact_task
        waiter = asyncio.ensure_future(mgr.wait_for_current())
        await asyncio.sleep(0)
        assert await mgr.cancel_compaction() == "cancelled"
        await asyncio.wait_for(waiter, timeout=5)
        assert task.cancelled() or task.done()
        assert mgr._compact_task is None
        # The sticky-flag regression: a genuine cancellation of a waiter on
        # a LATER round re-raises instead of being swallowed.
        assert mgr.trigger_compact()
        waiter2 = asyncio.ensure_future(mgr.wait_for_current())
        await asyncio.sleep(0)
        waiter2.cancel()
        with pytest.raises(asyncio.CancelledError):
            await waiter2
        await mgr.cancel()

    async def test_compaction_finishing_once_splice_starts(self):
        conv = _build_conversation(n_user=10)
        mgr = _build_mgr(
            conversation=conv,
            llm=_LLM(chunks=["summary"], chunk_delay=0.05),
            router=_Router(),
        )
        assert mgr.trigger_compact()
        mgr._splicing = True
        with pytest.raises(HistoryMutationConflictError) as excinfo:
            await mgr.cancel_compaction()
        assert excinfo.value.code == "compaction_finishing"
        mgr._splicing = False
        await mgr.cancel()


class TestRunCompactEmptyCompactZone:
    async def test_empty_compact_messages_short_circuits(self):
        """Smoke-test the defensive ``if not compact_messages`` guard.

        The branch is unreachable through normal flow (``boundary <= 1`` is
        caught first), so force ``_compact_boundary`` to a value that passes
        the outer guard and still slices a non-empty compact zone.
        """
        conv = _build_conversation(n_user=10)
        mgr = _build_mgr(conversation=conv, llm=_LLM())

        def fake_boundary(messages):
            return 2

        mgr._compact_boundary = fake_boundary
        await mgr._run_compact()


class TestRunCompactSaveFailures:
    async def test_save_conversation_failure_swallowed(self):
        conv = _build_conversation(n_user=10)
        store = _Store()

        def boom(*a, **kw):
            raise RuntimeError("disk full")

        store.save_conversation = boom
        router = _Router()
        mgr = _build_mgr(
            conversation=conv,
            llm=_LLM(chunks=["summary"]),
            router=router,
            store=store,
        )
        await mgr._run_compact()
        # Compaction still succeeded (save failure swallowed).
        assert mgr._compact_count == 1

    async def test_save_state_failure_swallowed(self):
        conv = _build_conversation(n_user=10)
        store = _Store()

        def boom(*a, **kw):
            raise RuntimeError("state save failed")

        store.save_state = boom
        store.events = [{"event_id": 1}]
        router = _Router()
        mgr = _build_mgr(
            conversation=conv,
            llm=_LLM(chunks=["summary"]),
            router=router,
            store=store,
        )
        await mgr._run_compact()
        # Still counted as a successful round.
        assert mgr._compact_count == 1


class TestRunCompactCancelled:
    async def test_cancelled_during_run(self):
        """asyncio.CancelledError inside _run_compact is logged and
        the cleanup runs (lines 423-426)."""
        conv = _build_conversation(n_user=10)

        class _CancelLLM:
            calls = 0

            async def chat(self, messages, **kwargs):
                if False:
                    yield ""  # never
                raise asyncio.CancelledError()

        mgr = _build_mgr(conversation=conv, llm=_CancelLLM())
        # Run directly — the CancelledError handler swallows it.
        await mgr._run_compact()
        # No successful compact (cancelled).
        assert mgr._compact_count == 0


class TestRunCompactGenericException:
    async def test_outer_exception_swallowed(self):
        """A generic exception bubbling from inside the try is caught
        and logged (lines 425-426)."""
        conv = _build_conversation(n_user=10)

        class _BadLLM:
            async def chat(self, messages, **kwargs):
                if False:
                    yield ""
                raise RuntimeError("provider crash")

        router = _Router()
        # Make _summarize succeed but force an error elsewhere.
        mgr = _build_mgr(conversation=conv, llm=_BadLLM(), router=router)
        await mgr._run_compact()
        # Compaction failed but no exception escaped.
        assert mgr._compact_count == 0


# ── compact companion: elide live-zone tool results ─────────────


class TestCompactElidesLiveZone:
    async def test_compact_elides_stale_tool_results_keeps_latest(self):
        # Compact summarizes the compact zone but leaves the live zone
        # untouched; elide (the compact companion) must stub stale tool
        # results there so the post-compact prompt actually drops below
        # the threshold. The latest round stays verbatim.
        from kohakuterrarium.core.conversation.elide import ELISION_MARKER

        conv = Conversation()
        conv.append("system", "sys")
        big = "Z" * 1000  # > MIN_ELIDABLE_CHARS
        for i in range(10):
            conv.append("user", f"q{i}")
            conv.append(
                "assistant",
                f"a{i}",
                tool_calls=[
                    {"id": f"c{i}", "function": {"name": "read", "arguments": "{}"}}
                ],
            )
            conv.append("tool", f"tool-result-{i} " + big, tool_call_id=f"c{i}")

        mgr = _build_mgr(conversation=conv, llm=_LLM(chunks=["S"]))
        await mgr._run_compact()
        assert mgr._compact_count == 1

        messages = conv.get_messages()
        # The compact zone became a summary.
        assert any(m.role == "assistant" and "S" in (m.content or "") for m in messages)
        # Stale live-zone tool results were stubbed.
        elided = [
            m
            for m in messages
            if m.role == "tool" and ELISION_MARKER in (m.content or "")
        ]
        assert elided, "expected stale tool results to be elided after compact"
        # The latest round's tool result is still verbatim.
        assert any(
            m.role == "tool" and f"tool-result-9 {big}" == m.content for m in messages
        )

    async def test_compact_skips_elide_when_disabled(self):
        conv = Conversation()
        conv.append("system", "sys")
        big = "Z" * 1000
        for i in range(10):
            conv.append("user", f"q{i}")
            conv.append(
                "assistant",
                f"a{i}",
                tool_calls=[
                    {"id": f"c{i}", "function": {"name": "read", "arguments": "{}"}}
                ],
            )
            conv.append("tool", f"tool-result-{i} " + big, tool_call_id=f"c{i}")

        mgr = _build_mgr(conversation=conv, llm=_LLM(chunks=["S"]))
        # Controller config present and elide explicitly disabled.
        from types import SimpleNamespace

        mgr._controller = SimpleNamespace(
            conversation=conv,
            config=SimpleNamespace(elide_tool_results=False),
        )
        await mgr._run_compact()

        from kohakuterrarium.core.conversation.elide import ELISION_MARKER

        assert not any(
            m.role == "tool" and ELISION_MARKER in (m.content or "")
            for m in conv.get_messages()
        )


# ── P2: branch-aware compact metadata ────────────────────────────


class TestBranchAwareCompactMetadata:
    def test_current_path_expands_agent_branch_path(self):
        from types import SimpleNamespace

        mgr = CompactManager()
        mgr._agent = SimpleNamespace(
            _parent_branch_path=[(1, 1), (2, 2)],
            _turn_index=3,
            _branch_id=2,
        )
        assert current_path(mgr._agent) == {(1, 1), (2, 2), (3, 2)}

    def test_current_path_empty_without_agent(self):
        mgr = CompactManager()
        assert current_path(mgr._agent) == set()

    def test_compute_replaced_range_covers_path_turns_only(self):
        events = [
            # common ancestor turn1-b1 (one copy, shared by all branches)
            {"event_id": 1, "type": "user_message", "turn_index": 1, "branch_id": 1},
            {"event_id": 2, "type": "text_chunk", "turn_index": 1, "branch_id": 1},
            # sibling branch (branch 1) specific turns - ignored
            {"event_id": 3, "type": "user_message", "turn_index": 2, "branch_id": 1},
            {"event_id": 4, "type": "text_chunk", "turn_index": 2, "branch_id": 1},
            {"event_id": 5, "type": "user_message", "turn_index": 3, "branch_id": 1},
            {"event_id": 6, "type": "text_chunk", "turn_index": 3, "branch_id": 1},
            # branch 2 specific turns: turn2-b2, turn3-b2
            {"event_id": 7, "type": "user_message", "turn_index": 2, "branch_id": 2},
            {"event_id": 8, "type": "text_chunk", "turn_index": 2, "branch_id": 2},
            {"event_id": 9, "type": "user_message", "turn_index": 3, "branch_id": 2},
            {"event_id": 10, "type": "text_chunk", "turn_index": 3, "branch_id": 2},
        ]
        path = {(1, 1), (2, 2), (3, 2)}
        # keep turn3 -> cover turn1-b1 (1,2) + turn2-b2 (7,8) = events 1..8
        assert compute_replaced_range(events, 1, path) == (1, 8)
        # keep turn2+turn3 -> cover turn1-b1 only = events 1..2
        assert compute_replaced_range(events, 2, path) == (1, 2)

    def test_compute_replaced_range_none_when_all_live(self):
        events = [
            {"event_id": 5, "type": "user_message", "turn_index": 1, "branch_id": 1},
        ]
        path = {(1, 1)}
        assert compute_replaced_range(events, 1, path) is None

    def test_compute_replaced_range_none_without_path(self):
        events = [
            {"event_id": 5, "type": "user_message", "turn_index": 1, "branch_id": 1},
        ]
        assert compute_replaced_range(events, 1, set()) is None


class TestComputeReplacedRangeDedupe:
    def test_duplicate_last_turn_does_not_shift_first_live(self):
        events = [
            {"event_id": 1, "type": "user_message", "turn_index": 1, "branch_id": 1},
            {"event_id": 2, "type": "text_chunk", "turn_index": 1, "branch_id": 1},
            {"event_id": 3, "type": "user_message", "turn_index": 2, "branch_id": 1},
            {"event_id": 4, "type": "user_message", "turn_index": 2, "branch_id": 2},
            {"event_id": 5, "type": "text_chunk", "turn_index": 2, "branch_id": 2},
            {"event_id": 6, "type": "user_message", "turn_index": 3, "branch_id": 2},
            {"event_id": 7, "type": "user_message", "turn_index": 3, "branch_id": 2},
            {"event_id": 8, "type": "text_chunk", "turn_index": 3, "branch_id": 2},
        ]
        path = {(1, 1), (2, 2), (3, 2)}
        # keep 2 live turns (turn2, turn3) -> cover turn1 only
        assert compute_replaced_range(events, 2, path) == (1, 2)


class TestCurrentPathResilience:
    def test_tolerates_malformed_parent_path(self):
        from types import SimpleNamespace
        from kohakuterrarium.core.compact.branch import current_path

        agent = SimpleNamespace(
            _parent_branch_path=[1, [], [1], [1, 2], "ab"],
            _turn_index=2,
            _branch_id=1,
        )
        # malformed entries skipped; valid [1,2] + current (2,1) kept
        assert current_path(agent) == {(1, 2), (2, 1)}


class TestTagSnapshotBranch:
    async def test_checkpoint_covers_events_still_waiting_to_be_written(self, tmp_path):
        """The conversation is ahead of the log while the store is busy."""
        store = SessionStore(tmp_path / "busy.kohakutr")
        writes_go_on = threading.Event()
        agent = types.SimpleNamespace(
            _turn_index=1, _branch_id=1, _parent_branch_path=[]
        )

        def record(event_type):
            return store.submit(
                store.append_event, "alice", event_type, {}, turn_index=1, branch_id=1
            )

        try:
            record("user_message").result()
            store.submit(writes_go_on.wait)
            covered = record("assistant_round_start")
            saved = asyncio.create_task(
                persist_compacted_async(
                    store, "alice", agent, _build_conversation(n_user=1), 1, 10.0
                )
            )
            await asyncio.sleep(0)
            later = record("text_chunk")
            assert not saved.done()
            writes_go_on.set()
            await saved
            checkpoint = store.load_branch_snapshot("alice", {1: 1})
            assert checkpoint["watermark"] == covered.result()[1] < later.result()[1]
        finally:
            writes_go_on.set()
            store.close()

    async def test_compact_checkpoint_captures_messages_path_and_watermark_before_store_wait(
        self, tmp_path, monkeypatch
    ):
        store = SessionStore(tmp_path / "frozen.kohakutr")
        entered, release = asyncio.Event(), asyncio.Event()
        original_run = store.run

        async def gated_run(fn, *args, **kwargs):
            entered.set()
            await release.wait()
            return await original_run(fn, *args, **kwargs)

        monkeypatch.setattr(store, "run", gated_run)
        conv = _build_conversation(n_user=1)
        conv.get_messages()[1].metadata.update(turn_index=1, branch_id=1)
        agent = types.SimpleNamespace(
            _turn_index=1, _branch_id=1, _parent_branch_path=[]
        )
        store.append_event(
            "alice", "user_message", {"content": "u0"}, turn_index=1, branch_id=1
        )
        watermark = store.max_event_id("alice")
        task = asyncio.create_task(
            persist_compacted_async(store, "alice", agent, conv, 2, 10.0)
        )
        try:
            await asyncio.wait_for(entered.wait(), 3)
            agent._parent_branch_path.append((1, 1))
            agent._turn_index = 2
            conv.append("user", "later", metadata={"turn_index": 2, "branch_id": 1})
            store.append_event(
                "alice",
                "user_message",
                {"content": "later"},
                turn_index=2,
                branch_id=1,
                parent_branch_path=[(1, 1)],
            )
            extra_reads = []

            def unexpected_scan(*args, **kwargs):
                extra_reads.append(args)
                raise AssertionError(
                    "Checkpoint counters must not rescan the event log"
                )

            monkeypatch.setattr(store, "get_events", unexpected_scan)
            release.set()
            await task
            assert extra_reads == []
            record = store.load_branch_snapshot("alice", {1: 1})
            assert record["path"] == [[1, 1]] and record["watermark"] == watermark
            assert [
                m["content"] for m in record["messages"] if m["role"] == "user"
            ] == ["u0"]
            assert record["compact_state"] == {
                "compact_count": 2,
                "last_compact_time": 10.0,
            }
        finally:
            release.set()
            await task
            store.close()

    def _store_and_agent(self, turn=3, branch=2, path=None):
        from types import SimpleNamespace

        store = _Store()
        agent = SimpleNamespace(
            _turn_index=turn,
            _branch_id=branch,
            _parent_branch_path=path or [(1, 1), (2, 2)],
        )
        return store, agent

    def test_persists_tag_when_branch_valid(self):
        from kohakuterrarium.core.compact.branch import tag_snapshot_branch

        store, agent = self._store_and_agent()
        tag_snapshot_branch(store, agent, "alice")
        assert store.state["alice:snapshot_branch"]["branch_id"] == 2

    def test_skips_tag_when_branch_id_invalid(self):
        from kohakuterrarium.core.compact.branch import tag_snapshot_branch

        for bad_branch in (None, 0, -1, "2"):
            store, agent = self._store_and_agent(branch=bad_branch)
            tag_snapshot_branch(store, agent, "alice")
            assert "alice:snapshot_branch" not in store.state

    def test_skips_tag_when_turn_index_invalid(self):
        from kohakuterrarium.core.compact.branch import tag_snapshot_branch

        for bad_turn in (None, 0, -1):
            store, agent = self._store_and_agent(turn=bad_turn)
            tag_snapshot_branch(store, agent, "alice")
            assert "alice:snapshot_branch" not in store.state

    def test_clears_stale_tag_when_branch_invalid(self):
        # persist_compacted rewrites the snapshot regardless; a stale tag from
        # a prior run must be cleared when the current branch state is
        # invalid, otherwise resume trusts a branch that no longer matches.
        from kohakuterrarium.core.compact.branch import tag_snapshot_branch

        for bad in (None, 0, -1, "2"):
            store, agent = self._store_and_agent(branch=bad)
            store.state["alice:snapshot_branch"] = {
                "turn_index": 5,
                "branch_id": 5,
            }
            tag_snapshot_branch(store, agent, "alice")
            assert "alice:snapshot_branch" not in store.state


class TestCompactCompleteReplacedRange:
    async def test_replaced_range_uses_turn_window_not_message_count(self):
        """compact_complete carries a replaced range replay can use.

        Regression: compact.py passed ``count_keep_messages()`` — a MESSAGE
        count — while ``compute_replaced_range()`` interprets its argument as
        the number of USER TURNS to keep. With 14 turns the 17-message window
        made the range vanish (``compact_complete`` unreplayable); the
        configured 8-turn window must produce (1, 12).
        """
        from types import SimpleNamespace

        conv = _build_conversation(n_user=14)
        store = _Store()
        store.events = []
        eid = 0
        for turn in range(1, 15):
            eid += 1
            store.events.append(
                {
                    "event_id": eid,
                    "type": "user_message",
                    "turn_index": turn,
                    "branch_id": 1,
                }
            )
            eid += 1
            store.events.append(
                {
                    "event_id": eid,
                    "type": "text_chunk",
                    "turn_index": turn,
                    "branch_id": 1,
                }
            )
        router = _Router()
        mgr = _build_mgr(
            conversation=conv,
            llm=_LLM(chunks=["summary"]),
            router=router,
            store=store,
        )
        mgr._agent = SimpleNamespace(
            _parent_branch_path=[(t, 1) for t in range(1, 14)],
            _turn_index=14,
            _branch_id=1,
        )
        await mgr._run_compact()
        complete = [c for c in router.calls if c[0] == "compact_complete"]
        assert len(complete) == 1
        metadata = complete[0][2]
        # DEFAULT_KEEP_RECENT=8 keeps turns 7..14 live; turns 1..6
        # (events 1..12) are replaced by the summary.
        assert metadata.get("replaced_from_event_id") == 1
        assert metadata.get("replaced_to_event_id") == 12
