"""Checkpoint selection and dependency-safe prefix reconstruction tests."""

import copy
from pathlib import Path

import pytest

from tests.helpers.sessions.older_conversations import save_checkpoint
from kohakuterrarium.session.conversation.older import checkpoint as snapshot_history
from kohakuterrarium.session.history.settled import (
    replay_with_settled_tools,
    snapshot_needs_settled_tool_replay,
)
from kohakuterrarium.session.conversation.older.checkpoint import prepare_snapshot
from kohakuterrarium.session.store.records.conversation.snapshot import load_records
from kohakuterrarium.session.store import SessionStore

_EVENTS = [
    {
        "event_id": 1,
        "type": "user_message",
        "content": "raw_u1",
        "turn_index": 1,
        "branch_id": 1,
    },
    {
        "event_id": 2,
        "type": "text",
        "content": "raw_a1",
        "turn_index": 1,
        "branch_id": 1,
    },
    {
        "event_id": 3,
        "type": "user_message",
        "content": "raw_u2_a",
        "turn_index": 2,
        "branch_id": 1,
        "parent_branch_path": [[1, 1]],
    },
    {
        "event_id": 4,
        "type": "text",
        "content": "raw_a2_a",
        "turn_index": 2,
        "branch_id": 1,
        "parent_branch_path": [[1, 1]],
    },
    {
        "event_id": 5,
        "type": "user_message",
        "content": "raw_u2_b",
        "turn_index": 2,
        "branch_id": 2,
        "parent_branch_path": [[1, 1]],
    },
    {
        "event_id": 6,
        "type": "text",
        "content": "raw_a2_b",
        "turn_index": 2,
        "branch_id": 2,
        "parent_branch_path": [[1, 1]],
    },
]

_CONSUMED_EVENTS = _EVENTS + [
    {
        "event_id": 7,
        "type": "tool_call",
        "call_id": "ancestor",
        "name": "echo",
        "args": {},
        "turn_index": 1,
        "branch_id": 1,
    },
    {
        "event_id": 8,
        "type": "tool_result",
        "call_id": "ancestor",
        "name": "echo",
        "output": "old inherited result",
        "turn_index": 2,
        "branch_id": 2,
        "parent_branch_path": [[1, 1]],
    },
]

_CONTINUED_EVENTS = _CONSUMED_EVENTS + [
    {
        "event_id": 9,
        "type": "user_message",
        "content": "NEW1",
        "turn_index": 3,
        "branch_id": 1,
        "parent_branch_path": [[1, 1], [2, 1]],
    },
    {
        "event_id": 10,
        "type": "text_chunk",
        "content": "new answer",
        "turn_index": 3,
        "branch_id": 1,
        "parent_branch_path": [[1, 1], [2, 1]],
    },
    {
        "event_id": 11,
        "type": "user_message",
        "content": "NEW2",
        "turn_index": 4,
        "branch_id": 1,
        "parent_branch_path": [[1, 1], [2, 1], [3, 1]],
    },
]

_LATER_TOOL_EVENTS = _CONTINUED_EVENTS + [
    {
        "event_id": 12,
        "type": "tool_call",
        "call_id": "newjob",
        "name": "echo",
        "args": {},
        "turn_index": 3,
        "branch_id": 1,
        "parent_branch_path": [[1, 1], [2, 1]],
    },
    {
        "event_id": 13,
        "type": "tool_result",
        "call_id": "newjob",
        "name": "echo",
        "output": "new final result",
        "turn_index": 4,
        "branch_id": 2,
        "parent_branch_path": [[1, 1], [2, 1], [3, 1]],
    },
]

_TARGET_JOB_EVENTS = _LATER_TOOL_EVENTS + [
    {
        "event_id": 14,
        "type": "tool_call",
        "call_id": "target-job",
        "name": "echo",
        "args": {},
        "turn_index": 4,
        "branch_id": 1,
        "parent_branch_path": [[1, 1], [2, 1], [3, 1]],
    },
    {
        "event_id": 15,
        "type": "tool_result",
        "call_id": "target-job",
        "name": "echo",
        "output": "excluded target result",
        "turn_index": 4,
        "branch_id": 1,
        "parent_branch_path": [[1, 1], [2, 1], [3, 1]],
    },
]

_MSGS_A = [
    {
        "role": "user",
        "content": "snap_u1",
        "metadata": {"turn_index": 1, "branch_id": 1},
    },
    {"role": "assistant", "content": "snap_a1"},
    {
        "role": "user",
        "content": "snap_u2_a",
        "metadata": {"turn_index": 2, "branch_id": 1},
    },
    {"role": "assistant", "content": "snap_a2"},
]

