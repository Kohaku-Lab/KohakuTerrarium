"""What the Grok CLI login has used, read from its billing endpoint."""

import asyncio
import json
import math
from datetime import datetime, timezone

import httpx
import pytest

from kohakuterrarium.llm.grok import auth as grok_auth
from kohakuterrarium.llm.grok.auth import GROK_CLI_SOURCE, OPENCODE_SOURCE, GrokToken
from kohakuterrarium.llm.profiles import login_consent
from kohakuterrarium.studio.identity.grok import account as grok_account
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


def _token(source=GROK_CLI_SOURCE, access="access-canary", expires_at=9e12):
    headers = (
        {"X-XAI-Token-Auth": "xai-grok-cli", "x-grok-client-version": "1.2.3"}
        if source == GROK_CLI_SOURCE
        else {}
    )
    return GrokToken(
        access_token=access,
        source=source,
        expires_at=expires_at,
        extra_headers=headers,
    )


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


async def test_the_token_goes_to_the_one_endpoint_of_its_owner():
    asked = []

    def answer(request: httpx.Request) -> httpx.Response:
        asked.append(request)
        return httpx.Response(200, json=LIVE_FIXTURE)

    parsed = await grok_account.fetch_billing(
        _token(), transport=httpx.MockTransport(answer)
    )
    [request] = asked
    assert str(request.url) == (
        "https://cli-chat-proxy.grok.com/v1/billing?format=credits"
    )
    sent = {
        "authorization": "Bearer access-canary",
        "x-xai-token-auth": "xai-grok-cli",
        "x-grok-client-version": "1.2.3",
        "accept": "application/json",
    }
    assert {name: request.headers.get(name) for name in sent} == sent
    assert parsed["window"]["period"] == "weekly"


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
        await grok_account.fetch_billing(_token(), transport=httpx.MockTransport(give))
    assert failed.value.kind == (kind or "unavailable")
    assert len(asked) == 1
    assert "canary" not in str(failed.value) and "evil" not in str(failed.value)


