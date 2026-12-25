"""Unit tests for :mod:`kohakuterrarium.builtins.ktui.pages.settings.options`."""

import pytest

from kohakuterrarium.builtins.ktui.pages.settings.options import (
    NO_VALUE,
    field,
    parse,
    shown,
)
from kohakuterrarium.builtins.module_words import ModuleWords

WORDS = {"type": "list", "item_type": "string"}


@pytest.mark.parametrize(
    ("spec", "value", "text"),
    [
        ({"type": "bool"}, True, "on"),
        ({"type": "bool"}, False, "off"),
        ({"type": "int"}, 0, "0"),
        ({"type": "float"}, 1.5, "1.5"),
        ({"type": "string"}, "a, b", "a, b"),
        ({"type": "enum", "values": ["x"]}, "x", "x"),
        (WORDS, ["write", "bash"], "write, bash"),
        (WORDS, [], ""),
        (WORDS, ["a,b", "c"], '["a,b", "c"]'),
        ({"type": "list"}, [1, 2], "[1, 2]"),
        ({"type": "dict"}, {"k": "中"}, '{"k": "中"}'),
    ],
)
def test_what_is_shown_is_read_back_as_the_same_value(spec, value, text):
    assert shown(spec, value) == text
    assert parse(spec, text) == value


@pytest.mark.parametrize(
    ("spec", "text", "why"),
    [
        ({"type": "int", "min": 1}, "0", "takes a whole number from 1"),
        ({"type": "int"}, "1.5", "takes a whole number"),
        ({"type": "float", "max": 1}, "2", "takes a number to 1"),
        ({"type": "float", "min": 0}, "nan", "takes a number from 0"),
        ({"type": "dict"}, "[1]", "takes a JSON object"),
        ({"type": "list"}, "{}", "takes a JSON list"),
        ({"type": "dict"}, "{a", "not JSON: .* at 2"),
    ],
)
def test_what_is_not_taken_says_what_is(spec, text, why):
    with pytest.raises(ValueError, match=why):
        parse(spec, text)


def test_emptied_is_the_default():
    assert parse({"type": "int", "default": 4}, " ") == 4
    assert parse({"type": "float", "default": None}, "") is None
    assert parse({"type": "int"}, "") is NO_VALUE
    assert parse({"type": "list", "item_type": "string", "default": ["a"]}, "") == []


def test_a_choice_without_a_value_can_stay_without_one():
    own = ModuleWords({"type": "plugin", "name": "of-a-package"}, "zh-TW")
    first, *others = field("mode", {"type": "enum", "values": ["a", "b"]}, None, own)[
        "options"
    ]
    assert first == "" and [o["value"] for o in others] == ["a", "b"]
    switch = field("mode", {"type": "bool"}, True, own)["options"]
    assert [o["value"] for o in switch] == ["on", "off"]


def test_a_choice_is_shown_in_the_language_and_kept_as_it_is():
    spec = {"type": "enum", "values": ["none", "duckduckgo"], "doc": "What then."}
    search = {"type": "tool", "name": "web_search"}
    english, chinese = (
        field("fallback", spec, "none", ModuleWords(search, language))
        for language in ("en", "zh-TW")
    )
    assert chinese["name"] == "fallback" and chinese["value"] == "none"
    assert [o["value"] for o in chinese["options"]] == spec["values"]
    for part in ("label", "hint"):
        assert chinese[part] != english[part]
    assert chinese["options"][0]["label"] != english["options"][0]["label"]


def test_an_option_that_is_not_set_shows_its_default():
    own = ModuleWords({"type": "plugin", "name": "of-a-package"}, "en")
    switch = field("loud", {"type": "bool", "default": True}, None, own)
    assert switch["value"] == "on"
    assert [o["value"] for o in switch["options"]] == ["on", "off"]
    assert field("tries", {"type": "int", "default": 3}, None, own)["value"] == "3"
    assert field("tries", {"type": "int", "default": 3}, 0, own)["value"] == "0"
