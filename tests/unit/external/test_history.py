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
