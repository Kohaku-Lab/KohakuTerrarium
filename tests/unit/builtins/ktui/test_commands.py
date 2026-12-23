"""Unit tests for :mod:`kohakuterrarium.builtins.ktui.commands`."""

from types import SimpleNamespace

from kohakuterrarium.builtins.ktui.commands import help_text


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
