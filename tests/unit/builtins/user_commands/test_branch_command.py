"""Unit tests for the /branch command."""

import asyncio

import pytest

from kohakuterrarium import Terrarium
from kohakuterrarium.builtins.user_commands.branch import BranchCommand
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.core.conversation import continuation
from kohakuterrarium.core.conversation.continuation import live_branch_path
from kohakuterrarium.modules.user_command.base import UserCommandContext
from kohakuterrarium.testing.llm import ScriptedLLM
from tests.helpers.loop_witness import LoopWitness


@pytest.fixture
async def agent(tmp_path):
    async with Terrarium(session_dir=str(tmp_path)) as engine:
        creature = await engine.add_creature(
            AgentConfig(name="alice", system_prompt="plain"),
            llm=ScriptedLLM(["first", "second", "third", "fourth"]),
            io="headless",
            pwd=str(tmp_path),
            start=True,
        )
        await creature.run("hello", timeout=8)
        await creature.agent.regenerate_last_response()
        await creature.agent._session_output.drain()
        yield creature.agent


def _contents(agent):
    return [
        m.content
        for m in agent.controller.conversation.get_messages()
        if m.role != "system"
    ]


async def test_branch_switch_reads_and_replays_off_the_loop(agent, monkeypatch):
    witness = LoopWitness(asyncio.get_running_loop())
    get_events = agent.session_store.get_events
    reload = continuation.reload_conversation_under_branch_view

    def observed_get_events(*args, **kwargs):
        witness.observe()
        return get_events(*args, **kwargs)

    def observed_reload(*args, **kwargs):
        witness.observe()
        return reload(*args, **kwargs)

    monkeypatch.setattr(agent.session_store, "get_events", observed_get_events)
    monkeypatch.setattr(
        continuation, "reload_conversation_under_branch_view", observed_reload
    )
    context = UserCommandContext(agent=agent)

    listing = await BranchCommand().execute("", context)
    assert "turn 1 regen 1..2: branches [1, 2] (latest: 2)" in listing.output
    assert _contents(agent) == ["hello", "second"]

    switched = await BranchCommand().execute("1 1", context)
    assert switched.output == "Switched turn 1 → branch 1 (2 messages live)."
    assert _contents(agent) == ["hello", "first"]
    assert live_branch_path(agent) == {1: 1}

    latest = await BranchCommand().execute("latest", context)
    assert latest.output == (
        "Switched every turn back to its latest branch (2 messages)."
    )
    assert _contents(agent) == ["hello", "second"]
    assert live_branch_path(agent) == {1: 2}

    assert len(witness.results) == 7
    assert witness.never_blocked


async def test_switched_user_message_keeps_its_turn_identity(agent):
    await BranchCommand().execute("1 1", UserCommandContext(agent=agent))

    user = agent.controller.conversation.get_messages()[-2]
    assert user.role == "user"
    assert (user.metadata["turn_index"], user.metadata["branch_id"]) == (1, 1)


@pytest.mark.parametrize(
    ("args", "error"),
    [
        ("1 7", "Turn 1 has no branch 7. Available: [1, 2]"),
        ("5 1", "Turn 5 has no recorded events."),
        ("1 x", "turn_index and branch_id must be integers."),
        ("1", "Usage: /branch <turn_index> <branch_id>"),
    ],
)
async def test_invalid_target_changes_nothing(agent, args, error):
    result = await BranchCommand().execute(args, UserCommandContext(agent=agent))

    assert result.error.startswith(error)
    assert _contents(agent) == ["hello", "second"]
    assert live_branch_path(agent) == {1: 2}


async def test_alternatives_below_an_older_branch_can_be_listed_and_selected(agent):
    context = UserCommandContext(agent=agent)
    await BranchCommand().execute("1 1", context)
    await agent.run("more", timeout=8)
    await agent.regenerate_last_response()
    await BranchCommand().execute("latest", context)
    assert _contents(agent) == ["hello", "second"]

    result = await BranchCommand().execute("2 1", context)

    assert result.output == "Switched turn 2 → branch 1 (4 messages live)."
    assert _contents(agent) == ["hello", "first", "more", "third"]
    assert live_branch_path(agent) == {1: 1, 2: 1}
    listing = await BranchCommand().execute("", context)
    assert "turn 2 regen 1..2: branches [1, 2]" in listing.output


async def test_refused_switch_is_reported(agent, monkeypatch):
    monkeypatch.setattr(type(agent.compact_manager), "is_compacting", True)

    result = await BranchCommand().execute("1 1", UserCommandContext(agent=agent))

    assert "compaction is running" in result.error
    assert _contents(agent) == ["hello", "second"]
