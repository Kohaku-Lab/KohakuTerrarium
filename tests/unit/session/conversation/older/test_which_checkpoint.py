"""Checkpoints a resume must accept instead of falling back to a full replay."""

import copy
from pathlib import Path

import pytest

from tests.helpers.sessions.older_conversations import save_checkpoint
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.records.conversation.snapshot import load_records
from kohakuterrarium.core.conversation.settled_identity import (
    delivered_jobs,
    result_identities,
)
from kohakuterrarium.core.conversation.slips import placed_slips
from kohakuterrarium.session.conversation.older.checkpoint import prepare_snapshot
from kohakuterrarium.session.history.settled import (
    replay_with_settled_tools,
    snapshot_needs_settled_tool_replay,
)

_SUMMARY = {
    "role": "assistant",
    "content": "[Previous context summary (compact round 1)] earlier work",
    "metadata": {"compact_summary": True},
}


@pytest.fixture
def store(tmp_path: Path):
    s = SessionStore(str(tmp_path / "s.kohakutr"))
    try:
        yield s
    finally:
        s.close()


def _prepare(
    store: SessionStore,
    events: list[dict],
    selected: dict[int, int],
    *,
    resume: bool = True,
    before_turn: int | None = None,
):
    return prepare_snapshot(
        store,
        "alice",
        events,
        selected,
        replay=replay_with_settled_tools,
        needs_replay=snapshot_needs_settled_tool_replay,
        keep_delivered_pending=resume,
        before_turn=before_turn,
    )


def _event(eid: int, etype: str, turn: int, parent=None, **fields) -> dict:
    event = {"event_id": eid, "type": etype, "turn_index": turn, "branch_id": 1}
    if parent:
        event["parent_branch_path"] = parent
    return {**event, **fields}


def _user(content: str, turn: int | None = None, **meta) -> dict:
    if turn is not None:
        meta = {"turn_index": turn, "branch_id": 1, **meta}
    return {"role": "user", "content": content, "metadata": meta}


_BACKGROUND_EVENTS = [
    _event(1, "user_message", 1, content="run the tunnel"),
    _event(2, "tool_call", 1, call_id="bg", name="bash", args={}),
    _event(3, "tool_result", 1, call_id="bg", name="bash", output="tunnel up"),
    _event(4, "text", 1, content="tunnel is up"),
]


def _background_messages(delivered: bool) -> list[dict]:
    messages = [
        _user("run the tunnel", 1),
        {
            "role": "assistant",
            "content": "",
            "tool_calls": [
                {
                    "id": "bg",
                    "type": "function",
                    "function": {"name": "bash", "arguments": "{}"},
                }
            ],
        },
        {
            "role": "tool",
            "tool_call_id": "bg",
            "name": "bash",
            "content": "[bash] Running in background — task delegated.",
            "metadata": {"job_id": "bg", "tool_result_phase": "pending"},
        },
    ]
    if delivered:
        messages.append(_user("[Tool bg completed]\ntunnel up", origin_known=False))
    return messages + [{"role": "assistant", "content": "tunnel is up"}]


@pytest.mark.parametrize(
    ("delivered", "resume", "accepted"),
    [
        (True, True, True),
        (False, True, True),
        (True, False, False),
        (False, False, False),
    ],
)
def test_background_result_delivered_in_checkpoint_keeps_it(
    store: SessionStore, delivered: bool, resume: bool, accepted: bool
) -> None:
    messages = _background_messages(delivered)
    save_checkpoint(
        store,
        "alice",
        copy.deepcopy(messages),
        branch={"turn_index": 1, "branch_id": 1, "parent_branch_path": []},
        watermark=4,
    )

    prepared = _prepare(store, copy.deepcopy(_BACKGROUND_EVENTS), {1: 1}, resume=resume)

    if not accepted:
        # Mutation callers replay checkpoints containing pending result slots.
        assert prepared is None
        return
    if not delivered:
        assert prepared["messages"][2]["content"] == "tunnel up"
        assert prepared["messages"][2]["metadata"]["tool_result_phase"] == "final"
        assert prepared["messages"][:2] == messages[:2]
        assert prepared["messages"][3:] == messages[3:]
        assert store.load_conversation("alice") == messages
        return
    assert [m["content"] for m in prepared["messages"]] == [
        m["content"] for m in messages
    ]


