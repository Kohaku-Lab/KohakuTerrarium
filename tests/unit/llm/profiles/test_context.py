"""Unit tests for ``llm/profiles/context.py`` — context sizes and legacy groups.

A ``context`` variation group whose every option only sets ``max_context`` is
the legacy spelling of the numeric ``context=<n>`` selection. These tests pin
which groups count as legacy, and what folding one yields.
"""

import pytest

from kohakuterrarium.llm.profiles.compaction.length import length_held
from kohakuterrarium.llm.profiles.context import (
    fold_legacy_context,
    legacy_context_values,
)

# The shape kt-claude-code and older user presets still ship.
CC_CONTEXT = {
    "200k": {"max_context": 200000},
    "400k": {"max_context": 400000},
    "700k": {"max_context": 700000},
    "1m": {"max_context": 1000000},
}
REASONING = {"high": {"reasoning_effort": "high"}}


class TestLegacyContextValues:
    @pytest.mark.parametrize(
        "options",
        [
            {"1m": {"max_context": 1000000, "max_output": 64000}},
            {"1m": {"max_context": 1000000}, "fast": {"temperature": 0.1}},
            {"1m": {}},
            {"1m": {"max_context": "1m"}},
            {"1m": {"max_context": 0}},
            {"1m": {"max_context": True}},
            {"1m": None},
            {},
            None,
            ["1m"],
        ],
    )
    def test_anything_else_is_not_legacy(self, options):
        assert legacy_context_values(options) is None


def _sizes(**options):
    return {name: {"max_context": size} for name, size in options.items()}


class TestFoldLegacyContext:
    @pytest.mark.parametrize(
        ("options", "given_window", "given_aliases", "window", "aliases"),
        [
            # A name that is a size needs no alias.
            (CC_CONTEXT, None, {}, 1000000, {}),
            (CC_CONTEXT, 1048576, {}, 1048576, {}),
            (
                {**CC_CONTEXT, **_sizes(short=128000)},
                *(None, {}),
                *(1000000, {"short": 128000}),
            ),
            # What the group says counts, not what its name or an older alias says.
            ({"1m": {"max_context": 1048576}}, None, {}, 1048576, {"1m": 1048576}),
            (
                _sizes(long=900000),
                *(None, {"long": 1, "extra": 5}),
                *(900000, {"long": 900000, "extra": 5}),
            ),
        ],
    )
    def test_a_group_becomes_a_window_and_names(
        self, options, given_window, given_aliases, window, aliases
    ):
        groups = {"context": options, "reasoning": REASONING}
        folded = fold_legacy_context(groups, given_window, given_aliases)
        assert folded == ({"reasoning": REASONING}, window, aliases)
        assert "context" in groups

    def test_no_context_group_is_not_folded(self):
        assert fold_legacy_context({"reasoning": REASONING}, None, {}) is None
        assert fold_legacy_context({}, None, {}) is None


@pytest.mark.parametrize(
    "length,own,window,held",
    [
        (200_000, 1_048_576, 1_048_576, 200_000),
        (600_000, 1_048_576, 1_048_576, 600_000),
        (0, 1_048_576, 1_048_576, 1_048_576),
        # What a preset works with gives way to a length that was chosen, not to the usual.
        (600_000, 272_000, 1_050_000, 600_000),
        (0, 272_000, 1_050_000, 1_050_000),
        (200_000, 128_000, 400_000, 128_000),
        (600_000, 400_000, 400_000, 400_000),
        (600_000, 128_000, None, 128_000),
    ],
)
def test_how_long_a_conversation_gets_with_a_model(length, own, window, held):
    """The page counts by the same table: contextLength.test.js."""
    assert length_held(length, own, window) == held
