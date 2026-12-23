"""Unit tests for :mod:`kohakuterrarium.core.memory.slips`."""

import pytest

from kohakuterrarium.builtins.inputs.none import NoneInput
from kohakuterrarium.core.agent import Agent
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.core.memory.model import CREATURE, USER, subagent_author
from kohakuterrarium.core.memory.render import PLAIN
from kohakuterrarium.core.memory.slips import REMINDER
from kohakuterrarium.core.memory.store import notes_of
from kohakuterrarium.testing.llm import ScriptedLLM, ScriptEntry
from kohakuterrarium.testing.output import OutputRecorder


def _agent(*answers, memory=True, enabled=True):
    agent = Agent(
        AgentConfig(
            name="a",
            system_prompt="s",
            memory={"enabled": memory},
            compact={"max_tokens": 1000, "threshold": 0.8, "enabled": enabled},
        ),
        llm=ScriptedLLM([ScriptEntry("ok", usage=usage) for usage in answers]),
        input_module=NoneInput(),
        output_module=OutputRecorder(),
    )
    return agent


@pytest.fixture
async def agent():
    async with _agent(None) as agent:
        await agent.run("start")
        yield agent


def _last(agent):
    return agent.llm.last_messages[-1]["content"]


async def test_the_first_message_brings_the_notes_there_are():
    async with _agent(None) as agent:
        notes_of(agent).write("rule", "ALWAYS", USER)
        await agent.run("start")
        assert _last(agent).startswith(PLAIN) and "ALWAYS" in _last(agent)
        await agent.run("go on")
        assert _last(agent) == "go on"


async def test_only_the_newest_change_of_others_is_told_once(agent):
    notes = notes_of(agent)
    notes.write("mine", "OWN", CREATURE)
    notes.write("plan", "FIRST", USER)
    notes.write("plan", "SECOND", USER)
    notes.write("found", "BY-HELPER", subagent_author("explore"))
    await agent.run("x")
    said = _last(agent)
    assert "The user changed your memory. 'plan' now says:]\nSECOND\n" in said
    assert "Sub-agent explore changed your memory. 'found' now says" in said
    assert "FIRST" not in said and "OWN" not in said
    await agent.run("y")
    assert _last(agent) == "y"
    notes.write("plan", "THIRD", CREATURE)


async def test_a_deletion_is_told_only_of_a_note_the_creature_knew(agent):
    notes = notes_of(agent)
    notes.write("mine", "OWN", CREATURE)
    notes.delete("mine", USER)
    notes.write("never", "SEEN", USER)
    notes.delete("never", USER)
    await agent.run("x")
    assert "The note 'mine' is deleted.]" in _last(agent)
    assert "never" not in _last(agent)


async def test_a_long_note_is_announced_and_still_counts_as_unread(agent):
    change = notes_of(agent).write("long", "Title\n" + "word " * 400, USER)
    await agent.run("x")
    said = _last(agent)
    assert f"now has {len(change.text)} characters and begins: Title" in said
    assert "word word" not in said
    assert not notes_of(agent).has_seen(change)
    await agent.run("y")
    assert _last(agent) == "y"


@pytest.mark.parametrize(
    ("tokens", "memory", "enabled", "reminded"),
    [
        (650, True, True, True),
        (600, True, True, False),
        (650, False, True, False),
        (650, True, False, False),
    ],
)
async def test_the_reminder_comes_once_before_a_compaction(
    tokens, memory, enabled, reminded
):
    usage = {"prompt_tokens": tokens}
    async with _agent(usage, memory=memory, enabled=enabled) as agent:
        await agent.run("one")
        await agent.run("two")
        assert (REMINDER in _last(agent)) is reminded
        await agent.run("three")
        assert _last(agent) == "three"
