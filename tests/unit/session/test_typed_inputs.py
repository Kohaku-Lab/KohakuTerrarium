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
    left = [("p2", "edited"), ("p4", "hello")]
    # The model reads the second of the two rows.
    for kind, waiting in (
        ("user_input", [("p1", "hello"), *left]),
        ("user_message", left),
    ):
        event = {"content": "hello", "pending_id": "p1"}
        store.append_event("a", kind, event, turn_index=1, branch_id=1)
        assert _waiting(store) == waiting


def test_one_that_is_sent_again_is_known_to_the_next_process(store, monkeypatch):
    assert ti.take(store, "a", _typed("p1"), sent_as="s1")
    monkeypatch.setattr(rs, "BOOT_ID", "next")
    assert not ti.take(store, "a", _typed("p1"), sent_as="s1")
    # A command is known too, but never put back.
    assert ti.take(store, "a", None, sent_as="s2")
    assert not ti.take(store, "a", None, sent_as="s2")
    rs.set_lifecycle(store, live=True)
    rs.settle_owed(store)
    assert _waiting(store) == []


def test_only_what_the_last_process_left_is_put_back(store, monkeypatch):
    clock = [ti.time.time()]
    monkeypatch.setattr(ti.time, "time", lambda: clock[0])
    ti.take(store, "a", _typed("old"))
    clock[0] += ti.SURELY_LOGGED + 1
    # Neither queued nor recent: a turn has had it.
    ti.take(store, "a", _typed("p1"))
    assert _waiting(store) == [("p1", "hello")]
    # The next processes open the session. The old ones are of no more use once one of
    # them has put them back.
    for boot in ("next", "after"):
        monkeypatch.setattr(rs, "BOOT_ID", boot)
        rs.set_lifecycle(store, live=True)
        assert _waiting(store) == [("p1", "hello")]
    rs.settle_owed(store)
    assert _waiting(store) == []


def test_a_closing_server_keeps_what_its_creatures_drop(store):
    ti.take(store, "a", _typed("p1"))
    rs.mark_shutdown(store)
    ti.settle(store, "a", "p1")
    assert _waiting(store) == [("p1", "hello")]


def test_an_unsent_one_stays_through_every_process_until_it_is_sent(store, monkeypatch):
    ti.take(store, "a", _typed("p1"))
    ti.take(store, "a", _typed("p2", "and this"))
    for boot in ("two", "three"):
        monkeypatch.setattr(rs, "BOOT_ID", boot)
        left = ti.left_waiting(store, "a")
        rs.set_lifecycle(store, live=True)
        for one in left:
            ti.leave_unsent(store, "a", one)
        # What is typed meanwhile does not push it out.
        ti.take(store, "a", _typed(f"new-{boot}"))
        ti.settle(store, "a", f"new-{boot}")
        assert _waiting(store) == [("p1", "hello"), ("p2", "and this")]
    assert all(one["unsent"] for one in ti.left_waiting(store, "a"))
    # One is sent, the other taken back.
    ti.take(store, "a", _typed("p1"))
    ti.settle(store, "a", "p2")
    (sent,) = ti.left_waiting(store, "a")
    assert sent["id"] == "p1" and not sent.get("unsent")
