"""Checkpoint selection and dependency-safe prefix reconstruction tests."""

import copy

import pytest

from tests.helpers.sessions.older_conversations import save_checkpoint
from kohakuterrarium.session.conversation.older import checkpoint as snapshot_history
from kohakuterrarium.session.history.settled import (
    replay_with_settled_tools,
    snapshot_needs_settled_tool_replay,
)
from kohakuterrarium.session.conversation.older.checkpoint import prepare_snapshot
from kohakuterrarium.session.conversation.older.rows import lines_from_log, lines_of
from kohakuterrarium.session.store.records.conversation.snapshot import load_records
from kohakuterrarium.session.store import SessionStore

# The paths through the first branch of each turn.
FIRST, SECOND, THIRD, FOURTH = (
    [[turn, 1] for turn in range(1, last + 1)] for last in range(1, 5)
)


def _event(eid: int, kind: str, turn: int, branch: int, path=None, **fields) -> dict:
    event = {"event_id": eid, "type": kind, "turn_index": turn, "branch_id": branch}
    if path is not None:
        event["parent_branch_path"] = path
    return {**event, **fields}


def _echo(eid: int, job: str, turn: int, branch: int, path=None, output=None) -> dict:
    """The call of ``echo`` as ``job``, or its end when it has an output."""
    job_fields = {"call_id": job, "name": "echo"}
    if output is None:
        return _event(eid, "tool_call", turn, branch, path, **job_fields, args={})
    return _event(eid, "tool_result", turn, branch, path, **job_fields, output=output)


_EVENTS = [
    _event(1, "user_message", 1, 1, content="raw_u1"),
    _event(2, "text", 1, 1, content="raw_a1"),
    _event(3, "user_message", 2, 1, FIRST, content="raw_u2_a"),
    _event(4, "text", 2, 1, FIRST, content="raw_a2_a"),
    _event(5, "user_message", 2, 2, FIRST, content="raw_u2_b"),
    _event(6, "text", 2, 2, FIRST, content="raw_a2_b"),
]

_CONSUMED_EVENTS = _EVENTS + [
    _echo(7, "ancestor", 1, 1),
    _echo(8, "ancestor", 2, 2, FIRST, "old inherited result"),
]

_CONTINUED_EVENTS = _CONSUMED_EVENTS + [
    _event(9, "user_message", 3, 1, SECOND, content="NEW1"),
    _event(10, "text_chunk", 3, 1, SECOND, content="new answer"),
    _event(11, "user_message", 4, 1, THIRD, content="NEW2"),
]

_LATER_TOOL_EVENTS = _CONTINUED_EVENTS + [
    _echo(12, "newjob", 3, 1, SECOND),
    _echo(13, "newjob", 4, 2, THIRD, "new final result"),
]