_EMPTY_SYSTEM = [{"role": "system", "content": "system"}]

_RETAINED_CUTOFF_MESSAGES = _EMPTY_SYSTEM + [
    {"role": "user", "content": "NEW1", "metadata": {"turn_index": 3, "branch_id": 1}},
    {"role": "assistant", "content": "new answer"},
    {"role": "user", "content": "NEW2", "metadata": {"turn_index": 4, "branch_id": 1}},
]


def _prepare(
    store: SessionStore,
    events: list[dict],
    selected: dict[int, int],
    before_turn: int | None = None,
    namespace: str = "alice",
) -> dict | None:
    return prepare_snapshot(
        store,
        namespace,
        events,
        selected,
        before_turn=before_turn,
        replay=replay_with_settled_tools,
        needs_replay=snapshot_needs_settled_tool_replay,
    )


def _save_branch_msgs_a(store: SessionStore) -> None:
    save_checkpoint(
        store,
        "alice",
        copy.deepcopy(_MSGS_A),
        branch={"turn_index": 2, "branch_id": 1, "parent_branch_path": [[1, 1]]},
        watermark=4,
    )


def _save_cutoff_ack_snapshot(store: SessionStore, pending: bool) -> None:
    ack = _RETAINED_CUTOFF_MESSAGES + (
        [
            {
                "role": "assistant",
                "content": "",
                "tool_calls": [
                    {
                        "id": "newjob",
                        "type": "function",
                        "function": {"name": "echo", "arguments": "{}"},
                    }
                ],
            },
            {
                "role": "tool",
                "tool_call_id": "newjob",
                "name": "echo",
                "content": "pending",
                "metadata": {"job_id": "newjob", "tool_result_phase": "pending"},
            },
        ]
        if pending
        else []
    )
    save_checkpoint(
        store,
        "alice",
        ack,
        branch={
            "turn_index": 4,
            "branch_id": 1,
            "parent_branch_path": [[1, 1], [2, 1], [3, 1]],
            "context_cutoff_event_id": 8,
        },
        watermark=13,
    )


@pytest.fixture
def store(tmp_path: Path):
    s = SessionStore(str(tmp_path / "s.kohakutr"))
    try:
        yield s
    finally:
        s.close()


@pytest.fixture
def base_events() -> list[dict]:
    return copy.deepcopy(_EVENTS)


@pytest.fixture
def cleared_context(store: SessionStore) -> tuple[SessionStore, list[dict], list[dict]]:
    save_checkpoint(
        store,
        "alice",
        copy.deepcopy(_RETAINED_CUTOFF_MESSAGES),
        branch={
            "turn_index": 4,
            "branch_id": 1,
            "parent_branch_path": [[1, 1], [2, 1], [3, 1]],
            "context_cutoff_event_id": 8,
        },
        watermark=11,
    )
    return (
        store,
        copy.deepcopy(_CONTINUED_EVENTS),
        copy.deepcopy(_RETAINED_CUTOFF_MESSAGES),
    )


def test_prepare_snapshot_exact_checkpoint_ignores_latest_mirror(
    store: SessionStore, base_events: list[dict]
) -> None:
    _save_branch_msgs_a(store)
    store.conversation["alice"] = [{"role": "user", "content": "latest_B"}]

    exact = _prepare(store, base_events, selected={1: 1, 2: 1})
    assert exact is not None and exact["selected"] == {1: 1, 2: 1}
    assert [m["content"] for m in exact["messages"]] == [
        "snap_u1",
        "snap_a1",
        "snap_u2_a",
        "snap_a2",
    ]


@pytest.mark.parametrize("empty", [False, True])
def test_prepare_snapshot_uses_preloaded_records_without_reading_store(
    store, base_events, monkeypatch, empty
):
    _save_branch_msgs_a(store)
    records = [] if empty else load_records(store, "alice")
    original_records = copy.deepcopy(records)

    def forbidden(*args, **kwargs):
        raise AssertionError("Preloaded records must not trigger another read")

    monkeypatch.setattr(snapshot_history, "load_records", forbidden)
    outcome = prepare_snapshot(
        store,
        "alice",
        base_events,
        {1: 1, 2: 1},
        records=records,
        replay=replay_with_settled_tools,
        needs_replay=snapshot_needs_settled_tool_replay,
    )
    if empty:
        assert outcome is None
    else:
        assert outcome["messages"] == _MSGS_A
        outcome["messages"][0]["content"] = "changed result"
    assert records == original_records
    assert load_records(store, "alice")[0]["messages"] == _MSGS_A


