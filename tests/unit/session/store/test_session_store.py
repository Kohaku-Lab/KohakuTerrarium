"""What a session store keeps, tells and lets go of."""

import gc
import json
import os
import shutil
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from contextlib import closing
from pathlib import Path

import pytest
from kohakuvault import KVault

import kohakuterrarium.session.store.events.append as append_module
import kohakuterrarium.session.store.lifecycle.tables as store_tables_mod
from kohakuterrarium.errors import SessionLockedError
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.lifecycle.brief import opened_briefly
from kohakuterrarium.session.store.lifecycle.tables import TABLE_NAMES
from tests.helpers.system.other_process import run_elsewhere

try:
    import resource
except ImportError:
    resource = None

REFUSE_EVENTS = """
import sqlite3, sys
db = sqlite3.connect(sys.argv[1], isolation_level=None)
db.execute(
    "CREATE TRIGGER refused BEFORE INSERT ON events "
    "BEGIN SELECT RAISE(ABORT, 'database or disk is full'); END"
)
db.close()
"""


def _say(store, *contents, agent="a"):
    for content in contents:
        store.append_event(agent, "text", {"content": content})


# ── event ids ─────────────────────────────────────────────────────


def test_events_after_an_id(store):
    _say(store, "1", "2", "3")
    cursor = store.get_events("a")[1]["event_id"]
    tail = store.get_events("a", since_event_id=cursor)
    assert [e["content"] for e in tail] == ["3"]
    assert store.get_events("a", since_event_id=10**9) == []


def test_max_event_id_never_underreports_mirrored_ids(store):
    assert store.max_event_id("a") == 0
    _say(store, "local")
    assert store.max_event_id("a") == store.max_event_id("b") == 1
    store.append_event("a", "text", {"content": "mirrored", "event_id": 500})
    # The last row carries a smaller id than the mirrored one before it.
    _say(store, "local2")
    assert store.max_event_id("a") >= 500


def test_max_event_id_of_a_file_without_a_counter(store, open_store):
    _say(store, "one", "two")
    store.close()
    with closing(KVault(store.path, table="state")) as state:
        state.delete("counters:max_event_id")
    assert open_store().max_event_id("a") == 2


def _counters(path):
    with closing(KVault(str(path), table="state")) as state:
        state.enable_auto_pack()
        return state.get_many(["counters:max_event_id", "counters:exact_event_id"])


def _crash_copy(store, target):
    """A copy of ``store``'s committed file state, as a crash would leave it."""
    store.checkpoint()
    shutil.copyfile(store.path, target)
    return target


class TestEventIdWatermark:
    def test_reserved_per_block_and_exact_after_clean_close(self, open_store):
        block = SessionStore.EVENT_ID_BLOCK
        store = open_store()
        _say(store, *map(str, range(block + 1)))
        store.flush()
        assert _counters(store.path) == [1 + block, None]
        _say(store, *map(str, range(5)))
        store.flush()
        assert _counters(store.path) == [(block + 2) + block, None]
        store.close()
        assert _counters(store.path) == [block + 6, block + 6]
        reopened = open_store()
        assert reopened.global_max_event_id == block + 6
        key, event_id = reopened.append_event("a", "text", {"content": "n"})
        assert event_id == block + 7
        assert key == f"a:e{block + 6:06d}"

    def test_crash_never_reuses_an_assigned_id(self, store, open_store, tmp_path):
        _say(store, *map(str, range(10)))
        crashed = _crash_copy(store, tmp_path / "crashed.kohakutr")
        # Ids 9 and 10 were handed out, but their rows never reached disk.
        with closing(KVault(str(crashed), table="events")) as events:
            events.delete("a:e000008")
            events.delete("a:e000009")
        reopened = open_store("crashed.kohakutr")
        assert reopened.global_max_event_id == 8
        assert reopened.append_event("a", "text", {"content": "after"})[1] > 10

    def test_secondary_writer_close_does_not_vouch_for_the_primary(
        self, store, open_store, tmp_path
    ):
        _say(store, *"123")
        store.flush()
        open_store().close(update_status=False)
        _say(store, *"45678")
        _crash_copy(store, tmp_path / "crashed.kohakutr")
        reopened = open_store("crashed.kohakutr")
        assert reopened.global_max_event_id == 8
        assert reopened.append_event("a", "text", {"content": "x"})[1] > 8

    def test_failed_final_commit_leaves_no_clean_marker(self, store, open_store):
        store.close()
        failing = open_store(flush_every_n_events=1000, flush_every_n_seconds=0)
        _say(failing, "lost in cache")

        run_elsewhere(REFUSE_EVENTS, failing.path)
        failing.close()
        assert _counters(store.path) == [1 + SessionStore.EVENT_ID_BLOCK, 0]

    def test_read_only_store_scans_only_when_asked(self, store, monkeypatch):
        _say(store, *"1234")
        store.flush()
        scans = []
        real_scan = append_module.scan_max_event_id

        def scan(events):
            scans.append(True)
            return real_scan(events)

        monkeypatch.setattr(append_module, "scan_max_event_id", scan)
        with closing(SessionStore.open_readonly(store.path)) as reader:
            assert len(reader.get_events("a")) == 4
            assert scans == []
            assert reader.max_event_id("a") == 4
            assert reader.global_max_event_id == 4
            assert scans == [True]