@pytest.mark.parametrize("result_in_checkpoint", [True, False])
def test_continued_checkpoint_repairs_settled_slot_and_keeps_pre_turn_context(
    store, result_in_checkpoint
):
    messages = [
        _SUMMARY,
        _user("peer task", 0, branch_id=0, origin_known=True),
        *_background_messages(False),
    ]
    state = {"compact_count": 1, "last_compact_time": 12.5}
    save_checkpoint(
        store,
        "alice",
        messages,
        branch={"turn_index": 1, "branch_id": 1, "parent_branch_path": []},
        watermark=4,
        compact_state=state,
    )
    saved_records = load_records(store, "alice")
    events = copy.deepcopy(_BACKGROUND_EVENTS)
    events.extend(
        [
            _event(5, "user_message", 2, [[1, 1]], content="continue work"),
            _event(6, "text", 2, [[1, 1]], content="unfinished second turn"),
        ]
    )
    if not result_in_checkpoint:
        result = events.pop(2)
        result["event_id"] = 7
        events.append(result)

    prepared = _prepare(store, events, {1: 1, 2: 1})

    if result_in_checkpoint:
        assert prepared is not None
        assert prepared["messages"][:4] == messages[:4]
        result = prepared["messages"][4]
        assert result["content"] == "tunnel up"
        assert result["metadata"]["tool_result_phase"] == "final"
        assert result["metadata"]["result_event_id"] == 3
        assert prepared["messages"][5:6] == messages[5:]
        assert [
            (message["role"], message["content"])
            for message in prepared["messages"][6:]
        ] == [("user", "continue work"), ("assistant", "unfinished second turn")]
        assert prepared["messages"][6]["metadata"]["turn_index"] == 2
        assert prepared["compact_state"] == state
    else:
        assert prepared is None
    assert store.load_conversation("alice") == messages
    assert load_records(store, "alice") == saved_records


@pytest.mark.parametrize("tail_event", ["tool_call", "tool_result"])
def test_continued_checkpoint_rejects_repair_evidence_in_replayed_tail(
    store, tail_event
):
    messages = [
        _SUMMARY,
        _user("peer task", 0, branch_id=0, origin_known=True),
        *_background_messages(False),
    ]
    call = copy.deepcopy(_BACKGROUND_EVENTS[1])
    result = {**_BACKGROUND_EVENTS[2], "event_id": 5}
    overlapping = call if tail_event == "tool_call" else result
    overlapping.update(turn_index=2, parent_branch_path=[[1, 1]])
    events = [
        copy.deepcopy(_BACKGROUND_EVENTS[0]),
        call,
        {**_BACKGROUND_EVENTS[3], "event_id": 3},
        _event(4, "user_message", 2, [[1, 1]], content="continue work"),
        result,
        _event(6, "text", 2, [[1, 1]], content="unfinished second turn"),
    ]
    save_checkpoint(
        store,
        "alice",
        messages,
        branch={"turn_index": 1, "branch_id": 1, "parent_branch_path": []},
        watermark=5,
    )
    saved_records = load_records(store, "alice")

    assert _prepare(store, events, {1: 1, 2: 1}) is None
    assert store.load_conversation("alice") == messages
    assert load_records(store, "alice") == saved_records


@pytest.mark.parametrize(
    ("job", "delivery_key"),
    [("bg", "provider_id"), (17, "provider_id"), (17, "job_id")],
)
def test_existing_final_result_prevents_duplicate_checkpoint_repair(
    store, job, delivery_key
):
    messages = [_SUMMARY, *_background_messages(False)]
    messages[2]["tool_calls"][0]["id"] = "provider-bg"
    messages[3]["tool_call_id"] = "provider-bg"
    messages[3]["metadata"]["job_id"] = job
    final = {
        "role": "tool",
        "tool_call_id": "provider-bg",
        "name": "bash",
        "content": "tunnel up",
        "metadata": {"tool_result_phase": "final"},
    }
    if delivery_key == "job_id":
        final["metadata"]["job_id"] = str(job)
    messages.insert(4, final)
    events = copy.deepcopy(_BACKGROUND_EVENTS)
    for event in events[1:3]:
        event["call_id"] = job
        event["tool_call_id"] = "provider-bg"
    save_checkpoint(
        store,
        "alice",
        messages,
        branch={"turn_index": 1, "branch_id": 1, "parent_branch_path": []},
        watermark=4,
    )

    prepared = _prepare(store, events, {1: 1})

    assert prepared is not None
    assert prepared["messages"] == messages
    assert [
        message
        for message in prepared["messages"]
        if message.get("role") == "tool"
        and (message.get("metadata") or {}).get("tool_result_phase") == "final"
    ] == [final]
    assert store.load_conversation("alice") == messages


