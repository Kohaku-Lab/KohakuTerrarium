import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from kohakuterrarium.session.store.fork import perform_fork
from kohakuterrarium.session.store.records.snapshot import (
    clear_checkpoints,
    forget_checkpoints,
    holds_checkpoints,
    is_checkpoint_key,
    load_branch_snapshot,
    load_records,
    records_checkpoints,
    saved_agents,
)
from kohakuterrarium.session.store import SessionStore


def test_save_load_branch_snapshot_lifecycle(tmp_path: Path) -> None:
    store = SessionStore(str(tmp_path / "s.kohakutr"))
    msgs_a = [
        {
            "role": "user",
            "content": "u1",
            "metadata": {"turn_index": 1, "branch_id": 1},
        },
        {"role": "assistant", "content": "a1"},
        {
            "role": "user",
            "content": "u2",
            "metadata": {"turn_index": 2, "branch_id": 1},
        },
    ]
    store.save_branch_snapshot(
        "alice",
        msgs_a,
        branch={"turn_index": 2, "branch_id": 1, "parent_branch_path": [[1, 1]]},
        watermark=20,
        compact_state={"compact_count": 1, "last_compact_time": 100.0},
    )
    msgs_b = [
        {
            "role": "user",
            "content": "u1",
            "metadata": {"turn_index": 1, "branch_id": 1},
        },
        {
            "role": "user",
            "content": "u2_b",
            "metadata": {"turn_index": 2, "branch_id": 2},
        },
    ]
    store.save_branch_snapshot(
        "alice",
        msgs_b,
        branch={"turn_index": 2, "branch_id": 2, "parent_branch_path": [[1, 1]]},
        watermark=25,
        compact_state={"compact_count": 1, "last_compact_time": 100.0},
    )

    records = load_records(store, "alice")
    assert [r["path"] for r in records] == [[[1, 1], [2, 1]], [[1, 1], [2, 2]]]

    records[0]["messages"][0]["content"] = "mutated"
    assert load_records(store, "alice")[0]["messages"][0]["content"] == "u1"

    snap_a = load_branch_snapshot(store, "alice", {1: 1, 2: 1})
    assert snap_a is not None and len(snap_a["messages"]) == 3
    assert snap_a["path"] == [[1, 1], [2, 1]]

    b_a3 = {"turn_index": 3, "branch_id": 1, "parent_branch_path": [[1, 1], [2, 1]]}
    store.save_branch_snapshot("alice", msgs_a, branch=b_a3, watermark=30)
    recs3 = load_records(store, "alice")
    assert [r["path"] for r in recs3] == [[[1, 1], [2, 2]], [[1, 1], [2, 1], [3, 1]]]

    store.save_conversation("alice", [{"role": "user", "content": "legacy"}])
    assert load_records(store, "alice") == []
    store.close()


def test_checkpoint_never_outlives_the_events_it_covers(tmp_path: Path) -> None:
    path, copy_path = tmp_path / "s.kohakutr", tmp_path / "killed.kohakutr"
    with closing(
        SessionStore(path, flush_every_n_events=0, flush_every_n_seconds=0)
    ) as store:
        store.append_event(
            "alice", "user_message", {"content": "u"}, turn_index=1, branch_id=1
        )
        watermark = store.max_event_id("alice")
        store.save_branch_snapshot(
            "alice",
            [{"role": "user", "content": "u"}],
            branch={"turn_index": 1, "branch_id": 1, "parent_branch_path": []},
            watermark=watermark,
        )
        with (
            closing(sqlite3.connect(path)) as source,
            closing(sqlite3.connect(copy_path)) as target,
        ):
            source.backup(target)
    with closing(SessionStore(copy_path)) as killed:
        assert load_records(killed, "alice")[0]["watermark"] == watermark
        assert killed.max_event_id("alice") == watermark


def _save_checkpoint(store: SessionStore, agent: str) -> None:
    store.append_event(agent, "user_message", {"content": "u1"})
    store.save_branch_snapshot(
        agent,
        [{"role": "user", "content": "u1"}],
        branch={"turn_index": 1, "branch_id": 1, "parent_branch_path": []},
        watermark=1,
    )