# ── events ────────────────────────────────────────────────────────


def test_an_event_keeps_its_place(store):
    before = time.time()
    first = store.append_event(
        "alice",
        "user_message",
        {"content": "hi"},
        turn_index=2,
        branch_id=1,
        parent_branch_path=[(0, 1), (1, 1)],
    )
    assert first == ("alice:e000000", 1)
    assert store.append_event("alice", "text", {}) == ("alice:e000001", 2)
    assert store.append_event("bob", "text", {}) == ("bob:e000000", 3)
    event = store.get_events("alice")[0]
    assert before <= event.pop("ts") <= time.time()
    assert event == {
        "type": "user_message",
        "content": "hi",
        "event_id": 1,
        "turn_index": 2,
        "spawned_in_turn": 2,
        "branch_id": 1,
        "parent_branch_path": [[0, 1], [1, 1]],
    }


def test_spawned_in_turn_may_differ_from_the_turn(store):
    store.append_event("a", "x", {}, turn_index=3, spawned_in_turn=99)
    assert store.get_events("a")[0]["spawned_in_turn"] == 99


def test_a_subscriber_is_told_once_until_it_leaves(store):
    told = []

    def tell(key, event):
        told.append((key, event["type"]))

    store.subscribe(tell)
    store.subscribe(tell)
    store.append_event("a", "x", {})
    assert told == [("a:e000000", "x")]
    store.unsubscribe(tell)
    store.unsubscribe(tell)
    store.append_event("a", "x", {})
    assert len(told) == 1


def test_a_failing_subscriber_does_not_stop_an_event(store):
    told = []

    def boom(key, event):
        raise RuntimeError("subscriber boom")

    store.subscribe(boom)
    store.subscribe(lambda key, event: told.append(key))
    store.append_event("a", "x", {})
    assert len(store.get_events("a")) == len(told) == 1


@pytest.mark.parametrize(
    "rows, order",
    [
        ([("a", 200), ("b", 100), ("c", 150)], [100, 150, 200]),
        # The clock was set back: the events of one creature stay in their order.
        ([("a", 100), ("b", 101), ("a", 7200), ("a", 102)], [100, 101, 7200, 102]),
    ],
)
def test_all_events_are_in_order_of_time(store, rows, order):
    for agent, ts in rows:
        store.append_event(agent, "x", {"ts": float(ts)})
    assert [e["ts"] for _, e in store.get_all_events()] == order


class _CountedEvents:
    """Instrument reads while keeping the real native table as the collaborator."""

    def __init__(self, table):
        self.table = table
        self.reads = 0
        self.scans = 0

    def __getattr__(self, name):
        return getattr(self.table, name)

    def __getitem__(self, key):
        self.reads += 1
        return self.table[key]

    def __setitem__(self, key, value):
        self.table[key] = value

    def keys(self, **kwargs):
        self.scans += 1
        return self.table.keys(**kwargs)


def test_event_lookup_reuses_keys_and_tracks_appends(store):
    for i in range(100):
        store.append_event("alice", "text", {"content": str(i), "event_id": 1000 + i})
    table = _CountedEvents(store.events)
    store.events = table
    assert store.get_event_by_id("alice", 1099)["content"] == "99"
    table.reads = table.scans = 0
    assert store.get_event_by_id("alice", 1098)["content"] == "98"
    assert store.get_event_by_id("alice", 9999) is None
    assert (table.reads, table.scans) == (1, 0)
    store.append_event("alice", "text", {"content": "new", "event_id": 42})
    store.append_event("alice", "text", {"content": "duplicate", "event_id": 1099})
    assert store.get_event_by_id("alice", 42)["content"] == "new"
    assert store.get_event_by_id("alice", 1099)["content"] == "99"
    assert table.scans == 0
    store.append_event("bob", "text", {"content": "other", "event_id": 42})
    assert store.get_event_by_id("bob", 42)["content"] == "other"


