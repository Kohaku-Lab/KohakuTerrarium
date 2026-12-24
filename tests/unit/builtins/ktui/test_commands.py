"""Unit tests for :mod:`kohakuterrarium.builtins.ktui.commands`."""

from types import SimpleNamespace

import pytest

from kohakuterrarium.builtins.ktui.commands import command_list, help_text


def test_help_lists_what_ktui_has_and_leaves_the_keys_to_f1():
    commands = {
        "model": SimpleNamespace(description="Show or switch the model"),
        "exit": SimpleNamespace(description="Exit the session"),
    }
    agent = SimpleNamespace(list_user_commands=lambda: commands)
    entry = SimpleNamespace(agent=agent)
    lines = help_text(entry).splitlines()
    assert "- `/focus <name>` show another creature" in lines
    assert "- `/model` Show or switch the model" in lines
    assert len([line for line in lines if "`/exit`" in line]) == 1
    assert lines[-1] == "F1 lists every key."
    assert "Ctrl+" not in help_text(entry)
    # stopping the session is ktui's only when a server runs it
    assert "`/stop`" not in help_text(entry) and "`/stop`" in help_text(entry, True)


def _listed(names, **options):
    commands = {
        name: SimpleNamespace(description=name, aliases=aliases)
        for name, aliases in names.items()
    }
    agent = SimpleNamespace(list_user_commands=lambda: commands)
    return command_list(SimpleNamespace(agent=agent), **options)


def test_a_bare_slash_begins_with_the_most_used_ones():
    listed = [c["name"] for c in _listed({"clear": [], "model": ["llm"]}, alone=True)]
    assert listed[:3] == ["new", "resume", "model"]
    assert "focus" not in listed and "clear" in listed[3:]
    assert "focus" in [c["name"] for c in _listed({"clear": []})]


def test_a_command_of_the_same_other_name_is_listed_once():
    listed = _listed({"settings": ["config"]})
    assert [c["name"] for c in listed if c["name"] in ("config", "settings")] == [
        "config"
    ]


@pytest.mark.parametrize(
    "word, command", [("quit", "exit"), ("history", "resume"), ("llm", "model")]
)
def test_a_command_is_known_by_the_words_of_other_programs(word, command):
    listed = _listed({"model": ["llm"], "exit": ["quit"]})
    assert command in [c["name"] for c in listed if word in c["also"].split()]
