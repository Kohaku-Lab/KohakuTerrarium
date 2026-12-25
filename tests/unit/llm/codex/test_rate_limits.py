"""``llm/codex/rate_limits.py``: how much of the subscription is used, from three sources."""

import json

import httpx
import pytest

from kohakuterrarium.llm.codex.rate_limits import (
    CreditsSnapshot,
    RateLimitSnapshot,
    RateLimitWindow,
    UsageSnapshot,
    capture_from_headers,
    capture_rate_limit_headers,
    clear_cache,
    get_cached,
    parse_all_rate_limits,
    parse_promo_message,
    parse_rate_limit_event,
    parse_rate_limit_for_limit,
    set_cached,
    snapshots_from_usage_body,
)


def headers(**values):
    return {f"x-codex-{key.replace('_', '-')}": text for key, text in values.items()}


@pytest.mark.parametrize(
    ("sent", "window"),
    [
        (
            headers(
                primary_used_percent="42.5",
                primary_window_minutes="300",
                primary_reset_at="1700000000",
            ),
            RateLimitWindow(42.5, 300, 1700000000),
        ),
        ({"X-Codex-Primary-Used-Percent": "10.0"}, RateLimitWindow(10.0)),
        (
            headers(primary_used_percent="10", primary_window_minutes="notanint"),
            RateLimitWindow(10.0),
        ),
        (headers(primary_used_percent="0", primary_window_minutes="0"), None),
        (headers(primary_window_minutes="300"), None),
        (headers(primary_used_percent="notnum"), None),
        (headers(primary_used_percent="nan"), None),
        ({}, None),
    ],
)
def test_a_window_told_by_headers(sent, window):
    snapshot = parse_rate_limit_for_limit(sent)
    assert snapshot.limit_id == "codex"
    assert (snapshot.primary, snapshot.secondary) == (window, None)


@pytest.mark.parametrize(
    ("has", "limit", "credits"),
    [
        ("true", "codex", CreditsSnapshot(True, False, "42")),
        ("true", "Codex-Other", None),
        ("maybe", "codex", None),
    ],
)
def test_credits_belong_to_the_plan_and_not_to_another_limit(has, limit, credits):
    sent = headers(
        credits_has_credits=has,
        credits_unlimited="false",
        credits_balance="42",
        limit_name="Pro plan",
    )
    snapshot = parse_rate_limit_for_limit(sent, limit)
    assert snapshot.limit_id == limit.lower().replace("-", "_")
    assert snapshot.credits == credits
    if limit == "codex":
        assert snapshot.limit_name == "Pro plan"


def test_further_limits_are_found_by_the_names_of_the_headers():
    sent = {
        **headers(primary_used_percent="10", empty_primary_used_percent="0"),
        **headers(foo_primary_used_percent="20", foo_primary_window_minutes="60"),
        "X-CODEX-FOO-PRIMARY-USED-PERCENT": "20",
        "codex-bar-primary-used-percent": "30",
    }
    assert [s.limit_id for s in parse_all_rate_limits(sent)] == ["codex", "codex_foo"]
    assert [s.limit_id for s in parse_all_rate_limits({})] == ["codex"]


def test_a_message_beside_the_limits():
    assert parse_promo_message(headers(promo_message="   ")) is None
    assert parse_promo_message({}) is None
    usage = capture_from_headers(
        headers(primary_used_percent="20", promo_message="Upgrade!")
    )
    assert usage.promo_message == "Upgrade!"
    assert usage.snapshots[0].primary.used_percent == 20.0


def test_an_event_of_the_answer():
    event = {
        "type": "codex.rate_limits",
        "plan_type": "pro",
        "metered_limit_name": "codex",
        "rate_limits": {
            "primary": {
                "used_percent": 12.5,
                "window_minutes": 300,
                "reset_at": 1700000000,
            },
            "secondary": {"used_percent": 80.0, "window_minutes": 1440},
        },
        "credits": {"has_credits": True, "unlimited": False, "balance": 7},
    }
    snapshot = parse_rate_limit_event(json.dumps(event))
    assert snapshot.plan_type == "pro"
    assert snapshot.primary == RateLimitWindow(12.5, 300, 1700000000)
    assert snapshot.secondary == RateLimitWindow(80.0, 1440, None)
    assert snapshot.credits == CreditsSnapshot(True, False, "7")
    event["rate_limits"] = {"primary": {"used_percent": "bad"}}
    assert parse_rate_limit_event(json.dumps(event)).primary is None
    for other in ('{"type": "other"}', "{not json", "[1, 2]"):
        assert parse_rate_limit_event(other) is None


def used(percent, seconds=300, **more):
    return {"used_percent": percent, "limit_window_seconds": seconds, **more}


def test_the_page_of_the_whole_use():
    body = {
        "plan_type": "pro",
        "rate_limit": {
            "primary_window": used(0, reset_at=123),
            "secondary_window": used(84, 3600),
        },
        "credits": {"has_credits": True, "unlimited": False, "balance": "9.99"},
        "rate_limit_reached_type": {"type": "workspace_member_credits_depleted"},
        "additional_rate_limits": [
            {
                "limit_name": "Codex Other",
                "metered_feature": "codex_other",
                "rate_limit": {"primary_window": used(70, 900, reset_at=789)},
            },
            {
                "limit_name": "codex",
                "metered_feature": "codex",
                "rate_limit": {"primary_window": used(5)},
            },
        ],
    }
    assert snapshots_from_usage_body(body) == [
        RateLimitSnapshot(
            limit_id="codex",
            plan_type="pro",
            primary=RateLimitWindow(0.0, 5, 123),
            secondary=RateLimitWindow(84.0, 60, None),
            credits=CreditsSnapshot(True, False, "9.99"),
            rate_limit_reached_type="workspace_member_credits_depleted",
        ),
        RateLimitSnapshot(
            limit_id="codex_other",
            limit_name="Codex Other",
            plan_type="pro",
            primary=RateLimitWindow(70.0, 15, 789),
        ),
    ]


def test_a_page_that_says_little_or_something_unknown():
    body = {"plan_type": "plus", "rate_limit_reached_type": {"type": "bogus"}}
    assert snapshots_from_usage_body(body) == [
        RateLimitSnapshot(limit_id="codex", plan_type="plus")
    ]
    assert snapshots_from_usage_body([]) == []


async def test_the_last_useful_numbers_are_kept():
    clear_cache()
    try:
        await capture_rate_limit_headers(
            httpx.Response(200, headers=headers(primary_used_percent="25"))
        )
        kept = get_cached()
        assert kept.snapshots[0].primary.used_percent == 25.0
        await capture_rate_limit_headers(object())
        set_cached(UsageSnapshot(snapshots=[RateLimitSnapshot()]))
        assert get_cached() is kept
        told = UsageSnapshot(promo_message="hi")
        set_cached(told, now=999.0)
        assert get_cached() is told and told.captured_at == 999.0
    finally:
        clear_cache()
    assert get_cached() is None


def test_the_numbers_as_the_page_gets_them():
    snapshot = RateLimitSnapshot(
        limit_id="codex",
        primary=RateLimitWindow(10.0, 60, 123),
        credits=CreditsSnapshot(True, False, "5"),
    )
    shown = snapshot.to_dict()
    window = {"used_percent": 10.0, "window_minutes": 60, "resets_at": 123}
    assert (shown["primary"], shown["secondary"]) == (window, None)
    assert shown["credits"] == {
        "has_credits": True,
        "unlimited": False,
        "balance": "5",
    }
