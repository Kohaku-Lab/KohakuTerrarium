"""Unit tests for :mod:`kohakuterrarium.core.memory.slips`."""

import pytest

from kohakuterrarium.builtins.inputs.none import NoneInput
from kohakuterrarium.core.agent import Agent
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.core.memory.model import CREATURE, USER, subagent_author
from kohakuterrarium.core.memory.render import AS_IT_STANDS, PLAIN
from kohakuterrarium.core.memory.slips import REMINDER
from kohakuterrarium.core.memory.store import notes_of
from kohakuterrarium.core.memory.where import move_to_shared
from kohakuterrarium.testing.llm import ScriptedLLM, ScriptEntry
from kohakuterrarium.testing.output import OutputRecorder


def _agent(*answers, memory=True, enabled=True, name="a"):
    agent = Agent(
        AgentConfig(
            name=name,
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


async def test_every_compaction_has_a_reminder_of_its_own():
    # The last reminder stands in the recent turns, which a compaction keeps.
    usage = {"prompt_tokens": 650}
    async with _agent(usage, usage, usage, usage) as agent:
        await agent.run("one")
        await agent.run("two")
        assert REMINDER in _last(agent)
        agent.compact_manager._compact_count += 1
        await agent.run("three")
        assert REMINDER in _last(agent)
        await agent.run("four")
        assert _last(agent) == "four"


async def test_the_reminder_shows_the_notes_it_asks_to_correct():
    async with _agent({"prompt_tokens": 650}) as agent:
        await agent.run("one")
        notes = notes_of(agent)
        notes.write("plan", "PORT-OLD", CREATURE)
        shared = await agent.kept_notes.write("build", "USE-UV", USER)
        await agent.run("two")
        said = _last(agent)
        block = f"{AS_IT_STANDS}\n\n## plan\nPORT-OLD\n\n## build (kept since "
        assert block in said and said.index(block) < said.index(REMINDER)
        assert said.endswith("two") and notes.has_seen(shared)


async def test_a_reminder_with_the_first_message_does_not_repeat_the_notes():
    async with _agent({"prompt_tokens": 650}) as agent:
        await agent.run("one")
        notes_of(agent).write("plan", "PORT-OLD", CREATURE)
        agent.repeat_notes()
        await agent.run("two")
        assert REMINDER in _last(agent) and _last(agent).count("PORT-OLD") == 1


async def test_a_block_without_a_note_tells_its_deletion(agent):
    notes = notes_of(agent)
    notes.write("old", "GONE", CREATURE)
    notes.write("plan", "STAYS", CREATURE)
    notes.delete("old", USER)
    agent.repeat_notes()
    await agent.run("x")
    assert "STAYS" in _last(agent) and "## old" not in _last(agent)
    assert "'old'" not in _last(agent) and "GONE" not in _last(agent)
    await agent.run("y")
    assert _last(agent) == "y"


async def test_what_another_session_keeps_is_named_and_later_shown(agent):
    async with _agent(None, name="b") as other:
        await other.kept_notes.write("build", "USE-UV", CREATURE)
        await agent.run("x")
        said = _last(agent)
        assert "Another session changed your memory. The kept note 'build' now" in said
        assert "6 characters and begins: USE-UV" in said
        await agent.run("y")
        assert _last(agent) == "y"
        agent.kept_notes.mark_read(agent.kept_notes.get("build"), CREATURE)
        await other.kept_notes.write("build", "USE-PIP", CREATURE)
        await agent.run("z")
        assert "The kept note 'build' now says:]\nUSE-PIP\n" in _last(agent)
        await other.kept_notes.delete("build", CREATURE)
        await agent.run("z")
        assert "[Your memory changed. The kept note 'build' is deleted.]" in _last(
            agent
        )
        await agent.run("y")
        assert _last(agent) == "y"


async def test_the_first_message_brings_the_kept_notes(agent):
    await agent.kept_notes.write("build", "USE-UV", CREATURE)
    async with _agent(None, name="b") as other:
        await other.run("start")
        assert "## build (kept since " in _last(other) and "USE-UV" in _last(other)
        await other.run("go on")
        assert _last(other) == "go on"


async def test_a_note_the_user_keeps_is_one_piece_of_news(agent):
    notes, kept = notes_of(agent), agent.kept_notes
    own = notes.write("plan", "OWN", CREATURE)
    await move_to_shared(notes, kept, "plan", "OWN", USER, base=own.id)
    await agent.run("x")
    said = _last(agent)
    assert "The user changed your memory. Of 'plan' there is now only the kept" in said
    assert "OWN" not in said and "deleted" not in said


async def test_a_creature_without_a_memory_has_no_kept_notes():
    async with _agent(None, memory=False) as agent:
        assert agent.kept_notes is None
        await agent.run("start")
        assert _last(agent) == "start"