@pytest.mark.parametrize(
    "kind",
    [
        "text_chunk",
        "text",
        "assistant_reasoning",
        "assistant_message",
        "assistant_image",
    ],
)
def test_preloaded_records_preserve_late_same_turn_invalidation(
    store, base_events, kind
):
    _save_branch_msgs_a(store)
    records = load_records(store, "alice")
    later = base_events + [
        {
            "event_id": 7,
            "type": kind,
            "content": "late",
            "reasoning_content": "late reasoning",
            "turn_index": 2,
            "branch_id": 1,
            "parent_branch_path": [[1, 1]],
        }
    ]
    assert (
        prepare_snapshot(
            store,
            "alice",
            later,
            {1: 1, 2: 1},
            records=records,
            replay=replay_with_settled_tools,
            needs_replay=snapshot_needs_settled_tool_replay,
        )
        is None
    )


def test_prepare_snapshot_compatible_prefix_trim(
    store: SessionStore, base_events: list[dict]
) -> None:
    _save_branch_msgs_a(store)
    trimmed = _prepare(store, base_events, selected={1: 1, 2: 2}, before_turn=2)
    assert trimmed is not None
    assert [m["content"] for m in trimmed["messages"]] == ["snap_u1", "snap_a1"]


@pytest.mark.parametrize("kind", ["text_chunk", "text", "assistant_reasoning"])
def test_prepare_snapshot_same_turn_late_invalidation_and_replay_fallback(
    store: SessionStore, base_events: list[dict], kind: str
) -> None:
    _save_branch_msgs_a(store)
    later = base_events + [
        {
            "event_id": 7,
            "type": kind,
            "content": "later fragment",
            "reasoning_content": "later reasoning",
            "turn_index": 2,
            "branch_id": 1,
            "parent_branch_path": [[1, 1]],
        }
    ]
    assert _prepare(store, later, {1: 1, 2: 1}) is None

    replayed = replay_with_settled_tools(later, branch_view={1: 1, 2: 1})
    if kind == "assistant_reasoning":
        assert replayed[-1]["reasoning_content"] == "later reasoning"
    else:
        assert replayed[-1]["content"] == "raw_a2_alater fragment"


def test_prepare_snapshot_cleared_system_accepted(store: SessionStore) -> None:
    save_checkpoint(
        store,
        "alice",
        _EMPTY_SYSTEM,
        branch={"turn_index": 2, "branch_id": 1, "parent_branch_path": [[1, 1]]},
        watermark=8,
    )
    outcome = _prepare(store, _CONSUMED_EVENTS, {1: 1, 2: 1})
    assert outcome is not None
    assert outcome["messages"] == _EMPTY_SYSTEM


def test_prepare_snapshot_cleared_exact_empty_accepted(store: SessionStore) -> None:
    save_checkpoint(
        store,
        "alice",
        [],
        branch={"turn_index": 2, "branch_id": 1, "parent_branch_path": [[1, 1]]},
        watermark=8,
    )
    outcome = _prepare(store, _CONSUMED_EVENTS, {1: 1, 2: 1})
    assert outcome is not None
    assert outcome["messages"] == []


@pytest.mark.parametrize(("clear_at", "kept"), [(2, True), (3, False)])
def test_clear_covers_only_a_background_turn_opened_after_it(
    store: SessionStore, clear_at: int, kept: bool
) -> None:
    background = {
        **_EVENTS[3],
        "event_id": 3,
        "content": "background",
        "parent_branch_path": [[1, 1]],
    }
    events = [*copy.deepcopy(_EVENTS[:2]), background]
    save_checkpoint(
        store,
        "alice",
        _EMPTY_SYSTEM,
        branch={
            "turn_index": 1,
            "branch_id": 1,
            "parent_branch_path": [],
            "context_cutoff_event_id": clear_at,
        },
        watermark=clear_at,
    )
    outcome = _prepare(store, events, {1: 1, 2: 1})
    if kept:
        assert [m["content"] for m in outcome["messages"][1:]] == ["background"]
        assert outcome["context_cutoff_event_id"] == clear_at
    else:
        assert outcome is None


