"""The table of model prices: which model a name means, and which rates hold for it."""

from datetime import datetime, timezone

import pytest

from kohakuterrarium.llm.presets.catalog import PRESETS
from kohakuterrarium.llm.presets.prices import PRICES, price_of

# A Sunday, so no maker's busy hours apply.
SUNDAY = datetime(2026, 12, 20, 2, tzinfo=timezone.utc)
MONDAY = datetime(2026, 12, 21, 2, tzinfo=timezone.utc)

# Models whose makers show no price in dollars that could be read.
WITHOUT_A_PRICE = {
    "gpt-daybreak-blue-latest",
    "grok-4.7-build-fast",
    "k3.1-pro",
    "k3.2-flash",
    "kimi-for-coding",
    "mimo-v2.6-flash",
    "mimo-v2.6-pro",
    "google/gemini-3-pro-image",
    "google/gemini-nano-banana-2.1",
    "google/gemini-nano-banana-3",
    "google/gemma-4-26b-a4b-it",
    "google/gemma-4-31b-it",
    "mistralai/mistral-medium-3-5",
    "moonshotai/kimi-k2.7-code",
    "moonshotai/kimi-k3.1-pro",
    "qwen/qwen3-coder-next",
    "ricursiveai/ripple-65b-preview",
    "tencent/hy4",
    "xiaomi/mimo-v2.6-flash",
    "xiaomi/mimo-v2.6-pro",
}


def rates(model, **request):
    return price_of(model).at(**{"when": SUNDAY, **request})


@pytest.mark.parametrize(
    ("name", "listed"),
    [
        ("claude-opus-5-6", "claude-opus-5-6"),
        ("anthropic/claude-opus-5.6@reasoning=high", "claude-opus-5-6"),
        ("openrouter/anthropic/claude-opus-5.6:beta", "claude-opus-5-6"),
        ("claude-haiku-4-5-20251001", "claude-haiku-4-5"),
        ("claude-opus-5-6[1m]", "claude-opus-5-6"),
        ("gpt-4o-2024-08-06", "gpt-4o"),
        ("gpt-4o-mini-2024-07-18", "gpt-4o-mini"),
        ("qwen/qwen3.8-max-0902", "qwen3.8-max"),
        ("gemini-3.1-pro-preview", "gemini-3.1-pro"),
        ("Gemini-4-Carbon", "gemini-4-carbon"),
        ("claude-code/sonnet", "claude-sonnet-5-6"),
        ("opus[1m]", "claude-opus-5-6"),
        ("haiku", "claude-haiku-5-5"),
        ("fable", "claude-fable-5-2"),
    ],
)
def test_a_name_finds_the_price_of_its_model(name, listed):
    assert price_of(name) is PRICES[listed]


@pytest.mark.parametrize(
    "name",
    ["", None, "gpt-5.5-pro", "claude-opus-5-9", "grok-4.7-build-fast", "gpt", "gemma"],
)
def test_a_sibling_with_another_name_does_not_get_the_price(name):
    assert price_of(name) is None


def test_every_preset_has_a_price_or_is_known_to_have_none():
    missing = {p["model"] for p in PRESETS.values() if price_of(p["model"]) is None}
    assert missing == WITHOUT_A_PRICE


def test_every_price_says_where_and_when_it_was_read():
    for name, price in PRICES.items():
        if name != "demo":
            assert price.source.startswith("https://"), name
            assert datetime.fromisoformat(price.read_on), name
        cached = price.rates.cached
        assert cached is None or cached <= price.rates.input, name


def test_a_long_request_pays_the_long_rates_for_all_of_it():
    assert rates("gpt-6-sol", prompt=272_000).input == 2
    long = rates("gpt-6-sol", prompt=272_001)
    assert (long.input, long.cached, long.cache_write, long.output) == (4, 0.4, 5, 15)
    assert rates("claude-haiku-5-5", prompt=100_000).output == 0.5
    assert rates("claude-haiku-5-5", prompt=100_001).output == 2.5
    assert rates("grok-4.7", prompt=199_999).input == 2
    assert rates("grok-4.7", prompt=200_000).input == 4


def test_the_fast_tier_costs_twice_and_another_tier_is_unknown():
    assert rates("gpt-6-sol", tier="priority").output == 20
    assert rates("gpt-6-sol", tier="default").output == 10
    assert rates("gpt-6-sol", tier="ultrafast") is None
    # Anthropic's tiers do not change what a token costs.
    assert rates("claude-opus-5-6", tier="standard_only").output == 20


def test_an_announced_price_holds_from_its_day_on():
    before = datetime(2026, 12, 31, 23, 59, tzinfo=timezone.utc)
    after = datetime(2027, 1, 1, tzinfo=timezone.utc)
    assert rates("gemini-3.8-flash", when=before).input == 0.75
    assert rates("gemini-3.8-flash", when=after).input == 1.5


def test_busy_hours_of_a_weekday_cost_twice():
    assert rates("deepseek-v4.1-flash", when=MONDAY).input == 0.3
    assert rates("deepseek-v4.1-flash", when=MONDAY.replace(hour=4)).input == 0.15
    assert rates("deepseek-v4.1-flash", when=SUNDAY).input == 0.15
    # The numbered version has its own price, at every hour.
    numbered = "openrouter/deepseek/deepseek-v4.1-flash-1214"
    assert rates(numbered, when=MONDAY).input == 0.02
