"""Checkpoints of a conversation: one for each branch, none ahead of its events."""

import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from kohakuterrarium.session.store.fork import perform_fork
from kohakuterrarium.session.store.records.conversation.snapshot import (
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


def _said(*turns):
    """Messages of ``(text, turn, branch)`` turns."""
    return [
        {
            "role": "user",
            "content": text,
            "metadata": {"turn_index": turn, "branch_id": branch},
        }
        for text, turn, branch in turns
    ]


def _tag(turn, branch, *parents):
    return {
        "turn_index": turn,
        "branch_id": branch,
        "parent_branch_path": [list(parent) for parent in parents],
    }


def test_every_branch_keeps_its_checkpoint_until_it_is_continued(store):
    first = _said(("u1", 1, 1), ("u2", 2, 1))
    second = _said(("u1", 1, 1), ("u2_b", 2, 2))
    store.save_branch_snapshot("alice", first, branch=_tag(2, 1, (1, 1)), watermark=20)
    store.save_branch_snapshot("alice", second, branch=_tag(2, 2, (1, 1)), watermark=25)
    records = load_records(store, "alice")
    assert [r["path"] for r in records] == [[[1, 1], [2, 1]], [[1, 1], [2, 2]]]
    assert [r["messages"] for r in records] == [first, second]

    records[0]["messages"][0]["content"] = "mutated"
    chosen = load_branch_snapshot(store, "alice", {1: 1, 2: 1})
    assert (chosen["messages"], chosen["path"]) == (first, [[1, 1], [2, 1]])

    later = _tag(3, 1, (1, 1), (2, 1))
    store.save_branch_snapshot("alice", first, branch=later, watermark=30)
    paths = [record["path"] for record in load_records(store, "alice")]
    assert paths == [[[1, 1], [2, 2]], [[1, 1], [2, 1], [3, 1]]]

    store.save_conversation("alice", [{"role": "user", "content": "legacy"}])
    assert load_records(store, "alice") == []


def test_a_change_of_an_earlier_turn_may_keep_what_goes_on_from_it(store):
    messages = _said(("u1", 1, 1))
    for keep, paths in ((True, [[[1, 1], [2, 1]], [[1, 1]]]), (False, [[[1, 1]]])):
        after = _tag(2, 1, (1, 1))
        store.save_branch_snapshot("a", messages, branch=after, watermark=5)
        store.save_branch_snapshot(
            "a", messages, branch=_tag(1, 1), watermark=6, preserve_other_paths=keep
        )
        assert [record["path"] for record in load_records(store, "a")] == paths


def test_an_older_conversation_does_not_pass_for_a_damaged_latest(open_store, damage):
    store = open_store()
    first, second = _said(("one", 1, 1)), _said(("two", 1, 2))
    store.save_branch_snapshot("a", first, branch=_tag(1, 1), watermark=1)
    before = {key.decode() for key in store.messages.keys()}
    store.save_branch_snapshot("a", second, branch=_tag(1, 2), watermark=2)
    [latest] = {key.decode() for key in store.messages.keys()} - before
    store.close()
    damage(store.path, "messages", latest)

    store = open_store()
    assert store.load_conversation("a") is None
    assert [record["messages"] for record in load_records(store, "a")] == [first]
    third = _said(("three", 1, 3))
    store.save_branch_snapshot("a", third, branch=_tag(1, 3), watermark=3)
    assert store.load_conversation("a") == third


def test_checkpoint_never_outlives_the_events_it_covers(tmp_path: Path) -> None:
    path, copy_path = tmp_path / "s.kohakutr", tmp_path / "killed.kohakutr"
    with closing(
        SessionStore(path, flush_every_n_events=0, flush_every_n_seconds=0)
    ) as store:
        # An event that waits for the next commit, unlike what a user says.
        store.append_event(
            "alice", "assistant_message", {"content": "u"}, turn_index=1, branch_id=1
        )
        watermark = store.max_event_id("alice")
        store.save_branch_snapshot(
            "alice",
            [{"role": "user", "content": "u"}],
            branch=_tag(1, 1),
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
        branch=_tag(1, 1),
        watermark=1,
    )


def test_cleared_checkpoints_stay_recorded_and_forgotten_ones_do_not(store):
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


def test_every_row_a_checkpoint_writes_is_known_as_one(store):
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
    open_store, tmp_path, at, kinds, kept
):
    source = open_store()
    source.init_meta("s", "agent", "", "", ["alice"])
    for place, (turn, kind) in enumerate(_TURNS):
        source.append_event(
            "alice", kinds.get(place, kind), {}, turn_index=turn, branch_id=1
        )
    messages = []
    for asked in _said(("u1", 1, 1), ("u2", 2, 1)):
        answer = asked["content"].replace("u", "a")
        messages += [asked, {"role": "assistant", "content": answer, "metadata": {}}]
    source.save_branch_snapshot(
        "alice", messages, branch=_tag(2, 1, (1, 1)), watermark=7
    )
    perform_fork(source, str(tmp_path / "child.kohakutr"), at_event_id=at).close()
    assert len(load_records(source, "alice")) == 1
    child = open_store("child.kohakutr")
    assert records_checkpoints(child, "alice")
    found = load_records(child, "alice")
    said = [[m["content"] for m in one["messages"]] for one in found]
    assert said == ([kept] if kept else [])
    assert all(record["watermark"] <= at for record in found)