def test_clear_covers_a_history_without_user_messages(store: SessionStore) -> None:
    background = {
        **_EVENTS[3],
        "event_id": 1,
        "turn_index": 1,
        "content": "background",
        "parent_branch_path": [],
    }
    asked = {**_EVENTS[2], "event_id": 2, "parent_branch_path": [[1, 1]]}
    save_checkpoint(
        store,
        "alice",
        _EMPTY_SYSTEM,
        branch={
            "turn_index": 1,
            "branch_id": 1,
            "parent_branch_path": [],
            "context_cutoff_event_id": 1,
        },
        watermark=1,
    )
    outcome = _prepare(store, [background, asked], {1: 1, 2: 1})
    assert [m["content"] for m in outcome["messages"][1:]] == [asked["content"]]


def test_prepare_snapshot_cleared_foreign_message_rejected(store: SessionStore) -> None:
    foreign = _EMPTY_SYSTEM + [
        {
            "role": "user",
            "content": "foreign",
            "metadata": {"turn_index": 2, "branch_id": 2},
        }
    ]
    save_checkpoint(
        store,
        "alice",
        foreign,
        branch={"turn_index": 2, "branch_id": 1, "parent_branch_path": [[1, 1]]},
        watermark=8,
    )
    assert _prepare(store, _CONSUMED_EVENTS, {1: 1, 2: 1}) is None


def test_prepare_snapshot_cleared_cross_branch_prefix_rejected(
    store: SessionStore,
) -> None:
    save_checkpoint(
        store,
        "alice",
        _EMPTY_SYSTEM,
        branch={"turn_index": 2, "branch_id": 1, "parent_branch_path": [[1, 1]]},
        watermark=8,
    )
    assert _prepare(store, _CONSUMED_EVENTS, {1: 1, 2: 2}, before_turn=2) is None


@pytest.mark.parametrize(
    ("before_turn", "expected_messages", "expected_cutoff"),
    [
        (3, _EMPTY_SYSTEM, 8),
        (4, _RETAINED_CUTOFF_MESSAGES[:-1], 8),
        (1, None, None),
        (2, None, None),
    ],
)
def test_prepare_snapshot_boundary_before_turn(
    cleared_context: tuple[SessionStore, list[dict], list[dict]],
    before_turn: int,
    expected_messages: list[dict] | None,
    expected_cutoff: int | None,
) -> None:
    store, events, _ = cleared_context
    outcome = _prepare(store, events, {1: 1, 2: 1, 3: 1, 4: 1}, before_turn=before_turn)
    if expected_messages is None:
        assert outcome is None
    else:
        assert outcome is not None
        assert outcome["messages"] == expected_messages
        assert outcome["context_cutoff_event_id"] == expected_cutoff


@pytest.mark.parametrize("before_turn", [3, 4])
def test_prepare_snapshot_cache_miss_preserves_compatible_boundary(
    cleared_context, before_turn
):
    store, events, retained = cleared_context
    save_checkpoint(
        store,
        "alice",
        [
            {
                "role": "assistant",
                "content": "[Previous context summary (compact round 1)] opaque",
                "metadata": {"compact_summary": True},
            }
        ]
        + retained,
        branch={
            "turn_index": 4,
            "branch_id": 1,
            "parent_branch_path": [[1, 1], [2, 1], [3, 1]],
            "context_cutoff_event_id": 8,
        },
        watermark=11,
    )
    prepared = _prepare(store, events, {1: 1, 2: 1, 3: 1, 4: 1}, before_turn)
    expected = retained[:-1]
    expected[1]["metadata"]["event_id"] = 9
    assert prepared["messages"] == (_EMPTY_SYSTEM if before_turn == 3 else expected)
    assert prepared["context_cutoff_event_id"] == 8


def test_prepare_snapshot_rejects_conflicting_prefloor_ancestor_branch(
    cleared_context: tuple[SessionStore, list[dict], list[dict]],
) -> None:
    store, events, _ = cleared_context
    outcome = _prepare(store, events, {1: 1, 2: 2, 3: 1, 4: 1}, before_turn=4)
    assert outcome is None


@pytest.mark.parametrize("pending", [False, True])
def test_prepare_snapshot_late_tool_result_repair(
    store: SessionStore, pending: bool
) -> None:
    _save_cutoff_ack_snapshot(store, pending)
    repaired = _prepare(store, _LATER_TOOL_EVENTS, {1: 1, 2: 1, 3: 1, 4: 1})
    assert repaired is not None
    assert [m["content"] for m in repaired["messages"] if m["role"] == "user"] == [
        "NEW1",
        "NEW2",
    ]
    assert [m["content"] for m in repaired["messages"] if m["role"] == "tool"] == [
        "new final result"
    ]
    assert repaired["context_cutoff_event_id"] == 8


