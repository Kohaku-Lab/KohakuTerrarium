"""Unit tests for ``session/typed_inputs.py``."""

import pytest

import kohakuterrarium.session.run_state as rs
import kohakuterrarium.session.typed_inputs as ti
from kohakuterrarium.session.store import SessionStore


@pytest.fixture
def store(tmp_path):
    s = SessionStore(str(tmp_path / "s.kohakutr"))
    s.init_meta("s", "terrarium", "", ".", ["a"])
    rs.set_lifecycle(s, live=True)
    yield s
    rs.thaw(s)
    s.close(update_status=False)


def _typed(input_id, text="hello"):
    return {"id": input_id, "content": text}


def _waiting(store):
    return [(one["id"], one["content"]) for one in ti.left_waiting(store, "a")]


def test_an_input_waits_until_the_log_has_it_or_it_ended(store):
    for name in ("p1", "p2", "p3", "p4"):
        assert ti.take(store, "a", _typed(name), queued={"p1", "p2", "p3"})
    ti.change(store, "a", "p2", "edited")
    ti.settle(store, "a", "p3")
    event = {"content": "hello", "pending_id": "p1"}
    store.append_event("a", "user_input", event, turn_index=1, branch_id=1)
    assert _waiting(store) == [("p2", "edited"), ("p4", "hello")]


def test_one_that_is_sent_again_is_known_to_the_next_process(store, monkeypatch):
    assert ti.take(store, "a", _typed("p1"), sent_as="s1")
    monkeypatch.setattr(rs, "BOOT_ID", "next")
    assert not ti.take(store, "a", _typed("p1"), sent_as="s1")
    # A command is known too, but never put back.
    assert ti.take(store, "a", None, sent_as="s2")
    assert not ti.take(store, "a", None, sent_as="s2")
    rs.set_lifecycle(store, live=True)
    assert _waiting(store) == []


def test_only_what_the_last_process_left_is_put_back(store, monkeypatch):
    clock = [1000.0]
    monkeypatch.setattr(ti.time, "time", lambda: clock[0])
    ti.take(store, "a", _typed("old"))
    clock[0] += ti.SURELY_LOGGED + 1
    # Neither queued nor recent: a turn has had it.
    ti.take(store, "a", _typed("p1"))
    assert _waiting(store) == [("p1", "hello")]
    # The next process opens the session, and the old ones are of no more use.
    monkeypatch.setattr(rs, "BOOT_ID", "next")
    rs.set_lifecycle(store, live=True)
    assert _waiting(store) == []


def test_a_closing_server_keeps_what_its_creatures_drop(store):
    ti.take(store, "a", _typed("p1"))
    rs.mark_shutdown(store)
    ti.settle(store, "a", "p1")
    assert _waiting(store) == [("p1", "hello")]
