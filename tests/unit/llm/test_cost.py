"""What tokens cost: a call, a record without a cost, and sums of both."""

from types import SimpleNamespace

import pytest

from kohakuterrarium.bootstrap.llm import create_llm_from_profile_name
from kohakuterrarium.llm.cost import (
    add_cost,
    call_cost,
    cost_fields,
    estimated_cost,
    media_cost,
    no_cost,
)
from kohakuterrarium.llm.media.made import MediaMade
from kohakuterrarium.llm.profiles.api_keys import save_api_key
from kohakuterrarium.llm.profiles.backends import is_subscription, save_yaml_store
from kohakuterrarium.modules.subagent.config import SubAgentConfig
from kohakuterrarium.modules.subagent.model_resolve import resolve_subagent_llm


def llm(provider="anthropic", model="claude-opus-5-6", **more):
    return SimpleNamespace(provider_name=provider, model=model, **more)


USAGE = {
    "prompt_tokens": 1_000_000,
    "cached_tokens": 600_000,
    "cache_creation_input_tokens": 100_000,
    "completion_tokens": 100_000,
    "total_tokens": 1_100_000,
}


def test_each_kind_of_token_has_its_rate():
    # 300k * 4 + 600k * 0.2 + 100k * 5 + 100k * 20
    cost = call_cost(llm(), USAGE)
    assert cost["cost_usd"] == pytest.approx(1.2 + 0.12 + 0.5 + 2)
    assert (cost["covered_usd"], cost["covered_tokens"], cost["unpriced_tokens"]) == (
        0,
        0,
        0,
    )


def test_what_a_model_hears_has_a_price_of_its_own():
    flash = llm("openrouter", "google/gemini-3-flash")
    text = {"prompt_tokens": 1_000_000, "completion_tokens": 0}
    more = {**text, "audio_tokens": 400_000}
    dollars = [call_cost(flash, one)["cost_usd"] for one in (text, more)]
    assert dollars == pytest.approx([0.5, 0.6 * 0.5 + 0.4 * 1])
    everywhere = call_cost(llm(), {**USAGE, "audio_tokens": 100_000})
    assert everywhere["cost_usd"] == call_cost(llm(), USAGE)["cost_usd"]


GPT = "openai/gpt-6.2-sol"


@pytest.mark.parametrize(
    ("model", "extra", "dearer"),
    [
        ("claude-opus-5-6", {"prompt_cache_ttl": "1h"}, 8 - 5),
        ("claude-opus-5-6", {"cache_control": {"ttl": "1h"}}, 8 - 5),
        ("claude-opus-5-6", {"prompt_cache_ttl": "5m"}, 0),
        # Over 272,000 tokens of input GPT costs twice.
        (GPT, {"prompt_cache_options": {"ttl": "12h"}}, 2 * (5 - 2.5)),
        (GPT, {"prompt_cache_options": {"ttl": "30m"}}, 0),
        (GPT, {"prompt_cache_ttl": "1h"}, 0),
        # One price for writing, whatever is asked for.
        ("qwen/qwen4-max", {"cache_control": {"ttl": "1h"}}, 0),
    ],
)
def test_a_cache_that_lasts_longer_costs_more_to_write(model, extra, dearer):
    usual, longer = llm(model=model), llm(model=model, extra_body=extra)
    more = call_cost(longer, USAGE)["cost_usd"] - call_cost(usual, USAGE)["cost_usd"]
    assert more == pytest.approx(0.1 * dearer)


def test_more_cached_than_asked_is_not_paid_twice():
    cost = call_cost(llm(), {"prompt_tokens": 100, "cached_tokens": 999})
    assert cost["cost_usd"] == pytest.approx(100 * 0.2 / 1e6)


DRAWN = {
    "input_tokens": 1_000_000,
    "input_tokens_details": {"text_tokens": 400_000, "image_tokens": 600_000},
    "output_tokens": 100_000,
}


@pytest.mark.parametrize(
    ("made", "dollars"),
    [
        # 400k * 5 + 600k * 8 + 100k * 30
        (MediaMade("gpt-image-2", pictures=1, usage=DRAWN), 2 + 4.8 + 3),
        (MediaMade("gpt-image-2", pictures=1), None),
        (MediaMade("grok-imagine-image-2.0", pictures=3), 0.12),
        (MediaMade("grok-imagine-video", videos=1, seconds=6), 0.3),
        (MediaMade("grok-imagine-video", videos=1), None),
        (
            MediaMade(
                "grok-imagine-video", 0, 1, 6, usage={"cost_in_usd_ticks": 10**9}
            ),
            0.1,
        ),
        (MediaMade("grok-imagine-video", 0, 1, 6, usage={"cost_in_usd_ticks": 0}), 0.3),
        (MediaMade("a-new-painter", pictures=2, usage=DRAWN), None),
    ],
)
def test_pictures_and_videos_cost_by_their_own_measure(made, dollars):
    count = made.pictures + made.videos
    cost = media_cost(made, "openai")
    assert cost["cost_usd"] == pytest.approx(dollars or 0)
    assert cost["unpriced_media"] == (count if dollars is None else 0)
    assert cost["covered_media"] == cost["covered_usd"] == 0
    covered = media_cost(made, "codex")
    assert covered["covered_usd"] == covered["cost_usd"] == cost["cost_usd"]
    assert covered["covered_media"] == count