@pytest.mark.parametrize("pending", [False, True])
def test_prepare_snapshot_target_exclusion_preserves_ancestor_result(
    store: SessionStore, pending: bool
) -> None:
    _save_cutoff_ack_snapshot(store, pending)
    prior = _prepare(store, _TARGET_JOB_EVENTS, {1: 1, 2: 1, 3: 1, 4: 1}, before_turn=4)
    assert prior is not None
    assert [m["content"] for m in prior["messages"] if m["role"] == "user"] == ["NEW1"]
    assert [m["content"] for m in prior["messages"] if m["role"] == "tool"] == [
        "new final result"
    ]
    assert prior["context_cutoff_event_id"] == 8


@pytest.mark.parametrize(
    ("compact_source", "before_turn", "selected", "expect_ok"),
    [
        (None, None, {1: 1, 2: 1}, True),
        (None, 2, {1: 1, 2: 2}, False),
        ([[1, 1]], 2, {1: 1, 2: 2}, True),
        ([[1, 1], [2, 1]], 2, {1: 1, 2: 2}, False),
    ],
)
def test_prepare_snapshot_summary_lineage_matrix(
    store: SessionStore, compact_source, before_turn, selected, expect_ok
) -> None:
    meta = {"compact_summary": True}
    if compact_source is not None:
        meta["compact_source_path"] = compact_source
    msgs = [
        {
            "role": "assistant",
            "content": "[Previous context summary (compact round 1)] s",
            "metadata": meta,
        },
        {
            "role": "user",
            "content": "snap_u2_a",
            "metadata": {"turn_index": 2, "branch_id": 1},
        },
    ]
    save_checkpoint(
        store,
        "alice",
        msgs,
        branch={"turn_index": 2, "branch_id": 1, "parent_branch_path": [[1, 1]]},
        watermark=4,
    )
    res = _prepare(store, _EVENTS, selected=selected, before_turn=before_turn)
    assert (res is not None) == expect_ok


def _trigger_turn_events() -> list[dict]:
    """Turn 1 is typed; turn 2 is opened by a channel trigger (no user_message)."""
    return [
        {"event_id": 1, "type": "processing_start", "turn_index": 0, "branch_id": 0},
        {
            "event_id": 2,
            "type": "user_message",
            "content": "u1",
            "turn_index": 1,
            "branch_id": 1,
        },
        {
            "event_id": 3,
            "type": "text",
            "content": "a1",
            "turn_index": 1,
            "branch_id": 1,
        },
        {
            "event_id": 4,
            "type": "trigger_fired",
            "turn_index": 2,
            "branch_id": 1,
            "parent_branch_path": [[1, 1]],
        },
        {
            "event_id": 5,
            "type": "text",
            "content": "a2",
            "turn_index": 2,
            "branch_id": 1,
            "parent_branch_path": [[1, 1]],
        },
    ]


_TRIGGER_TURN_MSGS = [
    {
        "role": "user",
        "content": "summary of earlier work",
        "metadata": {"turn_index": 1, "branch_id": 1},
    },
    {"role": "assistant", "content": "a1"},
    {
        "role": "user",
        "content": "[channel] ping",
        "metadata": {"turn_index": 2, "branch_id": 1},
    },
    {"role": "assistant", "content": "a2"},
]


def test_checkpoint_through_a_trigger_opened_turn_is_restored(
    store: SessionStore,
) -> None:
    save_checkpoint(
        store,
        "alice",
        copy.deepcopy(_TRIGGER_TURN_MSGS),
        branch={"turn_index": 2, "branch_id": 1, "parent_branch_path": [[1, 1]]},
        watermark=5,
    )

    prepared = _prepare(store, _trigger_turn_events(), selected={0: 0, 1: 1, 2: 1})

    assert prepared is not None
    assert [m["content"] for m in prepared["messages"]] == [
        m["content"] for m in _TRIGGER_TURN_MSGS
    ]


