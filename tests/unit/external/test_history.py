"""``external/history.py``: history edits refused; prompt refreshes forwarded."""

import pytest

from kohakuterrarium.builtins.user_commands.regen import RegenCommand
from kohakuterrarium.errors import ConflictError, ExternalCreatureUnsupportedError
from kohakuterrarium.modules.user_command.base import UserCommandContext

from tests.unit.external.conftest import Plain, build


async def test_regen_edit_rewind_and_branches_are_refused_with_a_conflict():
    creature, _ = build()
    async with creature:
        await creature.run("x")
        for call in (
            creature.regenerate_last_response(),
            creature.regenerate_last_response(on_busy="clear"),
            creature.edit_and_rerun(0, "y"),
            creature.edit_and_rerun(0, "y", on_busy="clear"),
            creature.rewind_to(0),
            creature.select_branch(),
        ):
            with pytest.raises(ExternalCreatureUnsupportedError) as info:
                await call
            assert isinstance(info.value, ConflictError)
        answer = await RegenCommand().execute("", UserCommandContext(agent=creature))
        assert "not supported by this creature" in answer.error
    assert len(creature.received) == 1
    assert [m["role"] for m in creature.conversation_history[-2:]] == [
        "user",
        "assistant",
    ]


async def test_input_on_another_branch_is_refused_on_the_live_one_accepted():
    creature, _ = build()
    async with creature:
        await creature.run("first")
        assert await creature.inject_input("again", branch_view={1: 1})
        with pytest.raises(ExternalCreatureUnsupportedError, match="branch"):
            await creature.inject_input("other", branch_view={1: 2})
    assert [t[0].text for t in creature.received] == ["first", "again"]


async def test_a_prompt_change_is_told_once_and_only_when_declared():
    section = ("runtime-graph", "## Working with the group")
    told, _ = build()
    plain, _ = build(Plain)
    for creature in (told, plain):
        async with creature:
            creature.set_system_prompt_section(*section)
            creature.set_system_prompt_section(*section)
            await creature.run("x")
    assert told.prompts == ["You are ext.\n\n## Working with the group"]
    assert plain.prompts == []


async def test_a_later_change_comes_with_a_message_until_a_compaction():
    async def compacts(creature, inputs):
        await creature.host.emit_activity("compact_done", {"id": "c1"})

    creature, _ = build(turns=[[("text", "a")], [("text", "b")], [compacts]])
    async with creature:
        await creature.run("one")
        opened = creature.host.system_prompt()
        creature.set_system_prompt_section("runtime-graph", "## The group\n\nADA")
        await creature.run("two")
        told = creature.received[-1][0].text
        assert "ADA" in told and told.endswith("two")
        assert creature.host.system_prompt() == opened and creature.prompts == []
        await creature.run("three")
        assert creature.received[-1][0].text == "three"
        await creature.run("four")
        assert creature.received[-1][0].text == "four"
        assert creature.prompts == [creature.host.system_prompt()]
        assert "ADA" in creature.prompts[0]


async def test_a_change_in_a_turn_that_failed_is_told_again():
    turns = [[("text", "a")], [("raise", "gone")], [("text", "b")], [("text", "c")]]
    creature, _ = build(turns=turns)
    async with creature:
        await creature.run("one")
        creature.set_system_prompt_section("runtime-graph", "## The group\n\nADA")
        await creature.run("two", raise_on_error=False)
        await creature.run("three")
        told = creature.received[-1][0].text
        assert "ADA" in told and told.endswith("three")
        await creature.run("four")
        assert creature.received[-1][0].text == "four"
