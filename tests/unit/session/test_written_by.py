"""What the user said and did in a copy for somebody else gets the name of who gave it."""

import pytest

from kohakuterrarium.session.conversation.written_by import named_event, sign
from kohakuterrarium.session.store import SessionStore

HUMAN = {"sender": "human", "sender_id": None}
MIA = {"sender": "mia", "sender_id": None}
MADE = {"type": "pearl_version", "made_by": "user"}
STOPPED = {"type": "activity:interrupt", "stopped_by": "user"}
HEARD = {"type": "inbound_message", "channel": "team", "from": "human"}


@pytest.mark.parametrize(
    "before, after",
    [
        (STOPPED, {"written_by": "mia"}),
        ({"type": "activity:interrupt"}, {}),
        (MADE | {"change": {"kind": "edited"}}, {"made_by": "creature", "by": "mia"}),
        # The user deleted it, and it stays so.
        (MADE | {"change": {"kind": "deleted"}}, {}),
        ({"type": "memory_changed", "by": "user"}, {"by": "creature:mia"}),
        ({"type": "memory_changed", "by": "creature"}, {}),
        # A word in a channel, as the log of a listener has it.
        (
            HEARD | {"notice": {**HUMAN, "quote": {"sender": "human", "text": "x"}}},
            {"from": "mia", "notice": {**MIA, "quote": {"sender": "mia", "text": "x"}}},
        ),
        # A creature that has the name.
        (HEARD | {"notice": {"sender": "human", "sender_id": "c1"}}, {}),
    ],
)
def test_an_event_says_who_it_was(before, after):
    assert named_event(before, "mia") == {**before, **after}


def test_everything_the_user_said_and_nothing_else_is_signed(tmp_path):
    store = SessionStore(tmp_path / "copy.kohakutr")
    typed = {"content": "hi", "turn_index": 1}
    store.append_event("fern", "user_message", dict(typed))
    store.append_event("fern", "user_input_injected", typed | {"turn_index": 2})
    store.append_event("fern", "user_message", typed | {"written_by": "ada"})
    store.append_event("fern", "text_chunk", {"content": "hello", "turn_index": 7})
    quote = {"sender": "human", "content": "what?"}
    notice = {"sender": "moss", "content": "this", "quote": quote}
    store.append_event("fern", "inbound_message", {"notice": notice})
    for sender, more in (
        ("human", {}),
        ("moss", {}),
        # A creature that has the name.
        ("user", {"sender_id": "user_1"}),
    ):
        store.save_channel_message("room", {"sender": sender, "content": "x", **more})

    last = {"fern": {"turn": 2, "by": "mira"}}
    assert sign(store, "mira") == last
    assert sign(store, "jo") == last, "who wrote first stays"
    events = store.get_events("fern")
    assert [event.get("written_by") for event in events] == [
        "mira",
        "mira",
        "ada",
        None,
        None,
    ]
    assert events[-1]["notice"] == notice | {"quote": quote | {"sender": "mira"}}
    senders = [row["sender"] for row in store.get_channel_messages("room")]
    assert senders == ["mira", "moss", "user"]
    store.close()


@pytest.mark.parametrize(
    "kind, event, is_named",
    [
        ("tool_result", {"error": "no", "output": ""}, True),
        ("tool_result", {"error": "no", "written_by": "ada"}, True),
        ("tool_result", {"output": "ok", "final_state": "done"}, False),
        ("subagent_result", {"interrupted": True}, True),
        ("subagent_result", {"output": "ok"}, False),
        ("subagent_tool", {"activity": "tool_error", "detail": "no"}, True),
        ("subagent_tool", {"activity": "tool_done", "detail": "ok"}, False),
    ],
)
def test_a_call_that_did_not_end_well_says_who_was_its_user(kind, event, is_named):
    """They may have refused or stopped it."""
    event = {"type": kind, "job_id": "j", **event}
    named = event | {"written_by": event.get("written_by", "mira")}
    assert named_event(event, "mira") == (named if is_named else event)