# ── other records ─────────────────────────────────────────────────

_MESSAGES = [{"role": "user", "content": "hi"}]


@pytest.mark.parametrize(
    ("saved", "loaded"),
    [
        (json.dumps(_MESSAGES), _MESSAGES),
        (json.dumps({"messages": _MESSAGES}), _MESSAGES),
        (json.dumps(42), None),
        (None, None),
    ],
    ids=["list", "wrapped", "number", "none"],
)
def test_conversations_of_older_files(store, saved, loaded):
    store.meta["format_version"] = 3
    if saved is not None:
        store.conversation["a"] = saved
    assert store.load_conversation("a") == loaded


@pytest.mark.parametrize(
    ("field", "load", "value", "absent"),
    [
        ("scratchpad", "load_scratchpad", {"notes": "todo"}, {}),
        ("notes", "load_note_entries", {"n1": "x"}, None),
        ("turn_count", "load_turn_count", 7, 0),
        ("token_usage", "load_token_usage", {"prompt": 100}, {}),
        ("triggers", "load_triggers", [{"name": "t1"}], []),
    ],
)
def test_state_of_an_agent(store, field, load, value, absent):
    assert getattr(store, load)("a") == absent
    store.save_state("a", **{field: value})
    store.save_state("a", compact_count=3)
    assert getattr(store, load)("a") == value
    assert getattr(store, load)("b") == absent
    store.state[f"a:{field}"] = "damaged"
    assert getattr(store, load)("a") == absent


def test_channel_messages_keep_their_order(store):
    for i in range(3):
        store.save_channel_message("ch", {"content": f"m{i}"})
    assert [m["content"] for m in store.get_channel_messages("ch")] == [
        "m0",
        "m1",
        "m2",
    ]


def test_lists_runs_and_finds_exact_job_id(store):
    for run, job in enumerate(("agent_explore_11111111", "agent_explore_22222222")):
        store.save_subagent("p", "explore", run, {"job_id": job, "task": f"t{run}"})
    store.save_subagent("other", "explore", 0, {"job_id": "other-job"})

    runs = store.list_subagent_runs(parent="p", name="explore")
    assert [(row["run"], row["job_id"]) for row in runs] == [
        (0, "agent_explore_11111111"),
        (1, "agent_explore_22222222"),
    ]
    found = store.find_subagent_run("agent_explore_11111111", parent="p")
    assert (found["parent"], found["name"], found["run"]) == ("p", "explore", 0)
    assert found["job_id"] == "agent_explore_11111111"
    assert found["meta"]["task"] == "t0"
    assert store.find_subagent_run("missing", parent="p") is None


def test_what_was_never_saved_is_absent(store):
    assert store.load_job("j") is None
    assert store.load_subagent_meta("p", "explore", 0) is None
    assert store.load_subagent_conversation("p", "explore", 0) is None


def test_a_run_is_told_only_with_its_conversation(store):
    """Whoever reads the metadata of a run in another process reads both."""
    written = []

    class Noted(type(store.subagents)):
        def __setitem__(self, key, value):
            written.append(key)
            super().__setitem__(key, value)

    store.subagents.__class__ = Noted
    store.save_subagent("p", "explore", 0, {"task": "t"}, conv_json="[]")
    assert written == ["p:explore:0:conversation", "p:explore:0:meta"]


def test_an_unreadable_row_costs_only_itself(store, open_store, damage):
    _say(store, "bad", "good")
    for text in ("bad", "good"):
        store.save_channel_message("chat", {"sender": "a", "content": text})
    store.init_meta("sess", "agent", "/p", "/w", ["a"])
    store.close()
    for table, key in (
        ("events", "a:e000000"),
        ("channels", "chat:m000000"),
        ("meta", "config_path"),
    ):
        damage(store.path, table, key)
    reopened = open_store()
    assert [e["content"] for e in reopened.get_events("a")] == ["good"]
    assert [m["content"] for m in reopened.get_channel_messages("chat")] == ["good"]
    meta = reopened.load_meta()
    assert meta["session_id"] == "sess" and "config_path" not in meta


# ── meta ──────────────────────────────────────────────────────────


