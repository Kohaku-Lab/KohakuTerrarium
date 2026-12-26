"""Unit tests for :mod:`kohakuterrarium.terminal.ktui.models.called`."""

import pytest

from kohakuterrarium.terminal.ktui.models.called import called, called_in

AGY = {
    "name": "gemini-4-helium",
    "provider": "agy",
    "max_context": 1_000_000,
    "extra_body": {"mode": "auto"},
    "variation_groups": {
        "mode": {
            "auto": {"extra_body.mode": "auto"},
            "plan": {"extra_body.mode": "plan"},
        },
        "thought_level": {"xhigh": {"extra_body.thought_level": "xhigh"}},
        "sandbox": {"on": {"extra_body.sandbox": True}},
    },
}
SOL = "openai/gpt-6.2-sol"
PRESETS = [
    {"name": "gpt-6", "provider": "codex"},
    {"name": "gpt-6", "provider": "openai", "available": False},
    {"name": "shared", "provider": "openai"},
    {"name": "shared", "login_provider": "openrouter"},
    AGY,
]


@pytest.mark.parametrize(
    ("selector", "shown"),
    [
        ("server-127-0-0-1/qwen3-8b", "qwen3-8b"),
        ("codex/gpt-6@reasoning=high", "gpt-6 · Reasoning high"),
        ("openai/shared", "openai/shared"),
        ("openrouter/z-ai/glm-5", "z-ai/glm-5"),
        ("raw-model", "raw-model"),
        # what it does anyway is not said
        (
            "agy/gemini-4-helium@mode=auto,thought_level=xhigh",
            "gemini-4-helium · Thinking xhigh",
        ),
        (
            "agy/gemini-4-helium@mode=plan,sandbox=on",
            "gemini-4-helium · Mode plan · sandbox on",
        ),
        ("agy/gemini-4-helium@context=1m", "gemini-4-helium"),
        ("agy/gemini-4-helium@context=400000", "gemini-4-helium · Context 400k"),
        ("codex/gpt-6@high", "gpt-6 · high"),
    ],
)
def test_a_model_is_called_by_its_name_and_the_options_that_differ(selector, shown):
    assert called(selector, PRESETS) == shown


@pytest.mark.parametrize(
    ("room", "shown"),
    [
        (60, "openai/gpt-6.2-sol · Effort high · ctx 12%"),
        (38, "openai/gpt-6.2-sol · high · ctx 12%"),
        (30, "openai/gpt-6.2-sol · ctx 12%"),
        (20, "openai/gpt-6.2-sol"),
        (12, "gpt-6.2-sol"),
        (9, "gpt-…-sol"),
        (4, ""),
    ],
)
def test_the_name_is_the_last_that_gives_way(room, shown):
    twins = [{"name": "gpt-6.2-sol", "provider": name} for name in ("openai", "agy")]
    assert called_in(room, f"{SOL}@effort=high", twins, "ctx 12%") == shown
