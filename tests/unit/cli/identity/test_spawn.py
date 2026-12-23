"""Unit tests for ``kt config spawn``."""

import argparse

import pytest

from kohakuterrarium.cli.config.config import config_cli
from kohakuterrarium.cli.parser.config import add_config_subparser
from kohakuterrarium.terrarium.spawn.settings import SpawnSettings, load_settings


def _run(*words: str) -> int:
    parser = argparse.ArgumentParser()
    add_config_subparser(parser.add_subparsers())
    return config_cli(parser.parse_args(["config", "spawn", *words]))


def test_set_changes_what_the_whole_kt_uses_and_show_tells_it(capsys):
    assert _run("set", "first", "6") == 0
    assert _run("set", "ratio", "0.34") == 0
    assert load_settings() == SpawnSettings(6, 0.34)
    capsys.readouterr()
    assert _run() == 0
    assert "by generation: 6, 2, 0" in capsys.readouterr().out
    assert _run("set", "first", "unlimited") == 0
    assert load_settings().first == "unlimited"
    assert _run("set", "first", "default") == 0
    assert load_settings() == SpawnSettings(16, 0.34)


@pytest.mark.parametrize(
    ("field", "value"), [("first", "-1"), ("first", "many"), ("ratio", "2")]
)
def test_a_bad_value_is_said_and_not_stored(field, value, capsys):
    assert _run("set", field, value) == 1
    assert f"spawn.{field} must be" in capsys.readouterr().out
    assert load_settings() == SpawnSettings()
