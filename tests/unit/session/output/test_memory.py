"""Unit tests for :mod:`kohakuterrarium.session.output.memory`."""

import pytest

from kohakuterrarium.core.memory.model import CREATURE, USER, NoteChange
from kohakuterrarium.session.history.replay import replay_conversation
from kohakuterrarium.session.store import SessionStore
from tests.helpers.creatures.pearl_agents import RecordedAgent


@pytest.fixture
def store(tmp_path):
    store = SessionStore(tmp_path / "s.kohakutr")
    yield store
    store.close()


async def test_a_change_is_filed_under_its_turn_or_under_none(store):
    agent = RecordedAgent(store)
    agent.at(2, 3, [(1, 1)])
    agent.recorder.record_note(NoteChange("plan", "x", CREATURE, pair=(2, 3)))
    agent.recorder.record_note(NoteChange("wish", None, USER))
    agent.recorder.record_notes_seen(["c1", "c2"], (1, 1))
    await agent.recorder.drain()

    plan, wish, seen = store.get_events("alice")
    assert (plan["turn_index"], plan["branch_id"]) == (2, 3)
    assert [tuple(p) for p in plan["parent_branch_path"]] == [(1, 1)]
    assert plan["text"] == "x"
    assert "turn_index" not in wish or wish["turn_index"] is None
    assert wish["action"] == "delete"
    assert seen["change_ids"] == ["c1", "c2"] and tuple(seen["pair"]) == (1, 1)
    assert seen.get("turn_index") is None
    assert replay_conversation([plan, wish, seen]) == []
