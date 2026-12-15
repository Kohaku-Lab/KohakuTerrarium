"""Regression tests for current Codex subscription preset metadata."""

import pytest

from kohakuterrarium.llm.presets.catalog import PRESETS, get_all_presets, resolve_alias
from kohakuterrarium.llm.profiles.variations import apply_variation_groups


@pytest.mark.parametrize("model", ["gpt-6.1-sol", "gpt-6-sol", "gpt-6-luna"])
def test_current_codex_preset_preserves_model_and_composes_variations(model):
    preset = PRESETS[model]
    assert get_all_presets()[("codex", model)]["model"] == model
    assert preset["provider"] == "codex"
    assert preset["max_context"] == 1_000_000
    assert preset["max_output"] == 128000
    assert preset["reasoning_effort"] == "medium"
    assert preset["extra_body"] == {"websocket_mode": True}
    patched = apply_variation_groups(
        preset,
        preset["variation_groups"],
        {"reasoning": "max", "context": "1m", "speed": "fast"},
    )
    assert patched["model"] == model
    assert patched["reasoning_effort"] == "max"
    assert patched["max_context"] == 1000000
    assert patched["service_tier"] == "priority"
    assert "mode" not in preset["variation_groups"]
    assert "none" not in preset["variation_groups"]["reasoning"]


def test_luna_does_not_inherit_sol_ultra():
    assert set(PRESETS["gpt-6-luna"]["variation_groups"]["reasoning"]) == {
        "low",
        "medium",
        "high",
        "xhigh",
        "max",
    }
    for model in ("gpt-6.1-sol", "gpt-6-sol", "gpt-6-astra"):
        assert PRESETS[model]["variation_groups"]["reasoning"]["ultra"] == {
            "reasoning_effort": "ultra"
        }


def test_existing_codex_defaults_and_aliases_are_unchanged():
    assert PRESETS["gpt-6-astra"]["max_context"] == 1000000
    assert PRESETS["gpt-6-astra"]["reasoning_effort"] == "xhigh"
    assert resolve_alias("sol") == ("codex", "gpt-5.6-sol")
    assert resolve_alias("gpt6") == ("codex", "gpt-6-astra")


@pytest.mark.parametrize(
    "model,effort,sibling",
    [
        # The family window is the full 1M; the Codex client's own 500k/272k
        # operating budgets are not imposed on KT.
        ("gpt-6.2-sol", "medium", "gpt-6.1-sol"),
        ("gpt-6.2-astra", "xhigh", "gpt-6-astra"),
        ("gpt-6.1-terra", "xhigh", "gpt-5.6-terra"),
    ],
)
def test_newest_codex_presets_follow_the_catalog(model, effort, sibling):
    preset = get_all_presets()[("codex", model)]
    assert preset["model"] == model
    assert preset["max_context"] == 1_000_000
    assert preset["context_window"] == 1_000_000
    assert preset["max_output"] == 128000
    assert preset["reasoning_effort"] == effort == PRESETS[sibling]["reasoning_effort"]
    assert preset["extra_body"] == {"websocket_mode": True}
    groups = preset["variation_groups"]
    assert set(groups) == {"reasoning", "speed"}
    assert list(groups["reasoning"]) == [
        "low",
        "medium",
        "high",
        "xhigh",
        "max",
        "ultra",
    ]
    patched = apply_variation_groups(
        preset, groups, {"reasoning": "ultra", "speed": "fast", "context": "872k"}
    )
    assert patched["reasoning_effort"] == "ultra"
    assert patched["service_tier"] == "priority"
    assert patched["max_context"] == 872000


@pytest.mark.parametrize(
    "model",
    [
        "gpt-6-astra",
        "gpt-6.2-astra",
        "gpt-6.2-sol",
        "gpt-6.1-terra",
        "gpt-6-luna",
    ],
)
def test_family_presets_have_no_persistent_level(model):
    """Catalog-only models own persistent; the shipped family presets do not."""
    assert "persistent" not in PRESETS[model]["variation_groups"]["reasoning"]


@pytest.mark.parametrize(
    "model",
    ["gpt-6-astra", "gpt-6.1-sol", "gpt-6.2-astra", "gpt-6.2-sol"],
)
def test_ultrafast_models_offer_the_ultrafast_tier(model):
    """models.dev lists ultrafast for exactly these models.

    The tier list follows models.dev ``experimental.modes``; KT offers
    ultrafast only where that registry documents it.
    """
    group = PRESETS[model]["variation_groups"]["speed"]
    assert group == {
        "normal": {},
        "fast": {"service_tier": "priority"},
        "ultrafast": {"service_tier": "ultrafast"},
    }


@pytest.mark.parametrize(
    "model",
    [
        "gpt-6-sol",
        "gpt-6-luna",
        "gpt-6.1-terra",
        "gpt-5.6-sol",
        "gpt-5.6-terra",
        "gpt-5.6-luna",
    ],
)
def test_other_models_keep_normal_and_fast(model):
    """Every other Codex preset keeps the normal/fast speed group."""
    group = PRESETS[model]["variation_groups"]["speed"]
    assert group == {
        "normal": {},
        "fast": {"service_tier": "priority"},
    }


def test_resolved_ultrafast_variation_sends_the_tier():
    """``codex/gpt-6.2-astra@speed=ultrafast`` resolves and patches the tier."""
    preset = get_all_presets()[("codex", "gpt-6.2-astra")]
    patched = apply_variation_groups(
        preset,
        preset["variation_groups"],
        {"speed": "ultrafast"},
    )
    assert patched["service_tier"] == "ultrafast"
