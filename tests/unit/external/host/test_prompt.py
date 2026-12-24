"""``external/host/prompt.py``: what the harness gets as its system prompt."""

import pytest

from kohakuterrarium.testing.external import ScriptedExternalCreature

from tests.unit.external.conftest import build


class NoTools(ScriptedExternalCreature):
    interfaces = frozenset({"converse", "system_prompt"})


def test_rendered_base_without_kt_tool_sections():
    creature, _ = build(tools=["read", "bash"])
    prompt = creature.host.system_prompt()
    assert prompt == "You are ext."
    kt_prompt = creature.get_system_prompt()
    assert kt_prompt.startswith("You are ext.") and len(kt_prompt) > len(prompt)


@pytest.mark.parametrize(
    "cls, prompt",
    [
        (ScriptedExternalCreature, "You are ext.\n\n## Working with the group"),
        (NoTools, "You are ext."),
    ],
)
def test_group_sections_follow_the_tools_interface(cls, prompt):
    creature, _ = build(cls)
    creature.set_system_prompt_section("runtime-graph", "## Working with the group")
    assert creature.host.system_prompt() == prompt


def test_appends_and_replacement():
    creature, _ = build()
    creature.update_system_prompt("Be brief.")
    assert creature.host.system_prompt() == "You are ext.\n\nBe brief."
    creature.update_system_prompt("Only this.", replace=True)
    assert creature.host.system_prompt() == "Only this."
