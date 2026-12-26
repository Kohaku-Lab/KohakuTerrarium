"""What the Grok CLI login has used, read from its billing endpoint."""

import asyncio
import json
import math
from datetime import datetime, timezone

import httpx
import pytest

from kohakuterrarium.llm.grok.auth import GROK_CLI_SOURCE, OPENCODE_SOURCE, GrokToken
from kohakuterrarium.llm.profiles import login_consent
from kohakuterrarium.studio.identity.grok import account as grok_account
from tests.helpers.logins.grok_usage_script import (
    install_billing_script,
    install_grok_home,
    patch_cli_version_probe,
    write_cli_auth,
)
from tests.helpers.loop_witness import LoopWitness

LIVE_FIXTURE = {
    "config": {
        "creditUsagePercent": 1.0,
        "prepaidBalance": {"val": 0},
        "onDemandCap": {"val": 0},
        "onDemandUsed": {"val": 0},
        "billingPeriodStart": "2026-09-21T15:08:17.982351+00:00",
        "billingPeriodEnd": "2026-09-28T15:08:17.982351+00:00",
        "currentPeriod": {
            "type": "USAGE_PERIOD_TYPE_WEEKLY",
            "start": "2026-09-21T15:08:17.982351+00:00",
            "end": "2026-09-28T15:08:17.982351+00:00",
        },
        "isUnifiedBillingUser": True,
        "productUsage": [{"product": "GrokBuild", "usagePercent": 1.0}],
    }
}


WEEKLY = {"type": "USAGE_PERIOD_TYPE_WEEKLY"}
LIMIT = {"monthlyLimit": {"val": 100}, "used": {"val": 25}}


def _epoch(when: str) -> float:
    return datetime.fromisoformat(when).replace(tzinfo=timezone.utc).timestamp()


TOKEN = GrokToken(access_token="access-canary", source=GROK_CLI_SOURCE)


@pytest.mark.parametrize(
    "body, window, products, prepaid",
    [
        pytest.param(
            LIVE_FIXTURE,
            ("weekly", 1.0, _epoch("2026-09-28T15:08:17.982351")),
            [("GrokBuild", 1.0)],
            0,
            id="live",
        ),
        pytest.param(
            {"result": LIVE_FIXTURE},
            ("weekly", 1.0, _epoch("2026-09-28T15:08:17.982351")),
            [("GrokBuild", 1.0)],
            0,
            id="wrapped",
        ),
        pytest.param(
            {
                "creditUsagePercent": 12.5,
                "prepaidBalance": {"val": 3.25},
                "currentPeriod": {
                    "type": "USAGE_PERIOD_TYPE_MONTHLY",
                    "end": "2026-10-01T00:00:00Z",
                },
                "productUsage": [
                    {"product": "Grok", "usagePercent": 140},
                    {"product": "No number"},
                    {"product": "Bad", "usagePercent": True},
                    {"product": "Zero", "usagePercent": 0},
                    {"product": "  ", "usagePercent": 1},
                ],
            },
            ("monthly", 12.5, _epoch("2026-10-01T00:00:00")),
            [("Grok", 140.0), ("Zero", 0.0)],
            3.25,
            id="monthly",
        ),
        pytest.param(
            {"config": {**LIMIT, "billingPeriodEnd": "2026-10-01T00:00:00Z"}},
            ("monthly", 25.0, _epoch("2026-10-01T00:00:00")),
            [],
            None,
            id="only a limit and what was used",
        ),
        pytest.param(
            {"creditUsagePercent": 0, **LIMIT},
            ("unknown", 0.0, None),
            [],
            None,
            id="a percentage of zero is one",
        ),
        pytest.param(
            {
                "creditUsagePercent": 4,
                "prepaidBalance": 8,
                "currentPeriod": {
                    "type": "USAGE_PERIOD_TYPE_CUSTOM",
                    "end": "2026-09-28T15:08:17",
                },
            },
            ("unknown", 4.0, _epoch("2026-09-28T15:08:17")),
            [],
            8,
            id="a period nobody knows",
        ),
        pytest.param(
            {
                "creditUsagePercent": 7,
                "prepaidBalance": {"note": "unparsed"},
                "currentPeriod": WEEKLY,
            },
            ("weekly", 7.0, None),
            [],
            None,
            id="a balance that cannot be read",
        ),
    ],
)
def test_what_is_read_of_an_answer(body, window, products, prepaid):
    assert grok_account.parse_billing(body) == {
        "window": dict(zip(("period", "used_percent", "resets_at"), window)),
        "products": [{"name": name, "used_percent": used} for name, used in products],
        "prepaid_balance": prepaid,
    }


