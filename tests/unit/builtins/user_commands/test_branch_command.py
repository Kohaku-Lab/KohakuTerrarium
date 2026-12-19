"""Unit tests for the /branch command helpers."""

import asyncio
from types import SimpleNamespace

import pytest

from kohakuterrarium.builtins.user_commands import branch as branch_mod
from kohakuterrarium.builtins.user_commands.branch import BranchCommand, _rebuild_conv
from kohakuterrarium.core.conversation.conversation import Conversation
from kohakuterrarium.modules.user_command.base import UserCommandContext
from kohakuterrarium.session.history.replay import replay_conversation
from kohakuterrarium.session.store import SessionStore
from tests.helpers.loop_witness import LoopWitness


def test_rebuild_conv_preserves_user_turn_metadata():
    # /branch rebuilds the live conversation from replay; the replayed user
    # messages carry turn identity (include_metadata=True) that must survive
    # the rebuild so edit targeting stays deterministic after a branch switch.
    msgs = [
        {
            "role": "user",
            "content": "U1",
            "metadata": {"event_id": 1, "turn_index": 1, "branch_id": 1},
        },
        {"role": "assistant", "content": "R1"},
    ]
    conv = _rebuild_conv(msgs, Conversation)
    out = conv.to_messages(include_metadata=True)
    assert out[0]["metadata"] == {"event_id": 1, "turn_index": 1, "branch_id": 1}
    assert out[1] == {"role": "assistant", "content": "R1"}


@pytest.fixture
def agent(tmp_path):
    store = SessionStore(str(tmp_path / "s.kohakutr"))
    for branch, text in ((1, "first"), (2, "second")):
        store.append_event(
            "alice", "user_message", {"content": text}, turn_index=1, branch_id=branch
        )
    yield SimpleNamespace(
        config=SimpleNamespace(name="alice"),
        session_store=store,
        controller=SimpleNamespace(conversation=Conversation()),
        _branch_view={},
    )
    store.close(update_status=False)


def _contents(agent):
    return [m["content"] for m in agent.controller.conversation.to_messages()]


async def test_branch_switch_reads_and_replays_off_the_loop(agent, monkeypatch):
    witness = LoopWitness(asyncio.get_running_loop())
    get_events = agent.session_store.get_events

    def observed_get_events(*args, **kwargs):
        witness.observe()
        return get_events(*args, **kwargs)

    def observed_replay(*args, **kwargs):
        witness.observe()
        return replay_conversation(*args, **kwargs)

    monkeypatch.setattr(agent.session_store, "get_events", observed_get_events)
    monkeypatch.setattr(branch_mod, "replay_conversation", observed_replay)
    context = UserCommandContext(agent=agent)

    listing = await BranchCommand().execute("", context)
    switched = await BranchCommand().execute("1 1", context)
    view_after_switch, live_after_switch = dict(agent._branch_view), _contents(agent)
    latest = await BranchCommand().execute("latest", context)

    assert len(witness.results) == 5
    assert witness.never_blocked
    assert "turn 1 edit 1/2: branches [1]" in listing.output
    assert switched.output == "Switched turn 1 → branch 1 (1 messages live)."
    assert view_after_switch == {1: 1}
    assert live_after_switch == ["first"]
    assert latest.output == (
        "Switched every turn back to its latest branch (1 messages)."
    )
    assert agent._branch_view == {}
    assert _contents(agent) == ["second"]


async def test_unknown_branch_changes_nothing(agent):
    result = await BranchCommand().execute("1 7", UserCommandContext(agent=agent))

    assert result.error == "Turn 1 has no branch 7. Available: [1, 2]"
    assert agent._branch_view == {}
    assert _contents(agent) == []