class TestGetUsage:
    @pytest.fixture(autouse=True)
    def isolated_credentials(self, tmp_path, monkeypatch):
        login_consent.allow(login_consent.GROK_CLI)
        login_consent.allow(login_consent.OPENCODE)
        monkeypatch.setenv("GROK_HOME", str(tmp_path / "grok"))
        monkeypatch.setenv("OPENCODE_AUTH_FILE", str(tmp_path / "opencode.json"))
        monkeypatch.setattr(grok_auth, "_read_grok_cli_version", lambda: "")

    @pytest.mark.parametrize(
        "found, refresh, fetch, status, source",
        [
            (None, None, None, "not_logged_in", None),
            (OPENCODE_SOURCE, None, None, "unsupported", OPENCODE_SOURCE),
            (GROK_CLI_SOURCE, None, None, "auth_expired", GROK_CLI_SOURCE),
            (
                GROK_CLI_SOURCE,
                RuntimeError("access-canary"),
                None,
                "unavailable",
                GROK_CLI_SOURCE,
            ),
            (
                GROK_CLI_SOURCE,
                grok_auth.GrokAuthError("auth_expired"),
                None,
                "auth_expired",
                GROK_CLI_SOURCE,
            ),
            (GROK_CLI_SOURCE, "token", ("auth", 403), "auth_expired", GROK_CLI_SOURCE),
            (GROK_CLI_SOURCE, "once", ("auth", 401), "auth_expired", GROK_CLI_SOURCE),
            (
                GROK_CLI_SOURCE,
                "token",
                ("unavailable", None),
                "unavailable",
                GROK_CLI_SOURCE,
            ),
            (GROK_CLI_SOURCE, "token", ("no_data", None), "no_data", GROK_CLI_SOURCE),
        ],
    )
    async def test_why_there_is_no_usage(
        self, monkeypatch, found, refresh, fetch, status, source
    ):
        """``fetch`` is the failure of the request; None where none may be sent."""
        fetched = []

        async def ensure_fresh_cli(*, force=False):
            if isinstance(refresh, Exception):
                raise refresh
            return _token() if refresh and not (refresh == "once" and force) else None

        async def fetch_billing(active, **_):
            fetched.append(active.source)
            kind, code = fetch
            raise grok_account.GrokBillingError(kind, status_code=code)

        monkeypatch.setattr(
            grok_account.GrokTokens,
            "load_bootstrap_candidates",
            lambda: [_token(found)] if found else [],
        )
        monkeypatch.setattr(
            grok_account.GrokTokens, "ensure_fresh_cli", ensure_fresh_cli
        )
        monkeypatch.setattr(grok_account, "fetch_billing", fetch_billing)
        result = await grok_account.get_usage()
        assert result == grok_account.empty_usage(status, credential_source=source)
        assert fetched == ([GROK_CLI_SOURCE] if fetch else [])

    async def test_expired_cli_beside_valid_opencode_refreshes_without_sending_opencode(
        self, tmp_path, monkeypatch
    ):
        now = 2_000_000_000.0
        grok_home = tmp_path / "grok"
        grok_home.mkdir()
        (grok_home / "auth.json").write_text(
            json.dumps(
                {
                    "issuer/client": {
                        "key": "cli-expired-canary",
                        "expires_at": datetime.fromtimestamp(now - 60, timezone.utc)
                        .isoformat()
                        .replace("+00:00", "Z"),
                    }
                }
            ),
            encoding="utf-8",
        )
        opencode = tmp_path / "opencode.json"
        opencode.write_text(
            json.dumps(
                {
                    "xai": {
                        "access": "opencode-valid-canary",
                        "expires": int((now + 3600) * 1000),
                    }
                }
            ),
            encoding="utf-8",
        )
        monkeypatch.setenv("GROK_HOME", str(grok_home))
        monkeypatch.setenv("OPENCODE_AUTH_FILE", str(opencode))
        monkeypatch.setattr(grok_auth.time, "time", lambda: now)
        monkeypatch.setattr(grok_auth, "_grok_cli_executable", lambda: "/test/grok")
        monkeypatch.setattr(grok_auth, "_read_grok_cli_version", lambda: "")
        sent = []

        async def refresh(*, force=False):
            assert force is False
            return _token(access="cli-refreshed", expires_at=now + 6 * 3600)

        async def fetch(active, **kwargs):
            sent.append(active.access_token)
            assert active.source == GROK_CLI_SOURCE
            return grok_account.parse_billing(LIVE_FIXTURE)

        monkeypatch.setattr(grok_account.GrokTokens, "ensure_fresh_cli", refresh)
        monkeypatch.setattr(grok_account, "fetch_billing", fetch)

        result = await grok_account.get_usage()

        assert result["status"] == "ok"
        assert result["credential_source"] == GROK_CLI_SOURCE
        assert sent == ["cli-refreshed"]
        dumped = json.dumps(result)
        assert "opencode-valid-canary" not in dumped
        assert "cli-expired-canary" not in dumped

    async def test_401_retries_once_with_forced_new_token(self, monkeypatch):
        stale = _token(access="old-token", expires_at=9e12)
        fresh = _token(access="new-token", expires_at=9e12)
        calls = []
        monkeypatch.setattr(
            grok_account.GrokTokens, "load_bootstrap_candidates", lambda: [stale]
        )

        async def refresh(*, force=False):
            calls.append(("refresh", force))
            return fresh if force else stale

        async def fetch(active, **kwargs):
            calls.append(("fetch", active.access_token))
            if active.access_token == "old-token":
                raise grok_account.GrokBillingError("auth", status_code=401)
            return grok_account.parse_billing(LIVE_FIXTURE)

        monkeypatch.setattr(grok_account.GrokTokens, "ensure_fresh_cli", refresh)
        monkeypatch.setattr(grok_account, "fetch_billing", fetch)

        result = await grok_account.get_usage()
        assert result["status"] == "ok"
        assert calls == [
            ("refresh", False),
            ("fetch", "old-token"),
            ("refresh", True),
            ("fetch", "new-token"),
        ]

    async def test_cli_discovery_load_stays_off_the_event_loop(self, monkeypatch):
        witness = LoopWitness(asyncio.get_running_loop())

        def observed_candidates():
            witness.observe()
            return []

        monkeypatch.setattr(
            grok_account.GrokTokens, "load_bootstrap_candidates", observed_candidates
        )
        result = await grok_account.get_usage()

        assert result["status"] == "not_logged_in"
        assert witness.never_blocked