def test_freshness_uses_the_store_counter_not_a_full_event_scan(
    store: SessionStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    store.append_event(
        "alice", "user_message", {"content": "u1"}, turn_index=1, branch_id=1
    )
    store.append_event("bob", "text", {"content": "later"}, turn_index=1, branch_id=1)
    alice_events = store.get_events("alice")

    def forbidden() -> None:
        raise AssertionError("freshness must not scan every agent's events")

    monkeypatch.setattr(store, "get_all_events", forbidden)

    assert store.global_max_event_id == 2
    assert snapshot_history._fresh(store, "alice", alice_events, 2) is True
    assert snapshot_history._fresh(store, "alice", alice_events, 3) is False


_COMPACTED_PATH = [[1, 1]]
_COMPACTED_EVENTS = [
    {
        "event_id": 1,
        "type": "user_message",
        "content": "u1",
        "turn_index": 1,
        "branch_id": 1,
    },
    {
        "event_id": 2,
        "type": "tool_call",
        "call_id": "job",
        "name": "echo",
        "args": {},
        "turn_index": 1,
        "branch_id": 1,
    },
    {
        "event_id": 3,
        "type": "user_message",
        "content": "u2",
        "turn_index": 2,
        "branch_id": 1,
        "parent_branch_path": _COMPACTED_PATH,
    },
    {
        "event_id": 4,
        "type": "tool_result",
        "call_id": "job",
        "name": "echo",
        "output": "echo output",
        "turn_index": 2,
        "branch_id": 1,
        "parent_branch_path": _COMPACTED_PATH,
    },
    {
        "event_id": 5,
        "type": "text",
        "content": "a2",
        "turn_index": 2,
        "branch_id": 1,
        "parent_branch_path": _COMPACTED_PATH,
    },
]
_SUMMARY = {
    "role": "assistant",
    "content": "[Previous context summary (compact round 1)]\n\nran echo",
    "metadata": {"compact_summary": True},
}
_PENDING_ECHO = {
    "role": "tool",
    "tool_call_id": "job",
    "name": "echo",
    "content": "pending",
    "metadata": {"job_id": "job", "tool_result_phase": "pending"},
}
_TURN_TWO = [
    {"role": "user", "content": "u2", "metadata": {"turn_index": 2, "branch_id": 1}},
    {"role": "assistant", "content": "a2"},
]


@pytest.mark.parametrize(
    ("head", "kept"),
    [
        ([_SUMMARY], True),
        ([{"role": "assistant", "content": "no summary"}], False),
        ([_SUMMARY, _PENDING_ECHO], False),
    ],
)
def test_checkpoint_keeps_only_results_its_summary_replaced(
    store: SessionStore, head: list[dict], kept: bool
) -> None:
    checkpoint = [
        {
            "role": "user",
            "content": "u1",
            "metadata": {"turn_index": 1, "branch_id": 1},
        },
        *head,
        *_TURN_TWO,
    ]
    save_checkpoint(
        store,
        "alice",
        copy.deepcopy(checkpoint),
        branch={"turn_index": 2, "branch_id": 1, "parent_branch_path": _COMPACTED_PATH},
        watermark=5,
    )

    restored = _prepare(store, copy.deepcopy(_COMPACTED_EVENTS), {1: 1, 2: 1})

    unchanged = restored is not None and [
        m["content"] for m in restored["messages"]
    ] == [m["content"] for m in checkpoint]
    assert unchanged is kept


def test_only_the_checkpoint_that_wins_is_checked_against_the_log(tmp_path):
    """Older checkpoints that fit too cost no pass over the whole log."""
    events = []
    records = []
    for turn in range(1, 7):
        path = [[t, 1] for t in range(1, turn)]
        for kind, text in (("user_message", f"u{turn}"), ("text", f"a{turn}")):
            events.append(
                {
                    "event_id": len(events) + 1,
                    "type": kind,
                    "content": text,
                    "turn_index": turn,
                    "branch_id": 1,
                    "parent_branch_path": path,
                }
            )
        records.append(
            {
                "path": [*path, [turn, 1]],
                "watermark": len(events),
                "messages": replay_with_settled_tools(events, include_metadata=True),
                "compact_state": {"compact_count": turn, "last_compact_time": 0.0},
            }
        )
    checked = []

    def needs_replay(*args, **kwargs):
        checked.append(args)
        return snapshot_needs_settled_tool_replay(*args, **kwargs)

    store = SessionStore(tmp_path / "s.kohakutr")
    try:
        prepared = prepare_snapshot(
            store,
            "alice",
            events,
            {turn: 1 for turn in range(1, 7)},
            replay=replay_with_settled_tools,
            needs_replay=needs_replay,
            # The stored order of the records does not matter.
            records=records[3:] + records[:3],
        )
    finally:
        store.close()
    assert prepared["compact_state"]["compact_count"] == 6
    assert [m["content"] for m in prepared["messages"]][-2:] == ["u6", "a6"]
    assert len(checked) == 1
