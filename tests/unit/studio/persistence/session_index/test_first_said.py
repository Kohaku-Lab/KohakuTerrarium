"""What was said first, of a session that goes on."""

from contextlib import closing

from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.persistence.session_index.first_said import (
    first_said_in,
    heard_before,
)


def test_a_session_nobody_spoke_in_has_each_event_read_once(tmp_path):
    """Such a session is asked again after each turn, for as long as it lives."""
    with closing(SessionStore(tmp_path / "gem.kohakutr")) as store:
        store.init_meta("gem", "agent", "", "", ["gem"])
        read = []
        iterate = store.iter_events

        def watched(agent, start=0):
            for seq, event in iterate(agent, start):
                read.append(seq)
                yield seq, event

        store.iter_events = watched
        kept = {}
        for turn in range(5):
            store.append_event("gem", "text_chunk", {"content": f"turn {turn}"})
            meta = store.load_meta()
            assert first_said_in(store, meta, lambda _: None) == ""
            assert first_said_in(store, meta, lambda _: None, heard=kept) == ""
        assert len(read) == 2 * len(set(read))
        store.append_event("gem", "user_input", {"content": "Good evening."})
        for heard in (None, kept):
            said = first_said_in(store, meta, lambda _: None, heard=heard)
            assert said == "Good evening."


def test_what_was_heard_counts_only_for_the_same_session():
    row = {"conversation_id": "a", "heard": {"gem": [7, "Hello", "", ""]}}
    assert heard_before(row, {"conversation_id": "a"}) == row["heard"]
    assert heard_before(row, {"conversation_id": "b"}) == {}
    assert heard_before({"conversation_id": "a"}, {"conversation_id": "a"}) == {}
    assert heard_before(None, {}) == {}
