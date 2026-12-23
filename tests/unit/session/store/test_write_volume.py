"""How many database pages the frequent small writes of a session store add."""

from pathlib import Path

from kohakuterrarium.session.memory.index import SessionMemory
from kohakuterrarium.session.store import SessionStore


def _wal_frames(store: SessionStore) -> int:
    """Pages appended to the write-ahead log since the last checkpoint."""
    wal = Path(f"{store.path}-wal")
    with open(wal, "rb") as handle:
        header = handle.read(32)
    page = int.from_bytes(header[8:12], "big")
    return (wal.stat().st_size - 32) // (page + 24)


def _frames_of(store: SessionStore, write) -> int:
    before = _wal_frames(store)
    write()
    return _wal_frames(store) - before


def test_metadata_is_written_in_one_commit(tmp_path):
    store = SessionStore(tmp_path / "s.kohakutr")
    try:
        frames = _frames_of(
            store,
            lambda: store.init_meta("sid", "agent", "/cfg", "/work", ["a"]),
        )
        assert frames <= 4
        meta = store.load_meta()
        assert meta["session_id"] == "sid"
        assert meta["config_snapshot"] == {}
        assert meta["status"] == "running"
        assert meta["conversation_open"]
        assert meta["conversation_id"]
        assert "terrarium_name" not in meta
        first = meta["conversation_id"]
        store.init_meta("sid", "agent", "/cfg", "/work", ["a"], terrarium_name="t")
        assert store.load_meta()["conversation_id"] == first
        assert store.load_meta()["terrarium_name"] == "t"
    finally:
        store.close()


def test_turn_state_is_written_in_few_commits(tmp_path):
    store = SessionStore(tmp_path / "s.kohakutr")
    messages = [{"role": "user", "content": "hi"}]
    branch = {"turn_index": 1, "branch_id": 1, "parent_branch_path": []}
    try:
        store.save_state("a", scratchpad={}, turn_count=1, compact_count=0)
        store.save_branch_snapshot("a", messages, branch=branch, watermark=1)
        snapshot = _frames_of(
            store,
            lambda: store.save_branch_snapshot(
                "a", messages, branch=branch, watermark=2
            ),
        )
        state = _frames_of(
            store,
            lambda: store.save_state(
                "a", scratchpad={"k": "v"}, turn_count=2, token_usage={}, triggers=[]
            ),
        )
        assert snapshot <= 6
        assert state <= 2
        assert store.load_conversation("a") == messages
        assert store.state["a:snapshot_event_id"] == 2
        assert store.state["a:compact_count"] == 0
        assert store.load_turn_count("a") == 2
        assert store.load_scratchpad("a") == {"k": "v"}
    finally:
        store.close()


def test_first_index_does_not_rewrite_pages_per_row(tmp_path):
    store = SessionStore(tmp_path / "s.kohakutr")
    try:
        for turn in range(1, 201):
            store.append_event(
                "a",
                "user_input",
                {"content": f"needle number {turn}"},
                turn_index=turn,
                branch_id=1,
            )
        store.checkpoint()
        memory = SessionMemory(store.path, store=store)
        indexed = []
        frames = _frames_of(
            store,
            lambda: indexed.append(memory.index_events("a", store.get_events("a"))),
        )
        assert indexed[0] >= 200
        assert frames < indexed[0]
    finally:
        store.close()
