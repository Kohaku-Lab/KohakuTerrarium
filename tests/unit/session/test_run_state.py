"""Unit tests for :mod:`kohakuterrarium.session.run_state`."""

import json
import subprocess
import sys
import textwrap

import pytest

import kohakuterrarium.session.run_state as rs
from kohakuterrarium.session.output.output import SessionOutput
from kohakuterrarium.session.store import SessionStore


@pytest.fixture
def store(tmp_path):
    s = SessionStore(str(tmp_path / "s.kohakutr"))
    yield s
    rs.thaw(s)
    s.close(update_status=False)


class _Agent:
    def __init__(self, turn=3):
        self.controller = None
        self.session = None
        self._turn_index = turn
        self._branch_id = 1
        self._parent_branch_path = []


def test_write_run_records_each_state_and_keeps_the_turn(store):
    started = rs.write_run(store, "alice", rs.STARTED, turn_id=7, now=100.0)
    assert started == {
        "state": "started",
        "turn_id": 7,
        "started_at": 100.0,
        "last_beat": 100.0,
        "ended_at": None,
        "boot_id": rs.BOOT_ID,
        "boot_at": rs.BOOT_AT,
    }
    rs.write_run(store, "alice", rs.ACTIVE, now=105.0)
    idle = rs.write_run(store, "alice", rs.IDLE, now=110.0)
    assert idle["turn_id"] == 7 and idle["started_at"] == 100.0
    assert (idle["last_beat"], idle["ended_at"]) == (110.0, 110.0)
    assert rs.read_run(store, "alice") == idle
    assert rs.read_runs(store, ["alice", "bob"]) == {"alice": idle, "bob": None}


def test_hosted_at_holds_within_a_boot_and_resets_on_the_next(store, monkeypatch):
    clock = iter([1000.0, 1001.0, 1002.0])
    monkeypatch.setattr(rs.time, "time", lambda: next(clock))
    monkeypatch.setattr(rs, "BOOT_ID", "first")
    first = rs.set_lifecycle(store, live=True)
    drained = rs.set_lifecycle(store, live=True, stop_reason=rs.STOP_SHUTDOWN)
    assert drained["hosted_at"] == first["hosted_at"]
    assert drained["updated_at"] > first["updated_at"]
    monkeypatch.setattr(rs, "BOOT_ID", "second")
    again = rs.set_lifecycle(store, live=True)
    assert again["hosted_at"] > first["hosted_at"]


def test_classify_reads_a_record_left_by_an_earlier_boot():
    old = {"state": rs.ACTIVE, "boot_id": "previous"}
    assert rs.classify(old) == "interrupted"
    assert rs.classify({"state": rs.STARTED, "boot_id": "previous"}) == "interrupted"
    assert rs.classify({"state": rs.ACTIVE, "boot_id": rs.BOOT_ID}) == rs.IDLE
    assert rs.classify({"state": rs.IDLE, "boot_id": "previous"}) == rs.IDLE
    assert rs.classify({"state": rs.STOPPED, "boot_id": "previous"}) == rs.STOPPED
    assert rs.classify(None) == rs.IDLE


def test_lifecycle_tells_user_stop_shutdown_and_crash_apart(store):
    assert rs.stop_reason({}) is None
    rs.set_lifecycle(store, live=True)
    assert rs.stop_reason(rs.read_lifecycle(store)) is None
    assert rs.stop_reason(rs.read_lifecycle(store), boot_id="later") == rs.STOP_CRASH
    rs.set_lifecycle(store, live=True, stop_reason=rs.STOP_SHUTDOWN)
    assert rs.stop_reason(rs.read_lifecycle(store), boot_id="later") == rs.STOP_SHUTDOWN
    rs.set_lifecycle(store, live=False, stop_reason=rs.STOP_USER)
    assert rs.stop_reason(rs.read_lifecycle(store), boot_id="later") == rs.STOP_USER
    assert rs.stop_reason({"live": False}) == rs.STOP_USER


def test_a_session_in_a_node_process_is_live_while_that_process_runs():
    lifecycle = {"live": True, "boot_id": rs.new_node_boot(), "stop_reason": None}
    assert rs.stop_reason(lifecycle) is None
    assert rs.saved_stop_reason({"lifecycle": lifecycle}) is None
    rs.end_node_boot(lifecycle["boot_id"])
    assert rs.stop_reason(lifecycle) == rs.STOP_CRASH
    assert rs.is_this_boot(lifecycle["boot_id"])