@pytest.mark.parametrize(
    "body",
    [
        {"monthlyLimit": {"val": 100}, "used": {"val": "25"}},
        {"monthlyLimit": {"val": 100}, "used": {"val": True}},
        {"monthlyLimit": {"val": 0}, "used": {"val": 0}},
        {"monthlyLimit": {"val": -10}, "used": {"val": 1}},
        {"monthlyLimit": {"val": 100}, "used": {"val": -1}},
        {"monthlyLimit": {"val": 100}},
        {"used": {"val": 25}},
        {"monthlyLimit": {"val": math.inf}, "used": {"val": 1}},
        {"monthlyLimit": {"val": 1e-300}, "used": {"val": 1e300}},
        {
            "creditUsagePercent": None,
            "monthlyLimit": {"val": 100},
            "used": {"val": 25},
        },
        None,
        [],
        "not-json-object",
        {"config": {"prepaidBalance": {"val": 1}}},
        {
            "creditUsagePercent": True,
            "currentPeriod": {"end": "2026-01-01T00:00:00Z"},
        },
        {"creditUsagePercent": None},
        {"creditUsagePercent": "1"},
        {"creditUsagePercent": math.nan},
        {"creditUsagePercent": math.inf},
        {"creditUsagePercent": 1, "currentPeriod": {"end": "not-a-date"}},
        {"creditUsagePercent": 1, "prepaidBalance": {"val": True}},
        {"creditUsagePercent": 1, "prepaidBalance": {"val": None}},
        {"creditUsagePercent": "bad", "currentPeriod": WEEKLY, **LIMIT},
        {"creditUsagePercent": 10**400},
        {"creditUsagePercent": -1},
        {"creditUsagePercent": 1, "prepaidBalance": -0.5},
        {"creditUsagePercent": 1, "prepaidBalance": {"val": -1}},
    ],
)
def test_an_answer_that_makes_no_sense_is_no_data(body):
    assert grok_account.parse_billing(body) is None


LEAK = b"{evil.example access-canary"


@pytest.mark.parametrize(
    "answer, kind",
    [
        (httpx.Response(302, headers={"location": "https://evil.example"}), None),
        (httpx.Response(401, content=LEAK), "auth"),
        (httpx.Response(403, content=LEAK), "auth"),
        (httpx.ReadTimeout("evil.example access-canary"), None),
        (httpx.Response(200, content=LEAK), "no_data"),
        (httpx.Response(200, json={"config": {"prepaidBalance": 1}}), "no_data"),
    ],
)
async def test_a_failure_has_a_kind_and_tells_no_secret(answer, kind):
    asked = []

    def give(request: httpx.Request) -> httpx.Response:
        asked.append(str(request.url))
        if isinstance(answer, Exception):
            raise answer
        return answer

    with pytest.raises(grok_account.GrokBillingError) as failed:
        await grok_account.fetch_billing(TOKEN, transport=httpx.MockTransport(give))
    assert failed.value.kind == (kind or "unavailable")
    assert len(asked) == 1
    assert "canary" not in str(failed.value) and "evil" not in str(failed.value)


async def test_the_login_of_opencode_is_not_sent_to_the_grok_cli(tmp_path, monkeypatch):
    login = {"xai": {"access": "opencode-canary", "expires": 9e15}}
    (tmp_path / "opencode.json").write_text(json.dumps(login), encoding="utf-8")
    home = install_grok_home(tmp_path, monkeypatch, executable=False)
    patch_cli_version_probe(monkeypatch)
    monkeypatch.setenv("OPENCODE_AUTH_FILE", str(tmp_path / "opencode.json"))
    login_consent.allow(login_consent.OPENCODE)
    billing = install_billing_script(monkeypatch)
    assert await grok_account.get_usage() == grok_account.empty_usage(
        "unsupported", credential_source=OPENCODE_SOURCE
    )
    # Beside an ended login of the CLI that nothing renews.
    write_cli_auth(home, "cli-canary", hours=-1)
    assert await grok_account.get_usage() == grok_account.empty_usage(
        "auth_expired", credential_source=GROK_CLI_SOURCE
    )
    assert billing.requests == []


async def test_logins_are_looked_for_beside_the_event_loop(monkeypatch):
    witness = LoopWitness(asyncio.get_running_loop())

    def look():
        witness.observe()
        return []

    monkeypatch.setattr(grok_account.GrokTokens, "load_bootstrap_candidates", look)
    assert (await grok_account.get_usage())["status"] == "not_logged_in"
    assert witness.never_blocked
