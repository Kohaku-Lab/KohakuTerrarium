"""Tests for strict raw-event history prefix selection."""

from copy import deepcopy

import pytest

from kohakuterrarium.session.history.raw import (
    InvalidRawHistoryEventError,
    MissingRawHistoryError,
    TargetUserMessageConflictError,
    TargetUserMessageLineageError,
    TargetUserMessageNotFoundError,
    UserMessageSelector,
    append_user_event_pair,
    select_raw_history_prefix,
)
from kohakuterrarium.session.store import SessionStore


def _event(
    event_id: int,
    event_type: str,
    *,
    turn: int | None = None,
    branch: int | None = None,
    path: list[list[int]] | None = None,
    content: str = "",
    **extra,
):
    event = {"event_id": event_id, "type": event_type}
    if turn is not None:
        event["turn_index"] = turn
    if branch is not None:
        event["branch_id"] = branch
    if path is not None:
        event["parent_branch_path"] = path
    if content:
        event["content"] = content
    event.update(extra)
    return event


def _branched_events():
    return [
        _event(1, "user_message", turn=1, branch=1, path=[], content="old one"),
        _event(2, "text_chunk", turn=1, branch=1, path=[], content="old reply"),
        _event(3, "user_message", turn=2, branch=1, path=[[1, 1]], content="old two"),
        _event(4, "text_chunk", turn=2, branch=1, path=[[1, 1]], content="old tail"),
        _event(5, "user_message", turn=1, branch=2, path=[], content="new one"),
        _event(6, "text_chunk", turn=1, branch=2, path=[], content="new reply"),
        _event(7, "user_message", turn=2, branch=2, path=[[1, 2]], content="new two"),
        _event(8, "text_chunk", turn=2, branch=2, path=[[1, 2]], content="after"),
    ]


def _select(events, event_id=3, turn=2, branch=1, view=None):
    return select_raw_history_prefix(
        events,
        selector=UserMessageSelector(event_id, turn, branch),
        branch_view=view or {turn: branch},
    )


@pytest.mark.parametrize("coordinates", [(None, None, None), (2, 3, [(1, 1)])])
def test_pair_returns_canonical_identity_without_mutating_payload(
    tmp_path, coordinates
):
    store = SessionStore(tmp_path / "pair.kohakutr")
    turn, branch, path = coordinates
    payload = {"content": "same wording", "request_id": "request"}
    observed = []

    def record(key, event):
        observed.append((key, deepcopy(event)))
        if event["type"] == "user_message":
            store.append_event("other", "processing_end", {})

    store.subscribe(record)
    try:
        identities = [
            append_user_event_pair(store, "alice", payload, turn, branch, path)
            for _ in range(2)
        ]
        canonical = [
            (key, event) for key, event in observed if event["type"] == "user_message"
        ]
        assert identities == [(key, event["event_id"]) for key, event in canonical]
        assert identities[0] != identities[1]
        assert [event["type"] for _, event in observed] == [
            "user_input",
            "user_message",
            "processing_end",
            "user_input",
            "user_message",
            "processing_end",
        ]
        for (key, event_id), (_, expected) in zip(identities, canonical):
            assert store.events[key] == expected
            assert expected["event_id"] == event_id
            assert expected["content"] == "same wording"
            if turn is not None:
                assert (expected["turn_index"], expected["branch_id"]) == (turn, branch)
                assert expected["parent_branch_path"] == [[1, 1]]
        assert payload == {"content": "same wording", "request_id": "request"}
    finally:
        store.unsubscribe(record)
        store.close()


def test_a_pair_that_replaces_a_message_keeps_where_it_came_from(tmp_path):
    store = SessionStore(tmp_path / "replace.kohakutr")
    try:
        web = {"content": "a", "source": "web"}
        append_user_event_pair(store, "alice", web, 1, 1, [])
        append_user_event_pair(store, "alice", {"content": "b"}, 2, 1, [(1, 1)])
        for turn, content in ((1, "a2"), (2, "b2"), (9, "c")):
            append_user_event_pair(
                store, "alice", {"content": content}, turn, 2, [], replaces=(turn, 1)
            )
        own = {"content": "a3", "source": "cli"}
        append_user_event_pair(store, "alice", own, 1, 3, [], replaces=(1, 1))

        found = {
            event["content"]: event.get("source")
            for event in store.get_events("alice")
            if event["type"] == "user_message"
        }
        assert found == {
            "a": "web",
            "b": None,
            "a2": "web",
            "b2": None,
            "c": None,
            "a3": "cli",
        }
    finally:
        store.close()


def test_selects_plain_uncompacted_history_before_target():
    events = [
        _event(1, "system_prompt_set", content="system"),
        _event(2, "user_message", turn=1, branch=1, path=[], content="first"),
        _event(3, "text_chunk", turn=1, branch=1, path=[], content="answer"),
        _event(4, "user_message", turn=2, branch=1, path=[[1, 1]], content="target"),
        _event(5, "text_chunk", turn=2, branch=1, path=[[1, 1]], content="later"),
    ]

    result = _select(events, event_id=4)

    assert [event["event_id"] for event in result.events] == [1, 2, 3]
    assert result.target["content"] == "target"
    assert result.branch_view == {1: 1, 2: 1}