def test_only_its_machine_tells_what_became_of_a_session_that_ran_elsewhere():
    elsewhere = {"live": True, "boot_id": "another", "stop_reason": None}

    def reason(**row):
        return rs.saved_stop_reason({"lifecycle": elsewhere, **row})

    assert reason() == "crash"
    assert reason(node_id="w1") == "away"
    assert reason(node_id="w1", status="completed") == "user"
    for told in ("crash", "shutdown", "user"):
        ended = {**elsewhere, "live": False, "stop_reason": told}
        assert reason(node_id="w1", lifecycle=ended) == told
    assert reason(node_id="w1", lifecycle={}) is None


def test_mark_shutdown_records_the_reason_and_freezes_the_records(store):
    rs.set_lifecycle(store, live=True)
    rs.write_run(store, "alice", rs.ACTIVE, now=1.0)
    rs.mark_shutdown(store)
    assert rs.read_lifecycle(store)["stop_reason"] == rs.STOP_SHUTDOWN
    assert rs.write_run(store, "alice", rs.STOPPED) is None
    assert rs.read_run(store, "alice")["state"] == rs.ACTIVE
    rs.thaw(store)
    assert rs.write_run(store, "alice", rs.IDLE)["state"] == rs.IDLE


def test_whoever_was_left_alone_closed_in_order_but_was_not_told_to_end(
    store, monkeypatch
):
    monkeypatch.setattr(rs, "_left_alone", False)
    rs.set_lifecycle(store, live=True)
    rs.write_run(store, "alice", rs.STARTED)
    rs.mark_shutdown(store)
    told = rs.read_lifecycle(store)
    assert rs.ended_in_order(told) and rs.told_to_end(told)
    assert not rs.cut_off_in(rs.read_run(store, "alice"), told).get("unexpected")

    rs.leave_alone()
    rs.mark_shutdown(store)
    alone = rs.read_lifecycle(store)
    assert rs.ended_in_order(alone) and not rs.told_to_end(alone)
    assert rs.stop_reason(alone, boot_id="later") == rs.STOP_CRASH
    assert rs.cut_off_in(rs.read_run(store, "alice"), alone)["unexpected"]
    # The next process that hosts it begins anew.
    rs.set_lifecycle(store, live=True)
    assert "left_alone" not in rs.read_lifecycle(store)


def test_mark_shutdown_leaves_a_session_that_is_not_live_alone(store):
    rs.set_lifecycle(store, live=False, stop_reason=rs.STOP_USER)
    rs.mark_shutdown(store)
    assert rs.read_lifecycle(store)["stop_reason"] == rs.STOP_USER
    assert rs.is_frozen(store)


def test_tracker_beats_at_most_every_interval_and_only_inside_a_turn(
    store, monkeypatch
):
    clock = [1000.0]
    monkeypatch.setattr(rs.time, "monotonic", lambda: clock[0])
    writes = []

    def submit(write, *args, **kwargs):
        write(*args, **kwargs)
        writes.append(rs.read_run(store, "alice")["state"])

    tracker = rs.RunTracker(store, "alice", submit)
    tracker.touch()
    assert writes == []
    tracker.turn_started(turn_id=1)
    clock[0] += rs.BEAT_INTERVAL - 0.1
    tracker.touch()
    clock[0] += 0.2
    tracker.touch()
    tracker.touch()
    tracker.turn_ended()
    clock[0] += 60
    tracker.touch()
    tracker.stopped()
    assert writes == [rs.STARTED, rs.ACTIVE, rs.IDLE, rs.STOPPED]
    assert rs.read_run(store, "alice")["state"] == rs.STOPPED


def test_starting_again_clears_a_stopped_record_and_nothing_else(store):
    tracker = rs.RunTracker(store, "alice", lambda fn, *a, **k: fn(*a, **k))
    tracker.started()
    assert rs.read_run(store, "alice") is None
    tracker.turn_started(turn_id=1)
    tracker.started()
    # A turn cut off by a crash must still read as interrupted after a start.
    assert rs.read_run(store, "alice")["state"] == rs.STARTED
    tracker.stopped()
    assert rs.classify(rs.read_run(store, "alice")) == rs.STOPPED
    tracker.started()
    assert rs.classify(rs.read_run(store, "alice")) == rs.IDLE
    rs.write_run(store, "alice", rs.STOPPED)
    rs.freeze(store)
    try:
        assert rs.clear_stopped(store, "alice") is None
        assert rs.read_run(store, "alice")["state"] == rs.STOPPED
    finally:
        rs.thaw(store)