def test_a_session_has_the_name_of_its_file_until_it_has_one(open_store):
    store = open_store("alice.kohakutr")
    assert store.session_id == "alice"
    store.meta["session_id"] = "stored-id"
    assert store.session_id == "stored-id"


def test_file_uri_opens_the_named_store(tmp_path, monkeypatch):
    cwd = tmp_path / "cwd"
    cwd.mkdir()
    monkeypatch.chdir(cwd)
    real = (tmp_path / "real" / "s.kohakutr").resolve()
    with closing(SessionStore(real.as_uri())) as store:
        assert Path(store.path).resolve() == real
        assert real.is_file()
        assert not (cwd / "file:").exists()


def test_init_meta(store):
    given = {
        "terrarium_name": "swarm",
        "terrarium_channels": [{"name": "chat"}],
        "terrarium_creatures": [{"name": "alice"}, {"name": "bob"}],
        "config_snapshot": {"x": 1},
    }
    store.init_meta("sess-1", "terrarium", "/cfg", "/cwd", ["alice", "bob"], **given)
    meta = store.load_meta()
    assert meta.items() >= given.items()
    assert meta["session_id"] == "sess-1"
    assert meta["config_type"] == "terrarium"
    assert meta["config_path"] == "/cfg"
    assert meta["pwd"] == "/cwd"
    assert meta["agents"] == ["alice", "bob"]
    assert meta["status"] == "running"
    assert meta["conversation_open"]
    store.set_conversation_open(False)
    assert not store.load_meta()["conversation_open"]


def test_an_older_session_gets_an_identity_only_when_it_was_marked(store, open_store):
    store.meta["session_id"] = "legacy"
    assert store.ensure_conversation_id() is None
    assert "conversation_id" not in store.meta
    store.meta["conversation_open"] = True
    first = store.ensure_conversation_id()
    assert first == store.ensure_conversation_id()
    assert store.load_meta()["conversation_id"] == first
    store.close(update_status=False)
    assert open_store().ensure_conversation_id() == first


def test_touch_updates_last_active(store):
    store.init_meta("sess", "agent", "/p", "/w", ["a"])
    first = store.load_meta()["last_active"]
    store.meta["last_active"] = "2020-01-01T00:00:00+00:00"
    store.touch()
    assert store.load_meta()["last_active"] >= first


def test_no_blank_viewer_default(store):
    store.set_viewer_default_agent("")
    assert "viewer_default_agent" not in store.meta


def test_load_meta_discovers_unrecorded_agents(store):
    store.init_meta("sess", "agent", "/p", "/w", ["alice"])
    store.append_event("bob", "user_message", {"content": "x"})
    store.flush()
    assert store.load_meta()["agents"] == ["alice", "bob"]


# ── closing ───────────────────────────────────────────────────────


def test_a_read_only_store_rejects_appends_and_leaves_the_file(store, tmp_path):
    store.init_meta("x", "agent", "/p", "/w", ["a"])
    _say(store, "persisted text")
    store.close(update_status=False)
    path = Path(store.path)
    before = path.read_bytes()
    with closing(SessionStore.open_readonly(path)) as reader:
        assert [e["content"] for e in reader.get_events("a")] == ["persisted text"]
        with pytest.raises(PermissionError):
            _say(reader, "nope")
        reader.flush()
        reader.close(update_status=True)
    # A WAL-shared reader may leave empty sidecars; the file is untouched.
    assert path.read_bytes() == before
    with pytest.raises(FileNotFoundError):
        SessionStore.open_readonly(tmp_path / "absent.kohakutr")


@pytest.mark.parametrize(("update", "status"), [(True, "paused"), (False, "running")])
def test_what_closing_says_of_the_session(store, open_store, update, status):
    store.init_meta("x", "agent", "/p", "/w", ["a"])
    store.close(update_status=update)
    store.close()
    meta = open_store().load_meta()
    assert meta["status"] == status
    assert meta["conversation_open"]


def test_close_releases_the_file(store):
    _say(store, "searchable token")
    store.close()
    for suffix in ("", "-wal", "-shm"):
        Path(f"{store.path}{suffix}").unlink(missing_ok=suffix != "")


def test_one_writer_at_a_time(open_store, tmp_path):
    path = tmp_path / "s.kohakutr"
    writer = open_store(writer_lock=True)
    # Who only looks takes no lock and does not free the one there is.
    SessionStore.open_readonly(path).close()
    open_store().close()
    with pytest.raises(SessionLockedError) as refused:
        SessionStore(path, writer_lock=True)
    assert refused.value.holder_pid == os.getpid()
    writer.close()
    open_store(writer_lock=True)


