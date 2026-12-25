"""``/unsent``: what never reached a turn is listed, sent or dropped."""

import asyncio

import pytest

from kohakuterrarium.builtins.command_words import ENGLISH
from kohakuterrarium.terrarium.commands.unsent import UnsentCommand, unsent_note
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.modules.user_command.base import UserCommandContext
from kohakuterrarium.session.typed_inputs import left_waiting
from kohakuterrarium.terrarium.creature import kept_inputs
from kohakuterrarium.studio.node.attach.input_ops import put_back
from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.testing.llm import ScriptedLLM
from tests.helpers.waiting import wait_until


@pytest.fixture
async def creature(tmp_path):
    engine = Terrarium(session_dir=str(tmp_path))
    creature = await engine.add_creature(
        AgentConfig(name="a"), llm=ScriptedLLM(["yes"] * 4)
    )
    creature.engine_here = engine
    yield creature
    await engine.shutdown()


async def _command(creature, args="", engine=True):
    extra = {"engine": creature.engine_here, "creature_id": creature.creature_id}
    context = UserCommandContext(agent=creature.agent, extra=extra if engine else {})
    result = await UnsentCommand().execute(args, context)
    return result.error or result.output


async def _on_disk(creature):
    await asyncio.gather(*(kept_inputs._running & asyncio.all_tasks()))
    store = creature.agent.session_store
    return [one["id"] for one in await store.run(left_waiting, store, "a")]


def _said(creature):
    messages = creature.agent.controller.conversation.to_messages()
    return [m["content"] for m in messages if m["role"] == "user"]


def _hold(creature, *texts):
    put_back(
        creature,
        [{"id": f"p{n}", "content": text} for n, text in enumerate(texts, 1)],
        send=False,
    )


async def test_the_note_counts_and_shows_the_first(creature):
    assert unsent_note(ENGLISH, creature.agent) == ""
    _hold(creature, "one\ntwo")
    how = "  (/unsent send sends, /unsent drop discards)"
    assert (
        unsent_note(ENGLISH, creature.agent) == f"1 message was not sent: one two{how}"
    )
    _hold(creature, "x" * 200, "second")
    assert unsent_note(ENGLISH, creature.agent, "a") == (
        f"a: 2 messages were not sent: {'x' * 69}…, …{how}"
    )


async def test_one_is_dropped_and_the_rest_is_sent_in_order(creature):
    _hold(creature, "one", "two", "three")
    listed = await _command(creature)
    assert "1. one" in listed and "3. three" in listed
    assert await _command(creature, "drop 2") == "Dropped: two"
    assert await _on_disk(creature) == ["p1", "p3"] and _said(creature) == []

    # a stopped creature starts for it
    await creature.engine_here.stop(creature)
    assert await _command(creature, "send") == "Sent 2 messages"
    assert await _command(creature, "send") == "Every message was sent"
    await wait_until(lambda: "three" in str(_said(creature)))
    said = str(_said(creature))
    assert said.index("one") < said.index("three") and "two" not in said
    assert said.count("one") == 1
    await wait_until(lambda: not creature.agent.is_processing)
    assert await _on_disk(creature) == []


async def test_what_cannot_be_sent_stays_unsent(creature, monkeypatch):
    async def broken(creature):
        raise RuntimeError("no model")

    _hold(creature, "one", "two")
    monkeypatch.setattr(creature.engine_here, "wake", broken)
    assert await _command(creature, "send") == "Sent 2 messages"
    assert await _on_disk(creature) == ["p1", "p2"] and _said(creature) == []
    assert "2 messages were not sent: one" in unsent_note(ENGLISH, creature.agent)


async def test_a_wrong_word_or_number_changes_nothing(creature):
    _hold(creature, "one")
    assert (await _command(creature, "delete")).startswith("Usage:")
    for number in ("0", "2", "-1", "x"):
        assert await _command(creature, f"drop {number}") == (
            f"No unsent message {number}"
        )
    assert await _command(creature, "send", engine=False) == "No creature selected"
    assert await _on_disk(creature) == ["p1"]