def test_cleared_checkpoints_stay_recorded_and_forgotten_ones_do_not(
    tmp_path: Path,
) -> None:
    store = SessionStore(tmp_path / "s.kohakutr")
    try:
        assert not records_checkpoints(store, "alice")
        assert not holds_checkpoints(store, "alice")
        for agent in ("alice", "alice:sub"):
            _save_checkpoint(store, agent)
            assert records_checkpoints(store, agent)
            assert holds_checkpoints(store, agent)
        store.state["alice:compact_count"] = 3

        clear_checkpoints(store, "alice")
        assert records_checkpoints(store, "alice")
        assert not holds_checkpoints(store, "alice")
        assert load_records(store, "alice") == []

        forget_checkpoints(store.state, store.conversation, "alice")
        forget_checkpoints(store.state, store.conversation, "never saved")
        assert not records_checkpoints(store, "alice")
        assert store.load_conversation("alice") is None
        assert store.state["alice:compact_count"] == 3
        assert len(load_records(store, "alice:sub")) == 1
        assert store.load_conversation("alice:sub") is not None
    finally:
        store.close()


def test_every_row_a_checkpoint_writes_is_known_as_one(tmp_path: Path) -> None:
    store = SessionStore(tmp_path / "s.kohakutr")
    try:
        store.append_event("alice", "user_message", {"content": "u1"})
        before = {key.decode() for key in store.state.keys()}
        _save_checkpoint(store, "alice")
        written = {key.decode() for key in store.state.keys()} - before
        checkpoint = {key for key in written if is_checkpoint_key(key)}
        assert checkpoint == {
            "alice:snapshot_branch",
            "alice:snapshot_event_id",
        }
        assert saved_agents(store) == ["alice"]
        assert is_checkpoint_key("alice:branch_snapshots")
        assert not is_checkpoint_key("branch_snapshots")
        assert not is_checkpoint_key("alice:branch_view")
    finally:
        store.close()


# Two turns: ids 1 to 3 and 4 to 6, and the end of the second at 7.
_TURNS = [
    (1, "user_message"),
    (1, "assistant_message"),
    (1, "token_usage"),
    (2, "user_message"),
    (2, "assistant_message"),
    (2, "background_result"),
    (2, "token_usage"),
]


@pytest.mark.parametrize(
    ("at", "kinds", "kept"),
    [
        pytest.param(7, {}, ["u1", "a1", "u2", "a2"], id="at the end"),
        pytest.param(6, {}, ["u1", "a1", "u2", "a2"], id="only counts come later"),
        pytest.param(5, {}, ["u1", "a1"], id="within the second turn"),
        pytest.param(3, {}, ["u1", "a1"], id="after the first turn"),
        pytest.param(1, {}, None, id="within the first turn"),
        pytest.param(5, {5: "compact_complete"}, None, id="before a compaction"),
        pytest.param(5, {5: "context_cleared"}, None, id="before a clear"),
    ],
)
def test_a_fork_takes_along_what_was_saved_up_to_it(
    tmp_path: Path, at: int, kinds: dict[int, str], kept: list[str] | None
) -> None:
    source = SessionStore(tmp_path / "s.kohakutr")
    child_path = tmp_path / "child.kohakutr"
    rows = [(1, "user"), (1, "assistant"), (2, "user"), (2, "assistant")]
    messages = [
        {
            "role": role,
            "content": f"{role[0]}{turn}",
            "metadata": {"turn_index": turn, "branch_id": 1} if role == "user" else {},
        }
        for turn, role in rows
    ]
    try:
        source.init_meta("s", "agent", "", "", ["alice"])
        for place, (turn, kind) in enumerate(_TURNS):
            source.append_event(
                "alice", kinds.get(place, kind), {}, turn_index=turn, branch_id=1
            )
        source.save_branch_snapshot(
            "alice",
            messages,
            branch={"turn_index": 2, "branch_id": 1, "parent_branch_path": [(1, 1)]},
            watermark=7,
        )
        perform_fork(source, str(child_path), at_event_id=at).close()
        assert len(load_records(source, "alice")) == 1
    finally:
        source.close()
    child = SessionStore(child_path)
    try:
        assert records_checkpoints(child, "alice")
        found = load_records(child, "alice")
        said = [[m["content"] for m in one["messages"]] for one in found]
        assert said == ([kept] if kept else [])
        assert all(record["watermark"] <= at for record in found)
    finally:
        child.close()