@pytest.mark.parametrize(
    "other_state", ["settled", "legacy", "feedback", "pending", "provider_only"]
)
def test_checkpoint_repair_rejects_jobs_sharing_one_provider_id(store, other_state):
    messages = [_SUMMARY, *_background_messages(False)]
    messages[2]["tool_calls"][0]["id"] = "provider-bg"
    messages[3]["tool_call_id"] = "provider-bg"
    other = copy.deepcopy(messages[3])
    other["metadata"]["job_id"] = "other"
    if other_state == "provider_only":
        other["metadata"].pop("job_id")
    elif other_state == "feedback":
        other = _user(
            "[Tool other completed]\nother result",
            kind="tool_results",
            job_ids=["other"],
            tool_result_phase="final",
        )
    elif other_state in {"settled", "legacy"}:
        other["content"] = "other result"
        other["metadata"]["tool_result_phase"] = "final"
        if other_state == "legacy":
            del other["metadata"]["tool_result_phase"]
    messages.insert(4, other)
    events = copy.deepcopy(_BACKGROUND_EVENTS)
    for event in events[1:3]:
        event["tool_call_id"] = "provider-bg"
    events[-1]["event_id"] = 6
    if other_state != "legacy":
        events.insert(3, {**events[1], "event_id": 4, "call_id": "other"})
    if other_state in {"settled", "feedback"}:
        events.insert(
            4,
            {**events[2], "event_id": 5, "call_id": "other", "output": "other result"},
        )
    save_checkpoint(
        store,
        "alice",
        messages,
        branch={"turn_index": 1, "branch_id": 1, "parent_branch_path": []},
        watermark=6,
    )
    saved_records = load_records(store, "alice")

    assert _prepare(store, events, {1: 1}) is None
    assert store.load_conversation("alice") == messages
    assert load_records(store, "alice") == saved_records


@pytest.mark.parametrize("event_type", ["tool_call", "tool_result"])
@pytest.mark.parametrize("other_job", ["other", None])
@pytest.mark.parametrize("branch", [1, 2])
def test_checkpoint_repair_checks_provider_claims_on_selected_branch(
    store, event_type, other_job, branch
):
    messages = [_SUMMARY, *_background_messages(False)]
    messages[2]["tool_calls"][0]["id"] = "provider-bg"
    messages[3]["tool_call_id"] = "provider-bg"
    events = copy.deepcopy(_BACKGROUND_EVENTS)
    events[1]["tool_call_id"] = "provider-bg"
    claim = _event(5, event_type, 1, branch_id=branch, tool_call_id="provider-bg")
    if other_job:
        claim["call_id"] = other_job
    events.append(claim)
    save_checkpoint(
        store,
        "alice",
        messages,
        branch={"turn_index": 1, "branch_id": 1, "parent_branch_path": []},
        watermark=5,
    )

    prepared = _prepare(store, events, {1: 1})

    if branch == 1:
        assert prepared is None
    else:
        assert prepared is not None
        assert prepared["messages"][3]["content"] == "tunnel up"
        assert prepared["messages"][3]["metadata"]["result_event_id"] == 3
    assert store.load_conversation("alice") == messages


def test_checkpoint_repair_keeps_provider_id_reused_after_clear(store):
    messages = [_user("post-clear peer task"), *_background_messages(False)]
    messages[1]["metadata"]["turn_index"] = 2
    messages[2]["tool_calls"][0]["id"] = "provider-bg"
    messages[3]["tool_call_id"] = "provider-bg"
    events = [
        _event(1, "user_message", 1, content="old task"),
        _event(2, "tool_call", 1, call_id="old", tool_call_id="provider-bg"),
        _event(3, "context_cleared", 1),
        _event(4, "user_message", 2, [[1, 1]], content="run the tunnel"),
        _event(
            5,
            "tool_call",
            2,
            [[1, 1]],
            call_id="bg",
            tool_call_id="provider-bg",
            name="bash",
            args={},
        ),
        _event(6, "tool_result", 2, [[1, 1]], call_id="bg", output="tunnel up"),
        _event(7, "text", 2, [[1, 1]], content="tunnel is up"),
    ]
    save_checkpoint(
        store,
        "alice",
        messages,
        branch={
            "turn_index": 2,
            "branch_id": 1,
            "parent_branch_path": [[1, 1]],
            "context_cutoff_event_id": 3,
        },
        watermark=7,
    )

    prepared = _prepare(store, events, {1: 1, 2: 1})

    assert prepared["context_cutoff_event_id"] == 3
    assert prepared["messages"][:3] == messages[:3]
    result = prepared["messages"][3]
    assert result["content"] == "tunnel up"
    assert result["metadata"]["result_event_id"] == 6
    assert result["metadata"]["tool_result_phase"] == "final"
    assert prepared["messages"][4:] == messages[4:]


