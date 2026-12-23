"""Unit tests for :mod:`kohakuterrarium.terrarium.spawn.settings`."""

import json

import pytest

from kohakuterrarium.errors import ConfigError
from kohakuterrarium.terrarium.spawn.settings import (
    SpawnSettings,
    load_settings,
    save_settings,
    settings_path,
    watch,
)


def test_one_value_is_stored_and_the_other_kept():
    assert load_settings() == SpawnSettings(16, 0.5)
    save_settings({"ratio": 1})
    assert save_settings({"first": "unlimited"}) == SpawnSettings("unlimited", 1)
    assert load_settings() == SpawnSettings("unlimited", 1)
    assert save_settings({"ratio": None}) == SpawnSettings("unlimited", 0.5)


def test_a_file_changed_by_another_program_is_read_again():
    save_settings({"first": 4})
    assert load_settings().first == 4
    settings_path().write_text(json.dumps({"first": 128}), "utf-8")
    assert load_settings() == SpawnSettings(128, 0.5)
    for broken in ("{", "[]", '{"first": -2}'):
        settings_path().write_text(broken, "utf-8")
        assert load_settings() == SpawnSettings()


def test_a_bad_value_stores_nothing_and_tells_nobody():
    told = []

    class Watcher:
        def spawn_settings_changed(self):
            told.append(load_settings())

    watcher = Watcher()
    watch(watcher)
    save_settings({"first": 2})
    with pytest.raises(ConfigError, match="spawn.ratio"):
        save_settings({"ratio": 2})
    assert told == [SpawnSettings(2, 0.5)] == [load_settings()]


@pytest.mark.parametrize(
    ("first", "ratio", "words"),
    [
        (16, 0.5, "16, 8, 4, 2, 1, 0"),
        (10, 0.1, "10, 1, 0"),
        (3, 1, "3 for each"),
        (0, 0.5, "0"),
        ("unlimited", 0.5, "no limit"),
    ],
)
def test_the_limits_in_words(first, ratio, words):
    assert SpawnSettings(first, ratio).in_words == words
