"""What of a running session is in its file, as another program finds it."""

import json

import pytest

from kohakuterrarium.session.run_state import RunTracker
from kohakuterrarium.session.store import SessionStore
from tests.helpers.sessions.saved_lines import save_on
from tests.helpers.system.other_process import run_elsewhere

FOUND = """
import json, sys
from kohakuterrarium.session.store import SessionStore
store = SessionStore.open_readonly(sys.argv[1])
print(json.dumps({
    "events": [e["type"] for e in store.get_events("a")],
    "paths": [e.get("parent_branch_path") for e in store.get_events("a")],
    "run": (store.state.get("run:a") or {}).get("state"),
    "mark": store.state.get("a:mark"),
    "seen": store.meta.get("seen"),
    "said": [m["content"] for m in store.load_conversation("a") or []],
    "covers": (next(store.lines.heads("a"), (0, None))[1] or {}).get("after"),
}))
store.close()
"""
EXECUTE = """
import sqlite3, sys
db = sqlite3.connect(sys.argv[1], isolation_level=None)
db.execute(sys.argv[2])
db.close()
"""
REFUSE = (
    "CREATE TRIGGER refused BEFORE INSERT ON messages "
    "BEGIN SELECT RAISE(ABORT, 'database or disk is full'); END"
)


def _found(store):
    return json.loads(run_elsewhere(FOUND, store.path))


@pytest.fixture
def store(tmp_path):
    # No time gate comes in the way: what is found was committed by the call itself.
    store = SessionStore(tmp_path / "s.kohakutr", flush_every_n_seconds=3600)
    store.init_meta("sid", "agent", "/cfg", "/work", ["a"])
    yield store
    store.close()


# A kill between two of these steps must lose nothing that was to be there at once, and
# a row that waits must not be there before the events it was written after.
def test_what_may_wait_comes_with_what_may_not(store):
    with store.soon():
        store.append_event("a", "text_chunk", {"content": "x"})
        store.state["a:mark"] = 1
        store.meta["seen"] = 1
        assert (store.state["a:mark"], store.meta["seen"]) == (1, 1)
        found = _found(store)
        assert (found["events"], found["mark"], found["seen"]) == ([], None, None)
        store.append_event(
            "a", "user_message", {"content": "y"}, parent_branch_path=[(1, 2)]
        )
    found = _found(store)
    assert found["events"] == ["text_chunk", "user_message"]
    assert (found["paths"][1], found["mark"], found["seen"]) == ([[1, 2]], 1, 1)

    store.append_event("a", "text_chunk", {"content": "z"})
    store.state["a:mark"] = 2
    found = _found(store)
    assert (len(found["events"]), found["mark"]) == (3, 2)


# A creature that the user stopped must not run again after a crash a moment later.
def test_a_stop_and_a_start_by_the_user_do_not_wait(store):
    def submit(write, *args, **kwargs):
        with store.soon():
            write(*args, **kwargs)

    tracker = RunTracker(store, "a", submit)
    tracker.turn_started(turn_id=1)
    assert _found(store)["run"] is None
    tracker.stopped()
    assert _found(store)["run"] == "stopped"
    tracker.started()
    assert _found(store)["run"] == "idle"


def test_what_is_written_as_one_is_there_at_the_end(store):
    said = [{"role": "user", "content": "hi"}]
    with store.as_one():
        store.append_event("a", "text_chunk", {"content": "x"})
        save_on(store, "a", said, [(1, 1)])
        del store.meta["status"]
        store.flush_or_hold()
        assert _found(store)["said"] == []
    found = _found(store)
    assert (found["said"], found["covers"]) == (["hi"], 1)
    assert "status" not in store.meta


# With events of a conversation that is not in the file, the next start would tell the
# model of them by the log, though it had heard them otherwise.
def test_a_conversation_that_could_not_be_written_comes_later(store):
    first, second = ([{"role": "user", "content": text}] for text in ("one", "two"))
    store.append_event("a", "user_message", {"content": "one"})
    save_on(store, "a", first, [(1, 1)])
    store.flush()
    run_elsewhere(EXECUTE, store.path, REFUSE)
    store.append_event("a", "user_message", {"content": "two"})
    save_on(store, "a", second, [(1, 1), (2, 1)])
    assert store.load_conversation("a") == second
    found = _found(store)
    assert found["events"] == ["user_message", "user_message"]
    assert (found["said"], found["covers"]) == (["one"], 1)
    run_elsewhere(EXECUTE, store.path, "DROP TRIGGER refused")
    store.flush()
    found = _found(store)
    assert (found["said"], found["covers"]) == (["two"], 2)
