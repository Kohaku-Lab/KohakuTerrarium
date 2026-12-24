"""Which events a summary stands for, and the checkpoint of a compacted branch."""

import asyncio
import threading
import types

import pytest

from kohakuterrarium.core.compact.branch import (
    compact_rule_from_event,
    compute_replaced_range,
    current_path,
    job_origin_pairs,
    persist_compacted,
    summary_result_event_ids,
    summary_source_path,
)
from kohakuterrarium.core.conversation.conversation import Conversation
from kohakuterrarium.errors import ConversationSealedError
from kohakuterrarium.llm.message import create_message
from kohakuterrarium.session.store import SessionStore


def _conversation():
    conv = Conversation()
    for role, text in (("system", "sys"), ("user", "u0"), ("assistant", "a0")):
        conv.append(role, text)
    return conv


@pytest.mark.parametrize("unknown", [False, True])
def test_summary_inherits_only_proven_inputs(unknown):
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


def test_consumed_result_ids_keep_call_ownership_and_leave_later_result():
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


def test_current_path_expands_agent_branch_path():
    agent = types.SimpleNamespace(
        _parent_branch_path=[(1, 1), (2, 2)],
        _turn_index=3,
        _branch_id=2,
    )
    assert current_path(agent) == {(1, 1), (2, 2), (3, 2)}


def test_tolerates_malformed_parent_path():
    agent = types.SimpleNamespace(
        _parent_branch_path=[1, [], [1], [1, 2], "ab"],
        _turn_index=2,
        _branch_id=1,
    )
    # malformed entries skipped; valid [1,2] + current (2,1) kept
    assert current_path(agent) == {(1, 2), (2, 1)}


def test_compute_replaced_range_covers_path_turns_only():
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


def test_duplicate_last_turn_does_not_shift_first_live():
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


async def test_persist_refuses_seal_landing_while_queued(tmp_path, monkeypatch):
    store = SessionStore(tmp_path / "queued.kohakutr")
    entered, release = asyncio.Event(), asyncio.Event()
    original_run = store.run

    async def gated_run(fn, *args, **kwargs):
        entered.set()
        await release.wait()
        return await original_run(fn, *args, **kwargs)

    monkeypatch.setattr(store, "run", gated_run)
    conv = _conversation()
    agent = types.SimpleNamespace(_turn_index=1, _branch_id=1, _parent_branch_path=[])
    task = asyncio.create_task(persist_compacted(store, "alice", agent, conv, 1, 10.0))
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


async def test_checkpoint_covers_events_still_waiting_to_be_written(tmp_path):
    """The conversation is ahead of the log while the store is busy."""
    store = SessionStore(tmp_path / "busy.kohakutr")
    writes_go_on = threading.Event()
    agent = types.SimpleNamespace(_turn_index=1, _branch_id=1, _parent_branch_path=[])

    def record(event_type):
        return store.submit(
            store.append_event, "alice", event_type, {}, turn_index=1, branch_id=1
        )

    try:
        record("user_message").result()
        store.submit(writes_go_on.wait)
        covered = record("assistant_round_start")
        saved = asyncio.create_task(
            persist_compacted(store, "alice", agent, _conversation(), 1, 10.0)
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
    tmp_path, monkeypatch
):
    store = SessionStore(tmp_path / "frozen.kohakutr")
    entered, release = asyncio.Event(), asyncio.Event()
    original_run = store.run

    async def gated_run(fn, *args, **kwargs):
        entered.set()
        await release.wait()
        return await original_run(fn, *args, **kwargs)

    monkeypatch.setattr(store, "run", gated_run)
    conv = _conversation()
    conv.get_messages()[1].metadata.update(turn_index=1, branch_id=1)
    agent = types.SimpleNamespace(_turn_index=1, _branch_id=1, _parent_branch_path=[])
    store.append_event(
        "alice", "user_message", {"content": "u0"}, turn_index=1, branch_id=1
    )
    watermark = store.max_event_id("alice")
    task = asyncio.create_task(persist_compacted(store, "alice", agent, conv, 2, 10.0))
    try:
        await asyncio.wait_for(entered.wait(), 3)
        agent._parent_branch_path.append((1, 1))
        agent._turn_index = 2
        conv.append("user", "later", metadata={"turn_index": 2, "branch_id": 1})
        store.submit(
            store.append_event,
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
            raise AssertionError("Checkpoint counters must not rescan the event log")

        monkeypatch.setattr(store, "get_events", unexpected_scan)
        release.set()
        await task
        assert extra_reads == []
        record = store.load_branch_snapshot("alice", {1: 1})
        assert record["path"] == [[1, 1]] and record["watermark"] == watermark
        assert [m["content"] for m in record["messages"] if m["role"] == "user"] == [
            "u0"
        ]
        assert record["compact_state"] == {
            "compact_count": 2,
            "last_compact_time": 10.0,
        }
    finally:
        release.set()
        await task
        store.close()