@pytest.mark.parametrize("mode", ["truncate", "fork", "cut_exact", "cut_continued"])
def test_pending_repair_requires_complete_untruncated_lineage(store, mode):
    messages = _background_messages(False)
    events = copy.deepcopy(_BACKGROUND_EVENTS)
    selected = {1: 1}
    before_turn = None
    checkpoint_turn = 1
    watermark = 4
    if mode == "truncate":
        before_turn = 2
    elif mode == "fork":
        checkpoint_turn = 2
        watermark = 5
        selected[2] = 2
        events.extend(
            [
                _event(5, "user_message", 2, [[1, 1]], content="original second turn"),
                _event(
                    6,
                    "user_message",
                    2,
                    [[1, 1]],
                    content="edited second turn",
                    branch_id=2,
                ),
            ]
        )
    else:
        messages.append(_user("unselected checkpoint suffix", 2, branch_id=2))
        if mode == "cut_continued":
            selected[2] = 1
            events.append(
                _event(5, "user_message", 2, [[1, 1]], content="continued second turn")
            )
    save_checkpoint(
        store,
        "alice",
        messages,
        branch={
            "turn_index": checkpoint_turn,
            "branch_id": 1,
            "parent_branch_path": [[1, 1]] if checkpoint_turn == 2 else [],
        },
        watermark=watermark,
    )

    prepared = _prepare(store, events, selected, before_turn=before_turn)

    assert prepared is None
    assert store.load_conversation("alice") == messages


@pytest.mark.parametrize("marker", [(0, 0), (0, 1), (1, 0), (-1, 1)])
def test_exact_checkpoint_keeps_pre_turn_peer_messages(store, marker):
    messages = [
        _SUMMARY,
        _user("peer task", marker[0], branch_id=marker[1], origin_known=True),
        {"role": "assistant", "content": "peer task finished"},
        _user("resume work", 1),
        {"role": "assistant", "content": "latest work"},
    ]
    save_checkpoint(
        store,
        "alice",
        messages,
        branch={"turn_index": 1, "branch_id": 1, "parent_branch_path": []},
        watermark=2,
    )
    events = [
        _event(1, "user_message", 1, content="resume work"),
        _event(2, "text", 1, content="latest work"),
    ]
    prepared = _prepare(store, events, {1: 1})
    assert prepared["messages"] == messages
    assert store.load_conversation("alice") == messages


def test_completed_slot_in_a_later_turn_keeps_its_checkpoint(store):
    later = _background_messages(False)
    later[0]["metadata"]["turn_index"] = 2
    messages = [
        _user("first task", 1),
        {"role": "assistant", "content": "first done"},
        *later,
    ]
    events = [
        _event(1, "user_message", 1, content="first task"),
        _event(2, "text", 1, content="first done"),
    ]
    events.extend(
        {
            **event,
            "event_id": event["event_id"] + 2,
            "turn_index": 2,
            "parent_branch_path": [[1, 1]],
        }
        for event in _BACKGROUND_EVENTS
    )
    save_checkpoint(
        store,
        "alice",
        messages,
        branch={"turn_index": 2, "branch_id": 1, "parent_branch_path": [[1, 1]]},
        watermark=6,
    )
    prepared = _prepare(store, events, {1: 1, 2: 1})
    assert prepared is not None
    assert len(prepared["messages"]) == len(messages)
    assert prepared["messages"][4]["content"] == "tunnel up"
    assert prepared["messages"][4]["metadata"]["result_event_id"] == 5


@pytest.mark.parametrize("mode", ["other_branch", "truncate"])
def test_unknown_origin_checkpoint_is_not_reused_on_divergence(store, mode):
    messages = [
        _SUMMARY,
        _user("private peer work", 0, branch_id=0),
        _user("original input", 1),
        {"role": "assistant", "content": "original answer"},
    ]
    save_checkpoint(
        store,
        "alice",
        messages,
        branch={"turn_index": 1, "branch_id": 1, "parent_branch_path": []},
        watermark=2,
    )
    events = [
        _event(1, "user_message", 1, content="original input"),
        _event(2, "text", 1, content="original answer"),
        {**_event(3, "user_message", 1, content="edited input"), "branch_id": 2},
    ]
    prepared = prepare_snapshot(
        store,
        "alice",
        events,
        {1: 2} if mode == "other_branch" else {1: 1},
        before_turn=1 if mode == "truncate" else None,
        replay=replay_with_settled_tools,
        needs_replay=snapshot_needs_settled_tool_replay,
        keep_delivered_pending=True,
    )
    assert prepared is None