def test_opening_waits_for_one_who_writes_for_a_moment(open_store, tmp_path):
    path = tmp_path / "s.kohakutr"
    begun, may_end = threading.Event(), threading.Event()

    def write():
        with opened_briefly(path) as store:
            begun.set()
            may_end.wait(10)
            store.meta["name"] = "Fern"

    with ThreadPoolExecutor(2) as pool:
        writing = pool.submit(write)
        assert begun.wait(10)
        opening = pool.submit(open_store, writer_lock=True)
        # A refusal would come at once.
        with pytest.raises(FutureTimeout):
            opening.result(timeout=0.2)
        may_end.set()
        assert opening.result().meta["name"] == "Fern"
        writing.result()


def _fail_in_the_last_table(monkeypatch):
    class Failing(store_tables_mod.Vault):
        def kv(self, name, **options):
            if name == TABLE_NAMES[-1]:
                raise RuntimeError("last table failed")
            return super().kv(name, **options)

    monkeypatch.setattr(store_tables_mod, "Vault", Failing)


def _fail_after_the_tables(monkeypatch):
    def boom(self):
        raise RuntimeError("counters failed")

    monkeypatch.setattr(SessionStore, "_restore_counters", boom)


@pytest.mark.parametrize("fail", [_fail_in_the_last_table, _fail_after_the_tables])
def test_a_failed_open_lets_go_of_everything(tmp_path, monkeypatch, open_store, fail):
    path = tmp_path / "s.kohakutr"
    threads = set(threading.enumerate())
    with monkeypatch.context() as failing:
        fail(failing)
        with pytest.raises(RuntimeError):
            SessionStore(path, writer_lock=True)
    # One of an earlier test may end, or begin the next of its timers.
    begun = set(threading.enumerate()) - threads
    assert all(isinstance(one, threading.Timer) for one in begun)
    # Windows deletes only a file that nobody has open.
    path.unlink()
    open_store(writer_lock=True)


def _fd_is_open(fd: int) -> bool:
    try:
        os.fstat(fd)
    except OSError:
        return False
    return True


@pytest.mark.skipif(resource is None, reason="RLIMIT_NOFILE is POSIX-only")
def test_failed_open_leaves_no_descriptors_behind(tmp_path, monkeypatch):
    path = tmp_path / "s.kohakutr"
    SessionStore(path).close()

    soft, hard = resource.getrlimit(resource.RLIMIT_NOFILE)
    limit = len(os.listdir("/dev/fd")) + 64

    def open_fds() -> int:
        # fstat needs no free descriptor, so counting works at zero headroom.
        return sum(1 for fd in range(limit) if _fd_is_open(fd))

    # Those of this open only: what other tests left may start threads meanwhile.
    here, start = threading.current_thread(), threading.Thread.start
    started: list[threading.Thread] = []

    def note(thread: threading.Thread) -> None:
        start(thread)
        if threading.current_thread() is here:
            started.append(thread)

    monkeypatch.setattr(threading.Thread, "start", note)
    burned: list[int] = []
    failures = 0
    resource.setrlimit(resource.RLIMIT_NOFILE, (limit, hard))
    try:
        # Later collections then look only at what the failed opens made.
        gc.collect()
        gc.freeze()
        while True:
            try:
                burned.append(os.open(os.devnull, os.O_RDONLY))
            except OSError:
                break
        while burned:
            fds_before = open_fds()
            started.clear()
            try:
                store = SessionStore(path)
            except Exception:
                failures += 1
                gc.collect()
                assert open_fds() <= fds_before
                assert not [one for one in started if one.is_alive()]
                os.close(burned.pop())
                continue
            store.close()
            break
        assert failures > 0 and burned
    finally:
        gc.unfreeze()
        for fd in burned:
            os.close(fd)
        resource.setrlimit(resource.RLIMIT_NOFILE, (soft, hard))


def test_companions_are_closed_once_and_the_last_one_first(open_store):
    """One that fails keeps neither the others nor the store open."""
    store = open_store(writer_lock=True)
    closed = []

    def boom():
        raise RuntimeError("closer boom")

    def first():
        closed.append("first")

    store.register_companion_closer(first)
    store.register_companion_closer(first)
    store.register_companion_closer(boom)
    store.register_companion_closer(lambda: closed.append("last"))
    store.close()
    assert closed == ["last", "first"]
    open_store(writer_lock=True)
