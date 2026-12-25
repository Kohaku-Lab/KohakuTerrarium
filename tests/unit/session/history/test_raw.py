"""The recorded events before a message that is answered or written again."""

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
from tests.helpers.sessions.log_rows import exchange, row


@pytest.mark.parametrize("coordinates", [(None, None, None), (2, 3, [(1, 1)])])
def test_a_message_is_recorded_twice_and_known_by_the_second_row(store, coordinates):
    turn, branch, path = coordinates
    payload = {"content": "same wording", "request_id": "request"}
    # Another writer gets a place behind each message.
    store.subscribe(
        lambda key, event: (
            event["type"] == "user_message"
            and store.append_event("other", "processing_end", {})
        )
    )
    known = [
        append_user_event_pair(store, "alice", payload, turn, branch, path)
        for _ in range(2)
    ]
    assert payload == {"content": "same wording", "request_id": "request"}
    events = store.get_events("alice")
    assert [e["type"] for e in events] == ["user_input", "user_message"] * 2
    assert [event_id for _, event_id in known] == [
        events[at]["event_id"] for at in (1, 3)
    ]
    for (key, event_id), event in zip(known, events[1::2]):
        assert store.events[key]["event_id"] == event_id
        assert event["content"] == "same wording"
        assert (event.get("turn_index"), event.get("branch_id")) == (turn, branch)
        if path:
            assert event["parent_branch_path"] == [[1, 1]]


def test_a_message_that_replaces_another_keeps_where_it_came_from(store):
    def record(content, turn, branch, path=(), replaces=None, **data):
        payload = {"content": content, **data}
        append_user_event_pair(
            store, "alice", payload, turn, branch, list(path), replaces=replaces
        )

    record("a", 1, 1, source="web")
    record("b", 2, 1, [(1, 1)])
    record("a2", 1, 2, replaces=(1, 1))
    record("b2", 2, 2, replaces=(2, 1))
    record("c", 9, 2, replaces=(9, 1))
    record("a3", 1, 3, replaces=(1, 1), source="cli")
    assert {
        event["content"]: event.get("source")
        for event in store.get_events("alice")
        if event["type"] == "user_message"
    } == {"a": "web", "b": None, "a2": "web", "b2": None, "c": None, "a3": "cli"}


def events_before():
    """Two turns that were both answered again on a second branch."""
    return [
        row(9, "system_prompt_set", content="system"),
        *exchange(1, (1, 1), [], "1a"),
        row(
            10,
            "compact_replace",
            (1, 1),
            [],
            summary_text="in place of what was said",
            replaced_from_event_id=1,
            replaced_to_event_id=2,
        ),
        *exchange(3, (2, 1), [[1, 1]], "2a"),
        *exchange(5, (1, 2), [], "1b"),
        *exchange(7, (2, 2), [[1, 2]], "2b"),
    ]


def select(events, event_id=3, turn=2, branch=1, view=None, **options):
    selector = UserMessageSelector(event_id, turn, branch)
    return select_raw_history_prefix(
        events, selector=selector, branch_view=view, **options
    )


@pytest.mark.parametrize(
    ("selected", "before", "view"),
    [
        ({"event_id": 3, "branch": 1}, [9, 1, 2, 10], {1: 1, 2: 1}),
        ({"event_id": 7, "branch": 2}, [9, 5, 6], {1: 2, 2: 2}),
        ({"event_id": 7, "branch": 2, "view": {"1": "2"}}, [9, 5, 6], {1: 2, 2: 2}),
        ({"event_id": 5, "turn": 1, "branch": 2}, [9, 3, 4], {1: 2}),
    ],
)
def test_what_was_said_before_a_message_on_its_branch(selected, before, view):
    events = events_before()
    found = select(events, **selected)
    assert [event["event_id"] for event in found.events] == before
    by_id = {event["event_id"]: event for event in events}
    assert found.events == [by_id[event_id] for event_id in before]
    assert found.target == by_id[selected["event_id"]]
    assert found.branch_view == view


def change(at, **fields):
    """The recorded events with ``fields`` of the one at ``at`` replaced."""
    events = events_before()
    events[at] = {k: v for k, v in {**events[at], **fields}.items() if v is not None}
    return events


@pytest.mark.parametrize(
    ("events", "selected", "error"),
    [
        (events_before(), {"event_id": 99}, TargetUserMessageNotFoundError),
        (events_before(), {"event_id": 4}, TargetUserMessageConflictError),
        (events_before(), {"turn": 9}, TargetUserMessageConflictError),
        (events_before(), {"view": {1: 2}}, TargetUserMessageLineageError),
        (events_before(), {"view": {2: 2}}, TargetUserMessageLineageError),
        (events_before(), {"view": {1: 0}}, TargetUserMessageLineageError),
        (events_before(), {"view": {1: "x"}}, TargetUserMessageLineageError),
        (
            change(4, parent_branch_path=[[1, 1], ["x", 2]]),
            {},
            TargetUserMessageLineageError,
        ),
        (
            change(4, parent_branch_path=[[1, 1], [1, 2]]),
            {},
            TargetUserMessageLineageError,
        ),
        (change(4, parent_branch_path=[[2, 1]]), {}, TargetUserMessageLineageError),
        (change(8, event_id=3), {}, InvalidRawHistoryEventError),
        (change(1, event_id=None), {}, InvalidRawHistoryEventError),
        (change(2, branch_id=None), {}, MissingRawHistoryError),
    ],
    ids=[
        "no-such-event",
        "no-message-of-the-user",
        "another-turn",
        "another-branch-before-it",
        "another-branch-of-it",
        "no-branch-number",
        "no-number",
        "path-without-numbers",
        "path-with-two-branches",
        "path-not-before-it",
        "id-twice",
        "id-missing",
        "branch-missing",
    ],
)
def test_a_history_that_is_not_certain_is_refused(events, selected, error):
    with pytest.raises(error):
        select(events, **selected)


def test_the_result_is_a_copy_unless_the_caller_only_reads():
    events = events_before()
    path = [[1, 1]]
    events[4]["parent_branch_path"] = events[5]["parent_branch_path"] = path
    events[2]["content"] = ["a part"]
    before = deepcopy(events)
    found = select(events)
    for event in (*found.events, found.target):
        event["content"] = event["new"] = "changed"
        event.get("parent_branch_path", []).append([9, 9])
    assert events == before

    detached = select(events)
    detached.events[2]["content"].append("changed")
    assert events == before
    shared = select(events, copy=False)
    assert shared == select(events)
    assert shared.events[2] is events[2]
    # Callers go on with the message itself, so it is always a copy.
    shared.target["parent_branch_path"].append([9, 9])
    assert events == before