@pytest.mark.parametrize(
    "unsafe",
    [
        "unselected_call",
        "missing_call",
        "wrong_provider_id",
        "non_assistant_announcement",
        "duplicate_call",
        "duplicate_result",
        "after_watermark",
        "same_event_id",
        "covered_result",
    ],
)
@pytest.mark.parametrize("identity_key", ["job_id", "call_id"])
def test_pending_result_repair_requires_unambiguous_checkpoint_evidence(
    store, unsafe, identity_key
):
    messages = [_SUMMARY, *_background_messages(False)]
    if identity_key == "call_id":
        messages[3]["metadata"]["call_id"] = messages[3]["metadata"].pop("job_id")
    events = copy.deepcopy(_BACKGROUND_EVENTS)
    if unsafe == "unselected_call":
        events[1]["branch_id"] = 2
    elif unsafe == "missing_call":
        events.pop(1)
    elif unsafe == "wrong_provider_id":
        messages[3]["tool_call_id"] = "wrong"
    elif unsafe == "non_assistant_announcement":
        messages[2]["role"] = "user"
    elif unsafe == "duplicate_call":
        events.insert(2, {**events[1], "event_id": 5})
    elif unsafe == "duplicate_result":
        events.insert(3, {**events[2], "event_id": 5})
    elif unsafe == "after_watermark":
        events[2]["event_id"] = 6
    elif unsafe == "same_event_id":
        events[2]["event_id"] = events[1]["event_id"]
    elif unsafe == "covered_result":
        events.append(
            _event(
                5,
                "compact_complete",
                1,
                summary="older work",
                round=1,
                replaced_from_event_id=3,
                replaced_to_event_id=3,
                compact_path=[[1, 1]],
                compact_result_event_ids=[3],
            )
        )
    save_checkpoint(
        store,
        "alice",
        messages,
        branch={"turn_index": 1, "branch_id": 1, "parent_branch_path": []},
        watermark=(
            5
            if unsafe in {"duplicate_call", "duplicate_result", "covered_result"}
            else 4
        ),
    )
    prepared = _prepare(store, events, {1: 1})
    if prepared is not None:
        assert prepared["messages"][3] == messages[3]
    assert store.load_conversation("alice") == messages


def _userless_events(turn_two: str) -> list[dict]:
    events = [
        _event(1, "user_message", 1, content="u1"),
        _event(2, "text", 1, content="a1"),
    ]
    if turn_two == "typed":
        events.append(_event(3, "user_message", 2, [[1, 1]], content="typed"))
    if turn_two in ("typed", "triggered"):
        if turn_two == "triggered":
            events.append(_event(3, "trigger_fired", 2, [[1, 1]]))
        events.append(_event(4, "text", 2, [[1, 1]], content="a2"))
    return events + [
        _event(5, "user_message", 3, [[1, 1], [2, 1]], content="u3"),
        _event(6, "text", 3, [[1, 1], [2, 1]], content="a3"),
    ]


@pytest.mark.parametrize("turn_two", ["triggered", "unrecorded", "typed"])
def test_unselected_userless_turn_does_not_break_an_exact_match(
    store: SessionStore, turn_two: str
) -> None:
    messages = [
        _SUMMARY,
        _user("u1", 1),
        {"role": "assistant", "content": "a1"},
        _user("u3", 3),
        {"role": "assistant", "content": "a3"},
    ]
    save_checkpoint(
        store,
        "alice",
        copy.deepcopy(messages),
        branch={
            "turn_index": 3,
            "branch_id": 1,
            "parent_branch_path": [[1, 1], [2, 1]],
        },
        watermark=6,
    )

    prepared = _prepare(store, _userless_events(turn_two), {1: 1, 3: 1})

    if turn_two == "typed":
        # A typed turn the view skips is a real divergence.
        assert prepared is None
    else:
        assert prepared is not None
        assert [m["content"] for m in prepared["messages"]] == [
            m["content"] for m in messages
        ]


_CONTINUED_EVENTS = [
    _event(1, "user_message", 1, content="u1"),
    _event(2, "text", 1, content="a1"),
    _event(3, "user_message", 2, [[1, 1]], content="u2"),
    _event(4, "text", 2, [[1, 1]], content="a2"),
    {**_event(5, "user_message", 1, content="u1 edited"), "branch_id": 2},
]


