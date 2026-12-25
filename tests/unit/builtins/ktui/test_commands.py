"""Which commands ktui offers behind a slash, and by which words they are known."""

from types import SimpleNamespace

import pytest

from kohakuterrarium.terminal.ktui.shell.commands import command_list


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
