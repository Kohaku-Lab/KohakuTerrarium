"""``external/host/prompt.py``: what the harness gets as its system prompt."""

from tests.unit.external.conftest import build


def test_rendered_base_without_kt_tool_sections():
    creature, _ = build(tools=["read", "bash"])
    prompt = creature.host.system_prompt()
    assert prompt == "You are ext."
    kt_prompt = creature.get_system_prompt()
    assert kt_prompt.startswith("You are ext.") and len(kt_prompt) > len(prompt)


def test_appends_and_replacement():
    creature, _ = build()
    creature.update_system_prompt("Be brief.")
    assert creature.host.system_prompt() == "You are ext.\n\nBe brief."
    creature.update_system_prompt("Only this.", replace=True)
    assert creature.host.system_prompt() == "Only this."