@pytest.mark.parametrize(
    ("selected", "accepted"), [({1: 1, 2: 1}, True), ({1: 2}, False)]
)
def test_checkpoint_continued_by_later_turns_keeps_its_prefix(
    store: SessionStore, selected: dict[int, int], accepted: bool
) -> None:
    messages = [
        _SUMMARY,
        _user("u1", 1),
        _user("[Channel 'assets' from opus]: note", origin_known=False),
        {"role": "assistant", "content": "a1"},
    ]
    save_checkpoint(
        store,
        "alice",
        copy.deepcopy(messages),
        branch={"turn_index": 1, "branch_id": 1, "parent_branch_path": []},
        watermark=2,
    )

    prepared = _prepare(store, copy.deepcopy(_CONTINUED_EVENTS), selected)

    if not accepted:
        # An edit of turn 1 diverges inside the checkpoint's own path.
        assert prepared is None
        return
    assert prepared is not None
    contents = [m["content"] for m in prepared["messages"]]
    assert contents[: len(messages)] == [m["content"] for m in messages]
    assert contents[len(messages) :] == ["u2", "a2"]


def test_mid_turn_batch_delivery_is_recognised() -> None:
    batch = _user(
        "[Tool bg completed]\nout\n\n[Tool other failed]\nboom", origin_known=False
    )
    mixed = _user(
        [
            {"type": "text", "text": "typed note"},
            {"type": "text", "text": "[Tool late completed]\nresult"},
        ],
        origin_known=False,
    )
    typed = _user("[Tool bg completed]\nout", 1)

    assert result_identities(batch) == {"bg", "other"}
    assert delivered_jobs([batch, mixed]) == {"bg", "other", "late"}
    # A message the user typed is never read as a tool delivery.
    assert result_identities(typed) == set()


def _round(eid: int, call: str, *, result: bool = True, parent=None) -> list[dict]:
    """Events of one native round: start, text, call, reply, and maybe the result."""
    message = _reply(call)
    events = [
        _event(eid, "assistant_round_start", 1),
        _event(eid + 1, "text_chunk", 1, content=f"step {call}"),
        _event(eid + 2, "tool_call", 1, call_id=call, tool_call_id=call, name="t"),
        _event(
            eid + 3, "assistant_message", 1, round_start_event_id=eid, message=message
        ),
    ]
    if result:
        output = {"call_id": call, "tool_call_id": call, "name": "t"}
        events.append(_event(eid + 4, "tool_result", 1, output=f"out {call}", **output))
    return events


def _reply(call: str) -> dict:
    function = {"name": "t", "arguments": "{}"}
    calls = [{"id": call, "type": "function", "function": function}]
    return {"role": "assistant", "content": f"step {call}", "tool_calls": calls}


def _result(call: str) -> dict:
    return {
        "role": "tool",
        "content": f"out {call}",
        "tool_call_id": call,
        "name": "t",
        "metadata": {"tool_result_phase": "final", "job_id": call},
    }


@pytest.mark.parametrize(
    ("watermark", "saved"),
    [
        # The compaction ran between two rounds.
        (15, ["b"]),
        # It landed while round "c" streamed: the reply is not in it yet.
        (17, ["b"]),
        # The reply is in the checkpoint, its event was still queued.
        (18, ["b", "c"]),
        # The summary covers every finished round.
        (15, []),
    ],
)
def test_checkpoint_saved_mid_turn_keeps_its_summary(store, watermark, saved):
    events = [_event(1, "user_message", 1, content="go")]
    for eid, call in ((6, "a"), (11, "b"), (16, "c"), (21, "d")):
        events += _round(eid, call)
    messages = [_SUMMARY, _user("go", 1)]
    for call in saved:
        messages += [_reply(call), _result(call)]
    if watermark == 18:
        messages.pop()
    save_checkpoint(
        store,
        "alice",
        copy.deepcopy(messages),
        branch={"turn_index": 1, "branch_id": 1, "parent_branch_path": []},
        watermark=watermark,
    )

    prepared = _prepare(store, events, {1: 1})

    assert prepared is not None
    calls = [
        call["id"] for m in prepared["messages"] for call in m.get("tool_calls") or []
    ]
    results = [m["tool_call_id"] for m in prepared["messages"] if m["role"] == "tool"]
    assert calls == results == (["b", "c", "d"] if saved else ["c", "d"])
    assert prepared["messages"][:2] == messages[:2]


def test_mid_turn_checkpoint_without_round_starts_is_replayed(store):
    events = [
        _event(1, "user_message", 1, content="go"),
        _event(2, "text", 1, content="first"),
        _event(3, "text", 1, content="second"),
    ]
    save_checkpoint(
        store,
        "alice",
        [_SUMMARY, _user("go", 1)],
        branch={"turn_index": 1, "branch_id": 1, "parent_branch_path": []},
        watermark=2,
    )
    assert _prepare(store, events, {1: 1}) is None


