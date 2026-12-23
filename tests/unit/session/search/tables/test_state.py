"""Unit tests for :mod:`kohakuterrarium.session.search.tables.state`."""

import pytest
from kohakuvault import KVault

from kohakuterrarium.session.search.tables import state as state_module
from kohakuterrarium.session.search.tables.state import (
    HEAD_KEY,
    RETIRED,
    SWEPT,
    IndexState,
)


@pytest.fixture
def vault(tmp_path):
    vault = KVault(str(tmp_path / "s.db"), table="memory_state")
    vault.enable_auto_pack()
    yield vault
    vault.close()


@pytest.fixture
def state(vault):
    state = IndexState(vault)
    assert not state.refresh()
    state.begin()
    return state


def event(turn, branch, path=()):
    return {
        "turn_index": turn,
        "branch_id": branch,
        "parent_branch_path": [list(pair) for pair in path],
    }


def test_a_record_reads_back_what_was_committed(state, vault, monkeypatch):
    monkeypatch.setattr(state_module, "CHUNK_ROWS", 3)
    alice, bob = state.agent_number("alice"), state.agent_number("bob")
    path = []
    for turn in range(1, 12):
        state.group_of(alice, event(turn, 1, path))
        path.append((turn, 1))
    state.group_of(alice, event(4, 2, path[:3]))
    state.group_of(bob, {})
    state.cursor(alice)["count"] = 12
    for agent in (alice, bob):
        state.touch(agent)
    state.commit()
    other = IndexState(vault)
    assert other.refresh()
    assert other.groups == state.groups
    assert other.head["agents"] == ["alice", "bob"]
    assert other.cursor(alice)["count"] == 12
    # Turns 1 to 3 and the newer branch of turn 4; bob's event has no branch.
    assert other.live_groups([(alice, None)]) == {0, 1, 2, 11}
    assert other.live_groups([(alice, {4: 1}), (bob, None)]) == {*range(11), 12}


def test_uncommitted_changes_are_dropped(state, vault):
    alice = state.agent_number("alice")
    state.group_of(alice, event(1, 1))
    state.touch(alice)
    state.commit()
    state.group_of(alice, event(2, 1, [(1, 1)]))
    state.agent_number("bob")
    state.invalidate()
    assert state.refresh()
    assert len(state.groups) == 1 and state.known_agent("bob") is None


def test_a_reader_notices_a_commit_and_a_replaced_record(state, vault):
    state.agent_number("alice")
    state.commit()
    reader = IndexState(vault)
    assert reader.refresh() and reader.known_agent("alice") == 0
    state.begin()
    number = state.agent_number("carol")
    state.commit()
    assert reader.refresh() and reader.known_agent("alice") is None
    assert reader.cursor(number)["count"] == 0


def test_an_agent_of_a_replaced_record_leaves_no_cursor_behind(state):
    alice = state.agent_number("alice")
    state.cursor(alice).update(count=9, anchor="x")
    state.touch(alice)
    state.commit()
    state.begin()
    assert state.cursor(state.agent_number("bob"))["count"] == 0


def test_a_record_of_another_version_is_not_read(state, vault):
    state.commit()
    vault[HEAD_KEY] = {**vault[HEAD_KEY], "version": 0}
    assert not state.refresh()


def test_retired_groups_are_never_live_and_are_swept_once(state):
    alice = state.agent_number("alice")
    state.group_of(alice, event(1, 1))
    state.retire(alice)
    fresh = state.group_of(alice, event(1, 1))
    assert state.live_groups([(alice, None)]) == {fresh}
    assert [owner for owner, *_ in state.groups] == [RETIRED, alice]
    state.finish_sweep()
    assert [owner for owner, *_ in state.groups] == [SWEPT, alice]
