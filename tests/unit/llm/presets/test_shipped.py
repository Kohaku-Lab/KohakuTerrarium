"""The models KT ships: what is offered, what an old name means now."""

import pytest

from kohakuterrarium.llm.presets.aliases import ALIASES
from kohakuterrarium.llm.presets.catalog import (
    FRONT,
    PRESETS,
    front_presets,
    is_offered,
    recommended,
    successor_of,
)
from kohakuterrarium.llm.presets.shipped.retired import RETIRED
from kohakuterrarium.llm.profiles.resolve import (
    get_profile,
    list_all,
    profile_to_identifier,
)
from kohakuterrarium.llm.profiles.variations import apply_variation_groups

PROVIDERS = sorted({provider for provider, _ in PRESETS})


def _model(name: str) -> str:
    """A model id without its vendor, written one way on every provider."""
    return name.rsplit("/", 1)[-1].replace(".", "-")


@pytest.mark.parametrize(
    ("written", "runs"),
    [
        # A model that still answers runs itself, however its name was written.
        ("codex/gpt-6-sol", "codex/gpt-6-sol"),
        ("claude-opus-4.7-or", "openrouter/claude-opus-4.7"),
        ("gpt-5.4-api", "openai/gpt-5.4"),
        ("glm-5.3-coding", "glm-coding/glm-5.3"),
        ("mimo-v2.6-pro-direct", "mimo/mimo-v2.6-pro"),
        ("anthropic/opus", "anthropic/claude-opus-5.6"),
        # One that is gone runs its successor at the same provider.
        ("codex/gpt-5.4", "codex/gpt-6.2-sol"),
        ("gpt-5.4-or", "openrouter/gpt-6.2-sol"),
        ("openrouter/gpt-5.4-or", "openrouter/gpt-6.2-sol"),
        ("gpt-5.3-codex-spark", "codex/gpt-6-luna"),
        ("claude-opus-4.6-direct", "anthropic/claude-opus-5.6"),
        ("gemini-3.1-pro-direct", "gemini/gemini-4-carbon"),
        ("glm-5.2-1m-coding", "glm-coding/glm-5.4"),
        ("openrouter/codestral", "openrouter/mistral-5-flash"),
        ("mimo-v2.5-pro-or", "openrouter/mimo-v2.6-pro"),
        ("grok-4", "openrouter/grok-4.7"),
        # Its options go along as far as the successor has them.
        ("codex/gpt-5.4@reasoning=high", "codex/gpt-6.2-sol@reasoning=high"),
        (
            "codex/gpt-5.6-terra@speed=ultrafast,context=200k",
            "codex/gpt-6.1-terra@context=200k",
        ),
        ("openrouter/gpt-5.4@reasoning=off", "openrouter/gpt-6.2-sol@reasoning=low"),
    ],
)
def test_a_name_in_an_old_config_still_runs(written, runs):
    assert profile_to_identifier(get_profile(written)) == runs


def test_every_newer_name_leads_to_a_model_that_is_offered():
    offered = {key for key, preset in PRESETS.items() if is_offered(preset)}
    named = {(provider, new) for (provider, _), new in RETIRED.items()}
    named |= {
        tuple(newer.split("/", 1)) for key in PRESETS if (newer := successor_of(*key))
    }
    assert named - offered == set()
    assert set(ALIASES.values()) - PRESETS.keys() == set()
    # A name that stands in both tables would run the successor of a living model.
    assert RETIRED.keys() & PRESETS.keys() == set()


def test_who_chooses_sees_a_handful_first_and_the_default_among_it():
    rows = list_all()
    for provider in PROVIDERS:
        shown = [r for r in rows if r["provider"] == provider]
        front = [r["name"] for r in shown if r["front"]]
        assert 1 <= len(front) <= FRONT, provider
        assert recommended(provider)[0] == front[0], provider
        # Those with a newer model come last.
        kept = [not is_offered(PRESETS[(provider, r["name"])]) for r in shown]
        assert kept == sorted(kept), provider
    assert {key for key in front_presets() if not is_offered(PRESETS[key])} == set()


def test_what_a_claude_or_gemini_key_offers_is_offered_through_openrouter_too():
    routed = {
        _model(p["model"]) for (prov, _), p in PRESETS.items() if prov == "openrouter"
    }
    missing = {
        name
        for (provider, name), preset in PRESETS.items()
        if provider in ("anthropic", "gemini")
        and is_offered(preset)
        and _model(preset["model"]) not in routed
    }
    assert missing == set()


@pytest.mark.parametrize("key", sorted(PRESETS), ids="/".join)
def test_every_option_of_a_preset_can_be_applied(key):
    """A patch outside the fields of a preset is refused only when it is chosen."""
    preset = PRESETS[key]
    groups = preset.get("variation_groups", {})
    for group, options in groups.items():
        for option in options:
            apply_variation_groups(preset, groups, {group: option})
    every_last = {group: list(options)[-1] for group, options in groups.items()}
    apply_variation_groups(preset, groups, every_last)


@pytest.mark.parametrize("key", [k for k in PRESETS if k[0] == "codex"], ids="/".join)
def test_the_sign_in_with_chatgpt_gets_no_effort_or_mode_it_refuses(key):
    groups = PRESETS[key]["variation_groups"]
    assert not {"none", "off", "ultra"} & groups["reasoning"].keys()
    assert "mode" not in groups


def test_effort_and_mode_of_one_request_do_not_overwrite_each_other():
    preset = PRESETS[("openai", "gpt-6.2-sol")]
    chosen = {"reasoning": "max", "mode": "pro", "speed": "fast", "context": "400k"}
    sent = apply_variation_groups(preset, preset["variation_groups"], chosen)
    assert sent["extra_body"]["reasoning"]["effort"] == "max"
    assert sent["extra_body"]["reasoning"]["mode"] == "pro"
    assert sent["extra_body"]["service_tier"] == "priority"
    assert sent["max_context"] == 400_000


@pytest.mark.parametrize(
    ("asked", "runs"),
    [
        ("anthropic/claude-opus-5.6@reasoning=none", "low"),
        ("anthropic/claude-opus-5.6@minimal", "low"),
        ("openrouter/glm-5.4@reasoning=medium", "low"),
        ("openrouter/glm-5.4@reasoning=xhigh", "high"),
        ("openrouter/claude-haiku-4.5@reasoning=max", "high"),
        ("glm-coding/glm-5.4@reasoning=xhigh", "high"),
        ("glm-coding/glm-5.3-flash@reasoning=minimal", "low"),
    ],
)
def test_a_level_the_model_lacks_becomes_the_nearest(asked, runs):
    assert get_profile(asked).selected_variations == {"reasoning": runs}
