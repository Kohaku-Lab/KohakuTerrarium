"""Checkpoints whose turns carry the wrong branch, or that lost turns through it."""

from types import SimpleNamespace

import pytest

from kohakuterrarium.session.conversation.snapshot import prepare_snapshot
from kohakuterrarium.session.conversation.message_history import (
    replay_with_settled_tools,
)

SELECTED = {1: 1, 2: 2, 3: 1}


def turn(events, number, branch, question, answer, *, path, extra=()):
    rows = [
        ("user_input", {"content": question}),
        ("user_message", {"content": question}),
        *extra,
        ("text_chunk", {"content": answer}),
        ("processing_end", {}),
    ]
    for kind, fields in rows:
        events.append(
            {
                "type": kind,
                "event_id": len(events) + 1,
                "turn_index": number,
                "branch_id": branch,
                "parent_branch_path": path,
                **fields,
            }
        )


TEXT_TOOL = (("tool_call", {"name": "glob", "call_id": "j1", "args": {}}),)
NATIVE_TOOL = (
    (
        "assistant_tool_calls",
        {"tool_calls": [{"id": "j1", "function": {"name": "glob", "arguments": "{}"}}]},
    ),
    *TEXT_TOOL,
)
WAKE = (("inbound_message", {"content": "note"}),)
JOB = (*NATIVE_TOOL, ("activity:background_result", {"jobs": []}))
TWO_RUNS = (("processing_start", {}), ("processing_end", {}), ("processing_start", {}))


def session(extra=TEXT_TOOL, again="question"):
    """Turn 2 answered twice, on the second branch followed by turn 3."""
    events = []
    turn(events, 1, 1, "hi", "hello", path=[])
    turn(events, 2, 1, "question", "first", path=[(1, 1)], extra=extra)
    turn(events, 2, 2, again, "second", path=[(1, 1)])
    turn(events, 3, 1, "go on", "later", path=[(1, 1), (2, 2)])
    return events


def said(role, content, turn_index=None, branch=None, **metadata):
    if turn_index is not None:
        metadata |= {"turn_index": turn_index, "branch_id": branch}
    return {"role": role, "content": content, "metadata": metadata}


HELLO = [said("user", "hi", 1, 1), said("assistant", "hello")]
SECOND = said("assistant", "second")
LATER = [said("user", "go on", 3, 1), said("assistant", "later")]


def prepared(events, messages, **fields):
    record = {
        "path": [[1, 1], [2, 2], [3, 1]],
        "messages": messages,
        "watermark": events[-1]["event_id"],
        "compact_state": {"compact_count": 0, "last_compact_time": 0.0},
        "context_cutoff_event_id": 0,
        **fields,
    }
    store = SimpleNamespace(state={"a:branch_snapshots": [record]})
    return prepare_snapshot(
        store,
        "a",
        events,
        SELECTED,
        replay=replay_with_settled_tools,
        needs_replay=lambda *_a, **_k: False,
    )


def texts(found):
    return [message["content"] for message in found["messages"]]


@pytest.mark.parametrize("kind", ["tool_results", "inbound_message"])
def test_a_question_left_on_the_old_branch_keeps_its_turn(kind):
    messages = [
        *HELLO,
        said("user", "question", 2, 1),
        said("assistant", "looking"),
        said("user", "what came back", 2, 2, kind=kind, event_id=12),
        SECOND,
        *LATER,
    ]
    found = prepared(session(), messages)
    assert texts(found) == [message["content"] for message in messages]
    question, results = found["messages"][2], found["messages"][4]
    assert question["metadata"] == {"turn_index": 2, "branch_id": 2, "event_id": 12}
    assert "event_id" not in results["metadata"]


def test_turns_after_a_message_of_another_branch_come_from_the_log():
    messages = [*HELLO, said("user", "question", 2, 1), said("assistant", "first")]
    assert texts(prepared(session(()), messages)) == [
        "hi",
        "hello",
        "question",
        "second",
        "go on",
        "later",
    ]


@pytest.mark.parametrize(
    "extra",
    [TEXT_TOOL, WAKE, JOB, TWO_RUNS],
    ids=["tool", "wake", "job", "two runs"],
)
def test_a_checkpoint_without_the_turns_is_not_taken(extra):
    """With no other checkpoint the caller replays the whole log."""
    assert prepared(session(extra), HELLO) is None
    assert prepared(session(extra), [*HELLO, *LATER]) is None


@pytest.mark.parametrize(
    "events",
    [session(()), session(NATIVE_TOOL), session(TEXT_TOOL, again="another question")],
    ids=["plain", "native tool", "edited"],
)
def test_turns_taken_back_on_purpose_stay_away(events):
    assert texts(prepared(events, HELLO)) == ["hi", "hello"]


def test_turns_a_summary_stands_for_are_not_missing():
    summary = said(
        "assistant", "[Previous context summary (compact round 1)]\n\nall of it"
    )
    summary["metadata"]["compact_summary"] = True
    found = prepared(session(), [summary, *LATER])
    assert texts(found) == [summary["content"], "go on", "later"]


def test_turns_before_a_cleared_context_are_not_missing():
    events = session()
    cleared = next(e["event_id"] for e in events if e["turn_index"] == 3) - 1
    found = prepared(events, LATER, context_cutoff_event_id=cleared)
    assert texts(found) == ["go on", "later"]
