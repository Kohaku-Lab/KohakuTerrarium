"""``external/history.py``: history edits refused; prompt refreshes forwarded."""

import pytest

from kohakuterrarium.builtins.user_commands.regen import RegenCommand
from kohakuterrarium.errors import ConflictError, ExternalCreatureUnsupportedError
from kohakuterrarium.modules.user_command.base import UserCommandContext
from kohakuterrarium.testing.external import ScriptedExternalCreature

from tests.unit.external.conftest import build


class Plain(ScriptedExternalCreature):
    interfaces = frozenset({"converse", "tools"})


class EditsHistory(ScriptedExternalCreature):
    interfaces = ScriptedExternalCreature.interfaces | {"history_edit"}

    async def regenerate_last_response(self, **kwargs):
        self.calls.append("regen")

    async def edit_and_rerun(self, *args, **kwargs):
        self.calls.append("edit")
        return True

    async def rewind_to(self, message_idx):
        self.calls.append("rewind")


class TestHistoryEdits:
    async def test_regen_edit_rewind_are_refused_with_a_conflict(self):
        creature, _ = build()
        async with creature:
            await creature.run("x")
            for call in (
                creature.regenerate_last_response(),
                creature.edit_and_rerun(0, "y"),
                creature.rewind_to(0),
                creature.select_branch(),
            ):
                with pytest.raises(ExternalCreatureUnsupportedError) as info:
                    await call
                assert isinstance(info.value, ConflictError)
                assert isinstance(info.value, ValueError)
                assert "not supported by this creature" in str(info.value)
        assert len(creature.received) == 1
        assert len(creature.conversation_history) == 3

    async def test_regen_command_answers_unsupported(self):
        creature, _ = build()
        async with creature:
            result = await RegenCommand().execute(
                "", UserCommandContext(agent=creature)
            )
        assert "not supported by this creature" in result.error

    async def test_clear_mode_still_refuses(self):
        """on_busy="clear" cannot clear a harness-owned conversation (g)."""
        creature, _ = build()
        async with creature:
            await creature.run("x")
            with pytest.raises(ExternalCreatureUnsupportedError):
                await creature.regenerate_last_response(on_busy="clear")
            with pytest.raises(ExternalCreatureUnsupportedError):
                await creature.edit_and_rerun(0, "y", on_busy="clear")
        assert len(creature.received) == 1

    async def test_declared_history_edit_uses_the_subclass(self):
        creature, _ = build(EditsHistory)
        await creature.regenerate_last_response()
        assert await creature.edit_and_rerun(0, "y") is True
        await creature.rewind_to(0)
        assert creature.calls == ["regen", "edit", "rewind"]

    async def test_input_on_another_branch_is_refused_on_the_live_one_accepted(self):
        creature, _ = build()
        async with creature:
            await creature.run("first")
            assert await creature.inject_input("again", branch_view={1: 1})
            with pytest.raises(ExternalCreatureUnsupportedError, match="branch"):
                await creature.inject_input("other", branch_view={1: 2})
        assert [t[0].text for t in creature.received] == ["first", "again"]


class TestPromptRefresh:
    async def test_declared_system_prompt_hears_about_changes(self):
        creature, _ = build()
        async with creature:
            creature.set_system_prompt_section(
                "runtime-graph", "## Working with the group"
            )
            creature.set_system_prompt_section(
                "runtime-graph", "## Working with the group"
            )
            await creature.run("x")
        assert len(creature.prompts) == 1
        assert creature.prompts[0].endswith("## Working with the group")

    async def test_a_later_change_comes_with_a_message_until_a_compaction(self):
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

    async def test_a_change_in_a_turn_that_failed_is_told_again(self):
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

    async def test_undeclared_system_prompt_is_not_notified(self):
        creature, _ = build(Plain)
        async with creature:
            creature.set_system_prompt_section("runtime-graph", "## Group")
            await creature.run("x")
        assert creature.prompts == []