@pytest.mark.parametrize(
    ("tell", "known"),
    [
        (lambda run: run.stopped(), {"state": rs.STOPPED}),
        (lambda run: run.started(), {"state": rs.IDLE, "paused": False}),
        (lambda run: run.turn_ended(), {"state": rs.IDLE}),
        (lambda run: run.paused(False), {"paused": False}),
    ],
    ids=["stopped", "started", "turn ended", "no longer paused"],
)
def test_what_was_told_before_a_session_closes_counts_and_nothing_after(
    store, tell, known
):
    """Fault: what a user did right before a session closed, or the end of a turn, still
    waited for its turn to be written and was dropped, so the creature came back as it
    was before that."""
    stops = known.get("state") == rs.STOPPED
    rs.write_run(store, "alice", rs.STARTED if stops else rs.STOPPED)
    rs.set_paused(store, "alice", True)
    waiting = []
    run = rs.RunTracker(
        store, "alice", lambda write, *args, **told: waiting.append((write, args, told))
    )
    tell(run)
    rs.freeze(store)
    run.turn_started(9)
    for write, args, told in waiting:
        write(*args, **told)
    record = rs.read_run(store, "alice")
    assert {name: record[name] for name in known} == known
    assert record["turn_id"] != 9


async def test_session_output_brackets_turns_and_stops(store):
    out = SessionOutput("alice", store, _Agent(turn=3))
    await out.on_processing_start()
    await out.drain()
    assert rs.read_run(store, "alice")["state"] == rs.STARTED
    assert rs.read_run(store, "alice")["turn_id"] == 3
    await out.on_processing_end()
    await out.drain()
    assert rs.read_run(store, "alice")["state"] == rs.IDLE
    await out.stop()
    assert rs.read_run(store, "alice")["state"] == rs.STOPPED


async def test_session_output_keeps_the_shutdown_record_through_teardown(store):
    out = SessionOutput("alice", store, _Agent())
    await out.on_processing_start()
    await out.drain()
    rs.mark_shutdown(store)
    await out.on_processing_end()
    await out.stop()
    assert rs.read_run(store, "alice")["state"] == rs.STARTED


_CHILD = textwrap.dedent("""
    import sys
    import kohakuterrarium.session.run_state as rs
    from kohakuterrarium.session.store import SessionStore
    store = SessionStore(sys.argv[1])
    seq = 0
    while True:
        seq += 1
        store.append_event("alice", "text_chunk", {"content": "x" * 200})
        rs.write_run(store, "alice", rs.STARTED, turn_id=seq)
        sys.stdout.write(f"{seq}\\n")
        sys.stdout.flush()
    """)


@pytest.mark.parametrize("records", [1, 300])
def test_a_hard_killed_writer_never_loses_an_acknowledged_record(tmp_path, records):
    path = str(tmp_path / "kill.kohakutr")
    proc = subprocess.Popen(
        [sys.executable, "-c", _CHILD, path], stdout=subprocess.PIPE, text=True
    )
    acked = 0
    for line in proc.stdout:
        if line.strip().isdigit():
            acked = int(line)
        if acked == records:
            proc.kill()
    proc.wait()
    assert acked >= records
    store = SessionStore(path)
    try:
        record = rs.read_run(store, "alice")
        assert record["turn_id"] >= acked, json.dumps(record)
        assert record["state"] == rs.STARTED
    finally:
        store.close(update_status=False)


async def test_a_turn_that_broke_off_is_marked_once_under_its_own_text(
    store, monkeypatch
):
    def boot(name, turn):
        monkeypatch.setattr(rs, "BOOT_ID", name)
        return SessionOutput("alice", store, _Agent(turn))

    def told():
        return [
            (event["type"], event.get("kind"), event["turn_index"], event["branch_id"])
            for event in store.get_events("alice")
            if event["type"] in ("text_chunk", "file_note")
        ]

    output = boot("first", 3)
    await output.on_processing_start()
    await output.write("whole")
    await output.on_processing_end()
    await output.flush()
    assert told() == [("text_chunk", None, 3, 1)]
    # The process ends while the next answer is written.
    output = boot("second", 4)
    await output.on_processing_start()
    await output.write("half an ans" * 60)
    await output.drain()
    broken = [("text_chunk", None, 4, 1), ("file_note", "cut_off", 4, 1)]
    # It is opened again and again, also after the user was left to decide.
    await boot("third", 5).flush()
    assert told()[1:] == broken
    rs.leave_to_user(store, "alice")
    await boot("fourth", 5).flush()
    assert told()[1:] == broken
    output = boot("fifth", 5)
    await output.on_processing_start()
    await output.flush()
    await boot("sixth", 6).flush()
    assert told()[1:] == [*broken, ("file_note", "cut_off", 5, 1)]