@pytest.mark.parametrize("finished", [True, False])
def test_repeated_replies_do_not_move_the_cut(store, finished):
    """Text-format rounds carry no call ids, so equal replies look alike."""
    reply = {"role": "assistant", "content": "again"}
    feedback = {"kind": "tool_results", "turn_index": 1, "branch_id": 1}
    events = [_event(1, "user_message", 1, content="go")]
    for eid in (2, 5, 8):
        events += [
            _event(eid, "assistant_round_start", 1),
            _event(eid + 1, "text_chunk", 1, content="again"),
            _event(
                eid + 2, "assistant_message", 1, round_start_event_id=eid, message=reply
            ),
        ]
    results = [
        {"role": "user", "content": f"result {n}", "metadata": dict(feedback)}
        for n in (1, 2)
    ]
    messages = [_SUMMARY, _user("go", 1), reply, results[0]]
    if finished:
        messages += [reply, results[1]]
    save_checkpoint(
        store,
        "alice",
        copy.deepcopy(messages),
        branch={"turn_index": 1, "branch_id": 1, "parent_branch_path": []},
        watermark=7 if finished else 6,
    )

    prepared = _prepare(store, events, {1: 1})

    contents = [m["content"] for m in prepared["messages"]]
    assert contents[:4] == [_SUMMARY["content"], "go", "again", "result 1"]
    assert contents.count("again") == 3


def _mid_turn(store, messages, watermark, events):
    save_checkpoint(
        store,
        "alice",
        copy.deepcopy(messages),
        branch={"turn_index": 1, "branch_id": 1, "parent_branch_path": []},
        watermark=watermark,
    )
    prepared = _prepare(store, events, {1: 1})
    assert prepared is not None
    return prepared["messages"]


def _calls(messages: list[dict]) -> list[str]:
    return [call["id"] for m in messages for call in m.get("tool_calls") or []]


@pytest.mark.parametrize("answered", [False, True])
@pytest.mark.parametrize("reused_ids", [False, True])
def test_checkpoint_ahead_of_its_watermark_repeats_no_round(
    store, answered, reused_ids
):
    """The messages hold round "c", the watermark ends before it began."""
    events = [_event(1, "user_message", 1, content="go")]
    for eid, call in ((6, "a"), (11, "b"), (16, "c"), (21, "d")):
        events += _round(eid, call)
    messages = [_SUMMARY, _user("go", 1), _reply("b"), _result("b"), _reply("c")]
    if answered:
        messages.append(_result("c"))
    watermark = 15
    if reused_ids:
        # Every round calls "a" again, so only the covered round may match.
        events = [_event(1, "user_message", 1, content="go")]
        for eid in (6, 11, 16):
            events += _round(eid, "a")
        messages = [_SUMMARY, _user("go", 1), _reply("a"), _result("a")]
        watermark = 10

    resumed = _mid_turn(store, messages, watermark, events)

    assert _calls(resumed) == (["a"] * 3 if reused_ids else ["b", "c", "d"])
    assert [m["tool_call_id"] for m in resumed if m["role"] == "tool"] == _calls(
        resumed
    )


@pytest.mark.parametrize("recorded", [[], ["c"]])
def test_reply_held_by_the_checkpoint_keeps_calls_the_log_lost(store, recorded):
    """A process killed while it dispatched the round's two calls."""
    events = [_event(1, "user_message", 1, content="go"), *_round(6, "b")]
    events += [
        _event(11, "assistant_round_start", 1),
        _event(12, "text_chunk", 1, content="step c"),
    ]
    for call in recorded:
        ids = {"call_id": call, "tool_call_id": call}
        events.append(_event(13, "tool_call", 1, name="t", args={}, **ids))
    reply = _reply("c")
    reply["tool_calls"] += _reply("d")["tool_calls"]
    messages = [_SUMMARY, _user("go", 1), _reply("b"), _result("b"), reply]

    resumed = _mid_turn(store, messages, 11, events)

    assert [m["content"] for m in resumed].count("step c") == 1
    assert _calls(resumed) == ["b", "c", "d"]
    results = [m["tool_call_id"] for m in resumed if m["role"] == "tool"]
    assert results == ["b", *recorded]


def test_text_reply_held_by_the_checkpoint_is_not_repeated(store):
    events = [
        _event(1, "user_message", 1, content="go"),
        *_round(6, "b"),
        _event(11, "assistant_round_start", 1),
        _event(12, "text_chunk", 1, content="all done"),
    ]
    messages = [_SUMMARY, _user("go", 1), _reply("b"), _result("b")]
    messages.append({"role": "assistant", "content": "all done"})
    resumed = _mid_turn(store, messages, 11, events)
    assert [m["content"] for m in resumed].count("all done") == 1