def test_compaction_and_snapshot_markers_do_not_replace_raw_events():
    events = [
        _event(1, "user_message", turn=1, branch=1, path=[], content="verbatim"),
        _event(2, "text_chunk", turn=1, branch=1, path=[], content="original reply"),
        _event(
            3,
            "compact_replace",
            turn=1,
            branch=1,
            path=[],
            summary_text="invented summary",
            replaced_from_event_id=1,
            replaced_to_event_id=2,
        ),
        _event(4, "snapshot", snapshot=[{"role": "user", "content": "summary"}]),
        _event(5, "user_message", turn=2, branch=1, path=[[1, 1]], content="target"),
    ]

    result = _select(events, event_id=5)

    assert result.events[0]["content"] == "verbatim"
    assert result.events[1]["content"] == "original reply"
    assert result.events[2]["type"] == "compact_replace"
    assert result.events[3]["type"] == "snapshot"


def test_selected_branch_prefix_contains_only_its_lineage_and_excludes_target_tail():
    result = _select(_branched_events(), event_id=7, branch=2, view={1: 2, 2: 2})

    assert [event["event_id"] for event in result.events] == [5, 6]
    assert 7 not in {event["event_id"] for event in result.events}
    assert 8 not in {event["event_id"] for event in result.events}


def test_selection_does_not_modify_old_branch_or_inputs():
    events = _branched_events()
    before = deepcopy(events)

    result = _select(events)
    result.events[0]["content"] = "mutated copy"
    result.target["content"] = "mutated target copy"

    assert events == before


def test_missing_target_is_rejected():
    with pytest.raises(TargetUserMessageNotFoundError, match="does not exist"):
        _select(_branched_events(), event_id=99)


def test_target_outside_selected_branch_is_rejected():
    with pytest.raises(TargetUserMessageLineageError, match="selects branch 2"):
        _select(_branched_events(), view={1: 2, 2: 2})


def test_conflicting_selector_coordinates_are_rejected():
    with pytest.raises(TargetUserMessageConflictError, match="turn/branch"):
        _select(_branched_events(), turn=9)


def test_duplicate_event_identity_is_rejected():
    events = _branched_events()
    events.append(_event(3, "user_message", turn=2, branch=1, content="collision"))

    with pytest.raises(InvalidRawHistoryEventError, match="duplicate raw event_id 3"):
        _select(events)


def test_missing_event_identity_is_rejected():
    events = _branched_events()
    events[0].pop("event_id")

    with pytest.raises(InvalidRawHistoryEventError, match="lacks a positive"):
        _select(events)


def test_incomplete_raw_turn_metadata_is_rejected():
    events = _branched_events()
    events.insert(2, _event(9, "text_chunk", turn=1, content="unattributed"))

    with pytest.raises(MissingRawHistoryError, match="incomplete turn/branch"):
        _select(events)


def test_malformed_explicit_target_ancestry_is_rejected():
    events = _branched_events()
    events[2]["parent_branch_path"] = [[1, 1], ["not-a-turn", 2]]

    with pytest.raises(TargetUserMessageLineageError, match="parent_branch_path"):
        _select(events)


def test_prefix_events_are_detached_copies_that_share_one_path_copy():
    lineage = [[1, 1]]
    events = [
        {"event_id": 1, "type": "user_message", "turn_index": 1, "branch_id": 1},
        {
            "event_id": 2,
            "type": "text",
            "turn_index": 2,
            "branch_id": 1,
            "parent_branch_path": lineage,
            "nested": {"values": [1]},
        },
        {
            "event_id": 3,
            "type": "user_message",
            "turn_index": 2,
            "branch_id": 1,
            "parent_branch_path": lineage,
            "content": "target",
        },
    ]
    prefix = select_raw_history_prefix(
        events, selector=UserMessageSelector(3, 2, 1), branch_view=None
    )
    assert prefix.events == events[:2]
    assert prefix.target == events[2]
    copied = prefix.events[1]
    copied["nested"]["values"].append(2)
    copied["parent_branch_path"].append([9, 9])
    # The caller's events are untouched by edits to the returned copies.
    assert events[1]["nested"] == {"values": [1]}
    assert lineage == [[1, 1]]


def test_a_reading_caller_gets_the_given_events_themselves():
    events = [
        {
            "event_id": 1,
            "type": "text",
            "content": "a",
            "turn_index": 1,
            "branch_id": 1,
        },
        {
            "event_id": 2,
            "type": "user_message",
            "content": ["b"],
            "turn_index": 2,
            "branch_id": 1,
        },
    ]
    selector = UserMessageSelector(2, 2, 1)
    shared = select_raw_history_prefix(events, selector=selector, copy=False)
    detached = select_raw_history_prefix(events, selector=selector)
    assert shared == detached
    assert shared.events[0] is events[0]
    assert detached.events[0] is not events[0]
    # The target is adopted by callers, so it is always a copy.
    assert shared.target["content"] is not events[1]["content"]
