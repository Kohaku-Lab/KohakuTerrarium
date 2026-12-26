"""Unit tests for :mod:`kohakuterrarium.core.config.merge`."""

import pytest

from kohakuterrarium.core.config.merge import merge_configs


class TestScalarOverride:

    def test_child_none_does_not_override(self):
        out = merge_configs({"x": 1}, {"x": None})
        assert out["x"] == 1


@pytest.mark.parametrize(
    ("child", "kept"),
    [
        ({"controller": {"llm": "acme/m@reasoning=max"}}, False),
        ({"controller": {"llm": "acme/m@max"}}, False),
        ({"controller": {"variation_selections": {"reasoning": "low"}}}, False),
        ({"llm": "acme/m@reasoning=max"}, False),
        ({"controller": {"llm": "acme/m@speed=fast"}}, True),
        ({"controller": {"llm": "acme/m"}}, True),
        ({}, True),
    ],
)
def test_the_effort_of_the_base_yields_to_a_level_the_child_names(child, kept):
    base = {"controller": {"reasoning_effort": "medium", "temperature": 0.5}}
    out = merge_configs(base, child)["controller"]
    assert (out.get("reasoning_effort") == "medium") is kept
    assert out["temperature"] == 0.5


class TestDictShallowMerge:
    def test_keys_merge(self):
        out = merge_configs(
            {"controller": {"model": "a", "temp": 0.5}},
            {"controller": {"model": "b", "max_tokens": 100}},
        )
        assert out["controller"] == {"model": "b", "temp": 0.5, "max_tokens": 100}


class TestIdentityList:

    def test_base_missing_identity_passes_through(self):
        out = merge_configs(
            {"triggers": [{}, {"name": "n"}]},
            {"triggers": [{"name": "n", "v": 1}]},
        )
        # ``{}`` stays at index 0; ``n`` overwritten in place.
        assert out["triggers"][0] == {}
        assert out["triggers"][1] == {"name": "n", "v": 1}


def test_what_is_not_inherited_leaves_only_what_the_child_says():
    out = merge_configs(
        {
            "x": 1,
            "y": 2,
            "controller": {"model": "a", "t": 1},
            "tools": [{"name": "a"}],
        },
        {
            "no_inherit": ["x", "controller", "tools"],
            "controller": {"model": "b"},
            "tools": [{"name": "b"}],
        },
    )
    assert out == {"y": 2, "controller": {"model": "b"}, "tools": [{"name": "b"}]}


class TestPurity:
    def test_inputs_not_mutated(self):
        base = {"tools": [{"name": "a"}]}
        child = {"tools": [{"name": "a", "v": 1}]}
        snapshot_b = {"tools": [{"name": "a"}]}
        snapshot_c = {"tools": [{"name": "a", "v": 1}]}
        merge_configs(base, child)
        assert base == snapshot_b
        assert child == snapshot_c
