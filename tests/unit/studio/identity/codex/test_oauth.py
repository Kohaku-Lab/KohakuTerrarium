"""Signing in to ChatGPT from a terminal, and the usage shown for the account."""

import time

import pytest

from kohakuterrarium.llm.codex.auth import CodexTokens
from kohakuterrarium.llm.codex.rate_limits import UsageSnapshot
from kohakuterrarium.llm.sign_in.failure import SignInFailed
from kohakuterrarium.studio.identity.codex import oauth as mod
from kohakuterrarium.studio.identity.codex.oauth import (
    get_usage_async,
    run_login_blocking,
)


def _tokens(access: str, *, left: float = 3600) -> CodexTokens:
    return CodexTokens(
        access_token=access, refresh_token="r", expires_at=time.time() + left
    )


class TestRunLoginBlocking:
    @pytest.fixture(autouse=True)
    def signed_out(self, monkeypatch):
        monkeypatch.setattr(mod.CodexTokens, "load", staticmethod(lambda: None))

    def _run(self, monkeypatch, login, way=""):
        monkeypatch.setattr(mod, "oauth_login", login)
        return run_login_blocking(way)

    def test_the_browser_way_prints_the_page_and_the_other_way(
        self, monkeypatch, capsys
    ):
        async def login(*, way, on_browser_url, on_device_code):
            on_browser_url("https://auth.example/authorize?x=1")

        assert self._run(monkeypatch, login) == 0
        out = capsys.readouterr().out
        assert "\nhttps://auth.example/authorize?x=1\n" in out
        assert "kt login codex --device-auth" in out
        assert "Signed in." in out

    def test_the_code_way_prints_the_code_alone(self, monkeypatch, capsys):
        async def login(*, way, on_browser_url, on_device_code):
            assert way == "code"
            on_device_code("https://auth.example/device", "ABCD-1234", 900)

        assert self._run(monkeypatch, login, "code") == 0
        out = capsys.readouterr().out
        assert "https://auth.example/device" in out
        assert "ABCD-1234  (valid for 15 minutes)" in out
        assert "browser" not in out
        assert "another person gave you this code, cancel" in out

    def test_a_failure_is_said_and_is_no_success(self, monkeypatch, capsys):
        async def login(**_):
            raise SignInFailed("denied", service="ChatGPT")

        assert self._run(monkeypatch, login) == 1
        out = capsys.readouterr().out
        assert out == "Not signed in: ChatGPT did not allow it.\n"


def _account(monkeypatch, tokens, *, fetch=None, cached=None):
    """An account whose service answers with ``fetch``, an error or a usage."""

    async def fetch_usage(asked_with):
        if isinstance(fetch, Exception):
            raise fetch
        return {"snapshots": [{"with": asked_with.access_token}], "available_count": 2}

    async def list_reset_credits(asked_with, *, fallback_count=None):
        return {"available_count": fallback_count, "credits": []}

    monkeypatch.setattr(mod.CodexTokens, "load", staticmethod(lambda: tokens))
    monkeypatch.setattr(mod, "fetch_usage", fetch_usage)
    monkeypatch.setattr(mod, "list_reset_credits", list_reset_credits)
    monkeypatch.setattr(mod, "_get_cached_usage", lambda: cached)


CACHED = UsageSnapshot(snapshots=[], promo_message="promo", captured_at=100)


@pytest.mark.parametrize(
    "tokens, fetch, cached, expected",
    [
        (None, None, None, ("not_logged_in", "live")),
        ("live", None, None, ("ok", "live")),
        ("live", RuntimeError("down"), CACHED, ("ok", "cache")),
        ("live", RuntimeError("down"), None, ("no_data_yet", "cache")),
    ],
)
async def test_where_the_usage_comes_from(monkeypatch, tokens, fetch, cached, expected):
    _account(monkeypatch, tokens and _tokens(tokens), fetch=fetch, cached=cached)
    out = await get_usage_async()
    assert (out["status"], out["source"]) == expected


async def test_an_expired_login_is_renewed_before_it_is_used(monkeypatch):
    async def renewed(old):
        return _tokens(f"{old.access_token}-renewed")

    _account(monkeypatch, _tokens("old", left=-60), cached=CACHED)
    monkeypatch.setattr(mod, "refresh_tokens", renewed)
    out = await get_usage_async()
    assert out["snapshots"] == [{"with": "old-renewed"}]
    assert out["promo_message"] == "promo"


async def test_a_credit_is_used_with_a_key_that_a_second_try_can_repeat(monkeypatch):
    used = []

    async def consume(tokens, key, credit_id=None):
        used.append((key, credit_id))
        return "reset"

    monkeypatch.setattr(mod, "consume_reset_credit", consume)
    _account(monkeypatch, None)
    with pytest.raises(PermissionError):
        await mod.consume_reset_credit_async()
    _account(monkeypatch, _tokens("live"))
    key = (await mod.consume_reset_credit_async())["idempotency_key"]
    again = await mod.consume_reset_credit_async(idempotency_key=key, credit_id="c9")
    assert key and again == {"outcome": "reset", "idempotency_key": key}
    assert used == [(key, None), (key, "c9")]