_TARGET_JOB_EVENTS = _LATER_TOOL_EVENTS + [
    _echo(14, "target-job", 4, 1, THIRD),
    _echo(15, "target-job", 4, 1, THIRD, "excluded target result"),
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


def _save(store, messages, path, watermark, *, cutoff=None) -> None:
    """Save a checkpoint of the branch that ``path`` ends with."""
    *above, (turn, number) = path
    branch = {"turn_index": turn, "branch_id": number, "parent_branch_path": above}
    if cutoff is not None:
        branch["context_cutoff_event_id"] = cutoff
    save_checkpoint(
        store, "alice", copy.deepcopy(messages), branch=branch, watermark=watermark
    )


def _save_branch_msgs_a(store: SessionStore) -> None:
    _save(store, _MSGS_A, SECOND, 4)


def _save_cutoff_ack_snapshot(store: SessionStore, pending: bool) -> None:
    function = {"name": "echo", "arguments": "{}"}
    call = {"id": "newjob", "type": "function", "function": function}
    ack = [
        {"role": "assistant", "content": "", "tool_calls": [call]},
        {
            "role": "tool",
            "tool_call_id": "newjob",
            "name": "echo",
            "content": "pending",
            "metadata": {"job_id": "newjob", "tool_result_phase": "pending"},
        },
    ]
    messages = _RETAINED_CUTOFF_MESSAGES + (ack if pending else [])
    _save(store, messages, FOURTH, 13, cutoff=8)


@pytest.fixture
def base_events() -> list[dict]:
    return copy.deepcopy(_EVENTS)


@pytest.fixture
def cleared_context(store: SessionStore) -> tuple[SessionStore, list[dict], list[dict]]:
    _save(store, _RETAINED_CUTOFF_MESSAGES, FOURTH, 11, cutoff=8)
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


def test_prepare_snapshot_compatible_prefix_trim(
    store: SessionStore, base_events: list[dict]
) -> None:
    _save_branch_msgs_a(store)
    trimmed = _prepare(store, base_events, selected={1: 1, 2: 2}, before_turn=2)
    assert trimmed is not None
    assert [m["content"] for m in trimmed["messages"]] == ["snap_u1", "snap_a1"]


@pytest.mark.parametrize(
    ("kind", "replayed"),
    [
        ("text_chunk", {"content": "raw_a2_alater fragment"}),
        ("text", {"content": "raw_a2_alater fragment"}),
        ("assistant_reasoning", {"reasoning_content": "later reasoning"}),
        ("assistant_message", {}),
        ("assistant_image", {}),
    ],
)
def test_a_checkpoint_that_lacks_the_end_of_its_turn_is_not_used(
    store, base_events, kind, replayed
):
    _save_branch_msgs_a(store)
    said = {"content": "later fragment", "reasoning_content": "later reasoning"}
    later = [*base_events, _event(7, kind, 2, 1, FIRST, **said)]
    assert _prepare(store, later, {1: 1, 2: 1}) is None
    if replayed:
        last = replay_with_settled_tools(later, branch_view={1: 1, 2: 1})[-1]
        assert {key: last[key] for key in replayed} == replayed


_FOREIGN = {
    "role": "user",
    "content": "foreign",
    "metadata": {"turn_index": 2, "branch_id": 2},
}


@pytest.mark.parametrize(
    ("saved", "branch", "before_turn", "accepted"),
    [
        (_EMPTY_SYSTEM, 1, None, True),
        ([], 1, None, True),
        ([*_EMPTY_SYSTEM, _FOREIGN], 1, None, False),
        (_EMPTY_SYSTEM, 2, 2, False),
    ],
    ids=["system", "nothing", "message-of-another-branch", "before-another-branch"],
)
def test_a_cleared_checkpoint_counts_for_its_own_branch(
    store, saved, branch, before_turn, accepted
):
    _save(store, saved, SECOND, 8)
    outcome = _prepare(store, _CONSUMED_EVENTS, {1: 1, 2: branch}, before_turn)
    assert (outcome and outcome["messages"]) == (saved if accepted else None)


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
    _save(store, _EMPTY_SYSTEM, FIRST, clear_at, cutoff=clear_at)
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
    _save(store, _EMPTY_SYSTEM, FIRST, 1, cutoff=1)
    outcome = _prepare(store, [background, asked], {1: 1, 2: 1})
    assert [m["content"] for m in outcome["messages"][1:]] == [asked["content"]]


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
    summary = {
        "role": "assistant",
        "content": "[Previous context summary (compact round 1)] opaque",
        "metadata": {"compact_summary": True},
    }
    _save(store, [summary, *retained], FOURTH, 11, cutoff=8)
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
@pytest.mark.parametrize(
    ("events", "before_turn", "asked"),
    [
        (_LATER_TOOL_EVENTS, None, ["NEW1", "NEW2"]),
        # The result that the turn itself gets is no part of what lies before it.
        (_TARGET_JOB_EVENTS, 4, ["NEW1"]),
    ],
    ids=["whole", "before-the-last-turn"],
)
def test_a_late_result_of_an_earlier_turn_is_put_in(
    store, events, before_turn, asked, pending
):
    _save_cutoff_ack_snapshot(store, pending)
    repaired = _prepare(store, events, {1: 1, 2: 1, 3: 1, 4: 1}, before_turn)
    said = {
        role: [m["content"] for m in repaired["messages"] if m["role"] == role]
        for role in ("user", "tool")
    }
    assert said == {"user": asked, "tool": ["new final result"]}
    assert repaired["context_cutoff_event_id"] == 8


@pytest.mark.parametrize(
    ("compact_source", "before_turn", "selected", "expect_ok", "watermark"),
    [
        (None, None, {1: 1, 2: 1}, True, 4),
        (None, 2, {1: 1, 2: 2}, False, 4),
        ([[1, 1]], 2, {1: 1, 2: 2}, True, 4),
        ([[1, 1], [2, 1]], 2, {1: 1, 2: 2}, False, 4),
        # Written after both branches had ended.
        ([[1, 1], [2, 1]], 2, {1: 1, 2: 2}, False, 6),
        ([[1, 1], [2, 1]], None, {1: 1, 2: 2}, False, 6),
    ],
)
def test_prepare_snapshot_summary_lineage_matrix(
    store: SessionStore, compact_source, before_turn, selected, expect_ok, watermark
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
    _save(store, msgs, SECOND, watermark)
    res = _prepare(store, _EVENTS, selected=selected, before_turn=before_turn)
    assert (res is not None) == expect_ok


# Turn 1 is typed; turn 2 is opened by a channel trigger (no user_message).
_TRIGGER_TURN_EVENTS = [
    _event(1, "processing_start", 0, 0),
    _event(2, "user_message", 1, 1, content="u1"),
    _event(3, "text", 1, 1, content="a1"),
    _event(4, "trigger_fired", 2, 1, FIRST),
    _event(5, "text", 2, 1, FIRST, content="a2"),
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
    _save(store, _TRIGGER_TURN_MSGS, SECOND, 5)

    prepared = _prepare(store, _TRIGGER_TURN_EVENTS, selected={0: 0, 1: 1, 2: 1})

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
    events = store.get_events("alice")

    def forbidden() -> None:
        raise AssertionError("freshness must not scan every agent's events")

    monkeypatch.setattr(store, "get_all_events", forbidden)

    # Up to the event of bob, and past the end of every log.
    for watermark, used in ((2, True), (3, False)):
        _save(store, _MSGS_A[:2], FIRST, watermark)
        assert (_prepare(store, events, {1: 1}) is not None) is used


_COMPACTED_EVENTS = [
    _event(1, "user_message", 1, 1, content="u1"),
    _echo(2, "job", 1, 1),
    _event(3, "user_message", 2, 1, FIRST, content="u2"),
    _echo(4, "job", 2, 1, FIRST, "echo output"),
    _event(5, "text", 2, 1, FIRST, content="a2"),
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
    _save(store, checkpoint, SECOND, 5)

    restored = _prepare(store, copy.deepcopy(_COMPACTED_EVENTS), {1: 1, 2: 1})

    unchanged = restored is not None and [
        m["content"] for m in restored["messages"]
    ] == [m["content"] for m in checkpoint]
    assert unchanged is kept


def _asks(turn: int, branch: int = 1) -> dict:
    metadata = {"turn_index": turn, "branch_id": branch}
    return {"role": "user", "content": f"u{turn}", "metadata": metadata}


def _says(content: str, call: str = "") -> dict:
    function = {"name": "echo", "arguments": "{}"}
    calls = [{"id": call, "type": "function", "function": function}] if call else []
    message = {"role": "assistant", "content": content}
    return {**message, "tool_calls": calls} if call else message


def _answers(call: str, content: str, **metadata) -> dict:
    message = {"role": "tool", "tool_call_id": call, "name": "echo", "content": content}
    return {**message, "metadata": metadata} if metadata else message


_RUNS = {"job_id": "slow", "tool_result_phase": "pending"}
_ENDED = {"job_id": "slow", "tool_result_phase": "final"}

# KT ended after the summary was written and before the next checkpoint was.
_SUMMED_UP = [
    _event(1, "user_message", 1, 1, content="u1"),
    _event(2, "assistant_round_start", 1, 1),
    _event(3, "text", 1, 1, content="a1"),
    _event(4, "user_message", 2, 1, FIRST, content="u2"),
    _event(5, "assistant_round_start", 2, 1, FIRST),
    _event(6, "text", 2, 1, FIRST, content="a2"),
    _event(
        7,
        "compact_complete",
        2,
        1,
        FIRST,
        compact_round=1,
        summary="all of turn one",
        messages_compacted=2,
        replaced_from_event_id=1,
        replaced_to_event_id=3,
    ),
]

# The result of a job came in the first answer to u2, which was then asked again.
_TOLD_ON_ONE_BRANCH = [
    _event(1, "user_message", 1, 1, content="u1"),
    _event(2, "assistant_round_start", 1, 1),
    _event(
        3, "tool_call", 1, 1, call_id="slow", tool_call_id="c", name="echo", args={}
    ),
    _event(
        4,
        "job_told",
        1,
        1,
        **_answers("c", "it runs", **_RUNS),
        jobs=[],
        running=["slow"],
    ),
    _event(
        5,
        "assistant_message",
        1,
        1,
        message=_says("", "c"),
        round_start_event_id=2,
    ),
    _event(6, "user_message", 2, 1, FIRST, content="u2"),
    _event(
        7,
        "tool_result",
        2,
        1,
        FIRST,
        call_id="slow",
        tool_call_id="c",
        name="echo",
        output="done",
    ),
    _event(
        8,
        "job_told",
        2,
        1,
        FIRST,
        role="user",
        content="[Tool slow completed]\ndone",
        metadata={"kind": "tool_results", "job_ids": ["slow"], **_ENDED},
        jobs=["slow"],
        running=[],
    ),
    _event(9, "text", 2, 1, FIRST, content="a2"),
    _event(10, "user_message", 2, 2, FIRST, content="u2"),
    _event(11, "text", 2, 2, FIRST, content="again"),
]

# KT 2.1.5 saved an answer without its job, and this provider names each call "c".
_CALL_NAMED_AGAIN = [
    _event(1, "user_message", 1, 1, content="u1"),
    _event(2, "assistant_round_start", 1, 1),
    _event(3, "tool_call", 1, 1, call_id="old", tool_call_id="c", name="echo", args={}),
    _event(
        4,
        "tool_result",
        1,
        1,
        call_id="old",
        tool_call_id="c",
        name="echo",
        output="old",
    ),
    _event(5, "assistant_round_start", 1, 1),
    _event(6, "text", 1, 1, content="a1"),
    _event(7, "user_message", 2, 1, FIRST, content="u2"),
    _event(8, "assistant_round_start", 2, 1, FIRST),
    _event(
        9,
        "tool_call",
        2,
        1,
        FIRST,
        call_id="slow",
        tool_call_id="c",
        name="echo",
        args={},
    ),
    _event(
        10,
        "tool_result",
        2,
        1,
        FIRST,
        call_id="slow",
        tool_call_id="c",
        name="echo",
        output="done",
    ),
]


@pytest.mark.parametrize(
    ("events", "saved", "path", "watermark", "view", "said"),
    [
        (
            _SUMMED_UP,
            [_asks(1), _says("a1"), _asks(2), _says("a2")],
            SECOND,
            6,
            None,
            ["all of turn one", "u2", "a2"],
        ),
        (
            _TOLD_ON_ONE_BRANCH,
            [
                _asks(1),
                _says("", "c"),
                _answers("c", "done", **_ENDED),
                _asks(2, 2),
                _says("again"),
            ],
            [[1, 1], [2, 2]],
            11,
            {1: 1, 2: 1},
            ["u1", "", "it runs", "u2", "[Tool slow completed]\ndone", "a2"],
        ),
        (
            _CALL_NAMED_AGAIN,
            [
                _asks(1),
                _says("", "c"),
                _answers("c", "old"),
                _says("a1"),
                _asks(2),
                _says("", "c"),
                _answers("c", "it runs", **_RUNS),
            ],
            SECOND,
            10,
            None,
            ["u1", "", "old", "a1", "u2", "", "done"],
        ),
    ],
    ids=["a-summary", "a-result-told-once", "a-result-of-a-call-named-again"],
)
def test_an_older_session_comes_back_as_its_log_tells_it(
    store, events, saved, path, watermark, view, said
):
    """Its checkpoint lacks, or has twice, what the log knows."""
    _save(store, saved, path, watermark)
    if view is None:
        lines = lines_of(store, "alice", events)
    else:
        lines = lines_from_log(store, "alice", events, view)
    assert [m["content"] for m in lines.read("alice").messages] == said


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