@pytest.mark.parametrize("finished", [True, False])
def test_background_placeholder_after_the_reply_repeats_no_round(store, finished):
    """The call's acknowledgment is in the checkpoint before its round ended."""
    events = [_event(1, "user_message", 1, content="go"), *_round(6, "b")]
    events += _round(11, "c", result=False)[: None if finished else -1]
    pending = {"tool_result_phase": "pending", "job_id": "c"}
    messages = [_SUMMARY, _user("go", 1), _reply("b"), _result("b"), _reply("c")]
    messages.append({**_result("c"), "content": "running", "metadata": pending})

    resumed = _mid_turn(store, messages, 12, events)

    assert _calls(resumed) == ["b", "c"]
    assert [m["tool_call_id"] for m in resumed if m["role"] == "tool"] == ["b", "c"]


@pytest.mark.parametrize("answered", [True, False])
@pytest.mark.parametrize("held", [True, False])
def test_input_recorded_before_the_checkpoint_is_kept_once(store, answered, held):
    """The compaction finished as a turn began: its input may not be in it yet."""
    parent = [(1, 1)]
    events = [_event(1, "user_message", 1, content="go"), *_round(6, "b")]
    events.append(_event(20, "user_message", 2, parent=parent, content="next"))
    if answered:
        events += [
            {**event, "turn_index": 2, "parent_branch_path": parent}
            for event in _round(21, "c")
        ]
    messages = [_SUMMARY, _user("go", 1), _reply("b"), _result("b")]
    if held:
        messages.append(_user("next", 2))
    save_checkpoint(
        store,
        "alice",
        messages,
        branch={"turn_index": 2, "branch_id": 1, "parent_branch_path": parent},
        watermark=20,
    )

    prepared = _prepare(store, events, {1: 1, 2: 1})

    asked = [m["content"] for m in prepared["messages"] if m["role"] == "user"]
    assert asked == ["go", "next"]
    assert _calls(prepared["messages"]) == (["b", "c"] if answered else ["b"])


def test_a_slip_recorded_after_the_checkpoint_joins_the_saved_message(store):
    messages = [_user("go", 1)]
    branch = {"turn_index": 1, "branch_id": 1, "parent_branch_path": []}
    save_checkpoint(store, "alice", messages, branch=branch, watermark=1)
    events = [
        _event(1, "user_message", 1, content="go"),
        _event(2, "slip", 1, slip_id="s1", source="notes", slip_text="a note"),
        _event(3, "assistant_round_start", 1),
        _event(4, "text", 1, content="done"),
    ]
    prepared = _prepare(store, events, {1: 1})["messages"]
    assert [(m["role"], m["content"]) for m in prepared] == [
        ("user", "go"),
        ("assistant", "done"),
    ]
    assert [slip.text for slip in placed_slips(prepared[0]["metadata"])] == ["a note"]


@pytest.mark.parametrize("answered", [True, False])
@pytest.mark.parametrize("held", [True, False])
@pytest.mark.parametrize(
    "beside", ["nothing", "a killed job", "the same before", "a picture before"]
)
def test_a_creatures_message_recorded_before_the_checkpoint_is_kept_once(
    store, answered, held, beside
):
    """The same for a message of another creature, which opens no turn of its own.

    A resume saves the word that a job was killed behind the message.
    """
    text = "[direct from lead] look at this"
    events = [_event(1, "user_message", 1, content="go"), *_round(6, "b")]
    picture = {"type": "image_url", "image_url": {"url": "data:image/png;base64,AA"}}
    seen = [{"type": "text", "text": "see"}, picture]
    before = {"the same before": [text], "a picture before": [seen]}.get(beside, [])
    behind = ["[Tool bash_1 cancelled]"] if beside == "a killed job" and held else []
    for number, one in enumerate([*before, text], 21 - len([*before, text])):
        events.append(
            _event(number, "inbound_message", 1, content=one, pending_id=f"p{number}")
        )
    if answered:
        events += _round(21, "c")
    messages = [_SUMMARY, _user("go", 1), _reply("b"), _result("b")]
    messages += [_user(one, 1, kind="inbound_message") for one in before]
    if held:
        messages.append(_user(text, 1, kind="inbound_message"))
    messages += [_user(one, 1, kind="tool_results") for one in behind]
    save_checkpoint(
        store,
        "alice",
        messages,
        branch={"turn_index": 1, "branch_id": 1, "parent_branch_path": []},
        watermark=20,
    )

    prepared = _prepare(store, events, {1: 1})

    asked = [m["content"] for m in prepared["messages"] if m["role"] == "user"]
    assert asked[0] == "go"
    assert str(asked).count(text) == [*before, text].count(text)
    assert str(asked).count("data:image") == before.count(seen)
    assert _calls(prepared["messages"]) == (["b", "c"] if answered else ["b"])
