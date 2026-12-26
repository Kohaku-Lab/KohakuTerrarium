"""Whether a saved snapshot can be used, and what an older one lacks."""

import pytest

from kohakuterrarium.session.history.replay import replay_conversation
from kohakuterrarium.session.conversation.older.tagging import (
    backfill_turn_metadata,
    snapshot_has_turn_metadata,
    snapshot_mismatches_path,
)


@pytest.mark.parametrize(
    "tag, path, mismatch",
    [
        (None, [(1, 1), (2, 1)], False),
        ("not-a-dict", [(2, 1)], False),
        ((2, 1, [(1, 1)]), [(1, 1), (2, 1)], False),
        ((2, 1, [(1, 1)]), [(1, 1), (2, 1), (3, 1)], False),
        ((2, 1, [(1, 1)]), [(1, 1), (2, 2)], True),
        ((3, 1, [(1, 1), (2, 1)]), [(0, 0), (1, 1), (2, 1), (3, 1)], False),
        ((3, 1, [(0, 0), (1, 1), (2, 1)]), [(1, 1), (2, 1), (3, 1)], False),
        ((2, 1, [(1, 1)]), [(0, 0), (1, 1), (2, 2)], True),
        ((2, 1, [1, "bad", [1, 1]]), [(1, 1), (2, 1)], False),
        ((2, 1, [1, "bad"]), [(1, 1), (2, 1)], True),
    ],
    ids=[
        "no-tag",
        "broken-tag",
        "same",
        "ancestor",
        "sibling",
        "turn-zero-now",
        "turn-zero-in-tag",
        "sibling-despite-turn-zero",
        "broken-parts-skipped",
        "path-lost",
    ],
)
def test_a_snapshot_of_another_branch_is_not_used(store, tag, path, mismatch):
    if isinstance(tag, tuple):
        turn, branch, above = tag
        tag = {"turn_index": turn, "branch_id": branch, "parent_branch_path": above}
    if tag is not None:
        store.state["alice:snapshot_branch"] = tag
    assert snapshot_mismatches_path(store, "alice", path) is mismatch


def user(text, **metadata):
    message = {"role": "user", "content": text}
    return {**message, "metadata": metadata} if metadata else message


@pytest.mark.parametrize(
    "snapshot, complete",
    [
        ([user("U", turn_index=1, branch_id=1)], True),
        (
            [user("U", turn_index=1, branch_id=1), user("fed", kind="tool_results")],
            True,
        ),
        ([user("U")], False),
        ([user("U", turn_index="1", branch_id=1)], False),
        ([user("U", turn_index=0, branch_id=1)], False),
        ([user("U", turn_index=1, branch_id="1")], False),
        ([user("U", turn_index=1, branch_id=0)], False),
        ([user("U", turn_index=1)], False),
        ([{"role": "user", "content": "U", "metadata": "not-a-dict"}], False),
        ([user("U", turn_index=1, branch_id=1), None], False),
    ],
)
def test_only_positive_numbers_name_the_turn_of_a_message(snapshot, complete):
    assert snapshot_has_turn_metadata(snapshot) is complete


def event(number, turn, kind="user_message", content=None):
    return {
        "event_id": number,
        "type": kind,
        "content": content or f"U{turn}",
        "turn_index": turn,
        "branch_id": 1,
        "parent_branch_path": [(t, 1) for t in range(1, turn)],
    }


def test_an_older_snapshot_gets_what_a_replay_gives():
    events = [
        event(1, 1, "user_input"),
        event(2, 1),
        event(3, 1, "text_chunk", "R1"),
        event(4, 2, "user_input"),
        event(5, 2),
        event(6, 2, "text_chunk", "R2"),
    ]
    replayed = replay_conversation(events, include_metadata=True)
    snapshot = [{"role": m["role"], "content": m["content"]} for m in replayed]
    users = [m for m in backfill_turn_metadata(snapshot, events) if m["role"] == "user"]
    assert users == [m for m in replayed if m["role"] == "user"]
    assert [m["metadata"]["event_id"] for m in users] == [2, 5]


@pytest.mark.parametrize(
    "snapshot, events, numbers",
    [
        ([user("U1"), user("U2")], [event(1, 1), event(2, 2), event(3, 2)], [1, 2]),
        ([None, user("U1"), "junk"], [event(1, 1)], [None, 1, None]),
        (
            [user("U1"), *[user("fed", kind="tool_results")] * 2, user("U2")],
            [event(1, 1), event(2, 2)],
            [1, None, None, 2],
        ),
        (
            [user("U1"), user("from bob", kind="inbound_message"), user("U2")],
            [event(1, 1), event(2, 2)],
            [1, None, 2],
        ),
        ([user("U1")], [event(1, 1, "user_input")], [None]),
    ],
    ids=[
        "event-written-twice",
        "damaged-entries",
        "tool-feedback",
        "of-a-channel",
        "only-an-input",
    ],
)
def test_each_message_gets_the_event_that_can_be_edited(snapshot, events, numbers):
    filled = backfill_turn_metadata(snapshot, events)
    assert len(filled) == len(snapshot)
    for before, after, number in zip(snapshot, filled, numbers):
        if number is not None:
            assert after["metadata"]["event_id"] == number
        elif before == user("U1"):
            assert after["metadata"] == {"turn_index": 1, "branch_id": 1}
        else:
            assert after == before
