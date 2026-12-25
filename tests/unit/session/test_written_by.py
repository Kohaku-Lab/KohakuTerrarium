"""The words of the user in a copy for somebody else get the name of who gave it."""

from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.written_by import sign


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

    assert sign(store, "mira") == {"fern": 2}
    assert sign(store, "jo") == {"fern": 2}, "who wrote first stays"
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