def test_a_subscription_pays_and_the_api_price_stays_known():
    cost = call_cost(llm("codex", "gpt-6-sol"), {"completion_tokens": 100_000})
    assert cost == {
        **no_cost(),
        "cost_usd": 1,
        "covered_usd": 1,
        "covered_tokens": 100_000,
    }


@pytest.mark.parametrize("provider", ["kimi-code", "somewhere"])
def test_a_model_without_a_price_counts_its_tokens(provider):
    usage = {"prompt_tokens": 90, "completion_tokens": 10}
    cost = call_cost(llm(provider, "kimi-for-coding"), usage)
    assert cost["unpriced_tokens"] == 100 and cost["cost_usd"] == 0
    assert cost["covered_tokens"] == (100 if provider == "kimi-code" else 0)


def test_the_speed_of_a_request_is_part_of_its_price():
    usage = {"completion_tokens": 100_000}
    fast = llm("openai", "gpt-6-sol", extra_body={"service_tier": "priority"})
    assert call_cost(fast, usage)["cost_usd"] == 2
    ultrafast = llm("codex", "gpt-6-sol", service_tier="ultrafast")
    assert call_cost(ultrafast, usage)["unpriced_tokens"] == 100_000


def test_dollars_the_provider_reports_win_over_the_table():
    usage = {"prompt_tokens": 1000, "completion_tokens": 10, "cost_usd": 0.007}
    for model in ("anthropic/claude-opus-5.6", "tencent/hy4"):
        cost = call_cost(llm("openrouter", model), usage)
        assert (cost["cost_usd"], cost["unpriced_tokens"]) == (0.007, 0)


def test_a_record_is_estimated_at_the_plain_rates():
    # Many requests together are no long request.
    usage = {"prompt_tokens": 1_000_000}
    assert estimated_cost("openai/gpt-6-sol", usage)["cost_usd"] == 2
    codex = estimated_cost("codex/gpt-6-sol@reasoning=high", usage)
    assert codex["covered_usd"] == 2


def test_costs_add_up_and_a_record_without_one_adds_nothing():
    total = no_cost()
    add_cost(total, {"cost_usd": 0.5, "covered_usd": 0.2})
    add_cost(total, {"prompt_tokens": 10})
    add_cost(total, {"cost_usd": 0.25, "unpriced_tokens": 7})
    assert total == {
        **no_cost(),
        "cost_usd": 0.75,
        "covered_usd": 0.2,
        "unpriced_tokens": 7,
    }
    assert cost_fields({"cost_usd": None, "prompt_tokens": 3}) == {}


def test_the_record_of_a_provider_says_who_pays():
    save_yaml_store(
        {
            "backends": {
                "my-plan": {"backend_type": "openai", "subscription": True},
                "my-codex": {"backend_type": "codex", "provider_name": "codex"},
                "my-gateway": {"backend_type": "codex", "base_url": "http://x/v1"},
                "grok-subscription": {
                    "backend_type": "grok-subscription",
                    "subscription": False,
                },
            }
        }
    )
    paid = ("my-plan", "my-codex", "codex")
    assert [is_subscription(name) for name in paid] == [True] * 3
    for name in ("my-gateway", "grok-subscription", "anthropic", ""):
        assert not is_subscription(name), name


@pytest.mark.real_llm_provider
@pytest.mark.parametrize("own", [True, False])
def test_a_raw_model_of_a_sub_agent_is_paid_like_its_parent(own):
    """An endpoint of one's own that acts like Codex is no subscription."""
    if own:
        entry = {
            "backend_type": "codex",
            "base_url": "http://127.0.0.1:9/v1",
            "provider_name": "codex",
        }
        preset = {"mine": {"big": {"model": "gpt-6-sol"}}}
        save_yaml_store({"backends": {"mine": entry}, "presets": preset})
        save_api_key("mine", "k")
    parent = create_llm_from_profile_name("mine/big" if own else "codex/gpt-6-sol")
    config = SubAgentConfig(name="look", model="gpt-6-raw")
    child = resolve_subagent_llm(parent, config)
    assert child.model == "gpt-6-raw"
    for model in (parent, child):
        cost = call_cost(model, {"completion_tokens": 100})
        assert cost["covered_tokens"] == (0 if own else 100)
