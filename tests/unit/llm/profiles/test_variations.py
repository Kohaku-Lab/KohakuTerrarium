"""``model@group=option``: how it is read and what it changes."""

import copy

import pytest

from kohakuterrarium.llm.profiles.types import LLMPreset
from kohakuterrarium.llm.profiles.variations import (
    apply_patch_map,
    apply_variation_groups,
    deep_merge_dicts,
    format_context_size,
    normalize_variation_selections,
    parse_context_size,
    parse_variation_selector,
)


@pytest.mark.parametrize(
    "selector, read",
    [
        ("gpt-x", {}),
        ("gpt-x@speed=fast", {"speed": "fast"}),
        ("gpt-x@a=1,b=2", {"a": "1", "b": "2"}),
        ("gpt-x@fast", {"__option__": "fast"}),
        ("@fast", "missing a preset/model name"),
        ("gpt-x@   ", "is empty"),
        ("gpt-x@a=1,,b=2", "empty variation selection"),
        ("gpt-x@=1", "Invalid variation selection"),
        ("gpt-x@fast,slow", "only specify one option"),
    ],
)
def test_a_selector(selector, read):
    if isinstance(read, dict):
        assert parse_variation_selector(selector) == ("gpt-x", read)
        return
    with pytest.raises(ValueError, match=read):
        parse_variation_selector(selector)


@pytest.mark.parametrize(
    "base, patch, result",
    [
        ({}, {"extra_body.a.b": "high"}, {"extra_body": {"a": {"b": "high"}}}),
        ({"temperature": 0.5}, {"temperature": 0.9}, {"temperature": 0.9}),
        ({"extra_body": {"a": [1]}}, {}, {"extra_body": {"a": [1]}}),
        ({}, {"model": "gpt-y"}, "Unsupported variation patch target"),
        ({"temperature": 0.5}, {"temperature.x": 1}, "is not an object"),
    ],
)
def test_a_patch(base, patch, result):
    before = copy.deepcopy(base)
    if isinstance(result, str):
        with pytest.raises(ValueError, match=result):
            apply_patch_map(base, patch)
    else:
        made = apply_patch_map(base, patch)
        assert made == result and made is not base
    assert base == before


@pytest.mark.parametrize(
    "base, override, merged",
    [
        (
            {"e": {"a": 1, "b": 2}},
            {"e": {"b": 9, "c": 3}},
            {"e": {"a": 1, "b": 9, "c": 3}},
        ),
        ({"k": {"x": 1}}, {"k": "scalar"}, {"k": "scalar"}),
        ({"k": 1}, {}, {"k": 1}),
    ],
)
def test_nested_settings_are_merged_into_a_new_one(base, override, merged):
    before = copy.deepcopy((base, override))
    assert deep_merge_dicts(base, override) == merged
    assert (base, override) == before


GROUPS = {
    "speed": {"fast": {"temperature": 0.2}, "slow": {"temperature": 0.9}},
    "depth": {"deep": {"reasoning_effort": "high"}},
    "window": {"wide": {"max_context": 9}},
}
SHARED = {"g1": {"same": {"temperature": 0.1}}, "g2": {"same": {"temperature": 0.2}}}
OWN = {"context": {"small": {"max_context": 32000, "max_output": 4000}}}


@pytest.mark.parametrize(
    "groups, chosen, normal, result",
    [
        (GROUPS, {"speed": "fast"}, {"speed": "fast"}, {"temperature": 0.2}),
        (
            GROUPS,
            {"speed": "slow", "depth": "deep"},
            {"speed": "slow", "depth": "deep"},
            {"temperature": 0.9, "reasoning_effort": "high"},
        ),
        (
            GROUPS,
            {"__option__": "deep"},
            {"depth": "deep"},
            {"reasoning_effort": "high"},
        ),
        # a size needs no group: every model takes one
        ({}, {"context": "500K"}, {"context": "500k"}, {"max_context": 500_000}),
        ({}, {"context": "1000000"}, {"context": "1m"}, {"max_context": 1_000_000}),
        (GROUPS, {"__option__": "1m"}, {"context": "1m"}, {"max_context": 1_000_000}),
        (
            GROUPS,
            {"depth": "deep", "context": "500k"},
            {"depth": "deep", "context": "500k"},
            {"max_context": 500_000, "reasoning_effort": "high"},
        ),
        (OWN, {"context": "small"}, {"context": "small"}, OWN["context"]["small"]),
    ],
)
def test_a_choice_and_what_it_changes(groups, chosen, normal, result):
    preset = LLMPreset(name="p", model="m", variation_groups=groups)
    assert normalize_variation_selections(chosen, preset) == normal
    base = {"max_context": 1, "temperature": 0.7}
    assert apply_variation_groups(base, groups, normal) == {**base, **result}
    assert base == {"max_context": 1, "temperature": 0.7}


@pytest.mark.parametrize(
    "groups, chosen, words",
    [
        (GROUPS, {"bogus": "x"}, "Unknown variation group"),
        (GROUPS, {"speed": "warp"}, "Unknown variation option"),
        (GROUPS, {"__option__": "hgih"}, "Unknown variation option 'hgih'"),
        (SHARED, {"__option__": "same"}, "Ambiguous variation option"),
        ({}, {"context": "huge"}, "Invalid context size 'huge'"),
    ],
)
def test_a_choice_that_is_not_there(groups, chosen, words):
    preset = LLMPreset(name="p", model="m", variation_groups=groups)
    with pytest.raises(ValueError, match=words):
        normalize_variation_selections(chosen, preset)


@pytest.mark.parametrize(
    "groups, chosen, path",
    [
        (SHARED, {"g1": "same", "g2": "same"}, "temperature"),
        (GROUPS, {"window": "wide", "context": "1m"}, "max_context"),
    ],
)
def test_two_choices_that_change_the_same(groups, chosen, path):
    with pytest.raises(ValueError, match=f"conflict on '{path}'"):
        apply_variation_groups({}, groups, chosen)


@pytest.mark.parametrize(
    "text, tokens, canonical",
    [
        ("500000", 500_000, "500k"),
        ("272K", 272_000, "272k"),
        ("1M", 1_000_000, "1m"),
        ("1.5m", 1_500_000, "1500k"),
        ("0.5k", 500, "500"),
        (" 64k ", 64_000, "64k"),
        ("1234", 1234, "1234"),
    ],
)
def test_a_size(text, tokens, canonical):
    assert parse_context_size(text) == tokens
    assert format_context_size(tokens) == canonical
    assert parse_context_size(canonical) == tokens


@pytest.mark.parametrize(
    "text", ["", "big", "-5k", "0", "0k", "1.0005k", "1g", "k", "1e6", "1,000"]
)
def test_what_is_no_size(text):
    with pytest.raises(ValueError, match="Invalid context size"):
        parse_context_size(text)
