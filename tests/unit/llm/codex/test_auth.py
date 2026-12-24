"""Unit tests for the deterministic helpers in ``llm/codex/auth.py``.

Behavior-first: assert the token expiry math, the on-disk save/load
round-trip for BOTH supported shapes (our flat shape + the Codex CLI
nested shape) and the worker's resolver. ``sign_in/`` tests getting a login.
"""

import asyncio
import json
import time

import httpx
import pytest

from kohakuterrarium.llm.codex import auth
from kohakuterrarium.llm.codex.auth import CodexTokens, valid_subscription_tokens
from kohakuterrarium.llm.recovery.errors import RetryPolicy, classify_openai_error
from kohakuterrarium.llm.recovery.refusal import refusal_kind
from kohakuterrarium.llm.recovery.service import service_refusal


class TestCodexTokensExpiry:
    def test_token_in_the_future_is_not_expired(self):
        tokens = CodexTokens(
            access_token="a", refresh_token="r", expires_at=time.time() + 3600
        )
        assert tokens.is_expired() is False

    def test_token_in_the_past_is_expired(self):
        tokens = CodexTokens(
            access_token="a", refresh_token="r", expires_at=time.time() - 10
        )
        assert tokens.is_expired() is True

    def test_sixty_second_safety_buffer_applied(self):
        # expires in 30s — within the 60s buffer, so treated as expired
        tokens = CodexTokens(
            access_token="a", refresh_token="r", expires_at=time.time() + 30
        )
        assert tokens.is_expired() is True


class TestCodexTokensPersistence:
    def test_save_then_load_round_trip(self, tmp_path):
        path = tmp_path / "codex-auth.json"
        original = CodexTokens(
            access_token="acc",
            refresh_token="ref",
            expires_at=12345.0,
            id_token="idt",
            account_id="acct",
        )
        original.save(path)
        loaded = CodexTokens.load(path)
        assert loaded == original

    def test_load_missing_file_returns_none(self, tmp_path):
        assert CodexTokens.load(tmp_path / "nope.json") is None

    def test_load_codex_cli_nested_shape(self, tmp_path):
        path = tmp_path / "auth.json"
        path.write_text(
            json.dumps(
                {
                    "tokens": {
                        "access_token": "cli-acc",
                        "refresh_token": "cli-ref",
                        "id_token": "cli-id",
                        "account_id": "cli-acct",
                    },
                    "last_refresh": "2026-05-14T00:00:00+00:00",
                }
            )
        )
        loaded = CodexTokens.load(path)
        assert loaded.access_token == "cli-acc"
        assert loaded.account_id == "cli-acct"
        # last_refresh + ~1h window → a positive expires_at
        assert loaded.expires_at > 0

    def test_load_nested_shape_with_bad_last_refresh_zeroes_expiry(self, tmp_path):
        path = tmp_path / "auth.json"
        path.write_text(
            json.dumps({"tokens": {"access_token": "a"}, "last_refresh": "not-a-date"})
        )
        loaded = CodexTokens.load(path)
        assert loaded.expires_at == 0.0

    def test_load_skips_token_file_with_empty_access_token(self, tmp_path):
        path = tmp_path / "auth.json"
        path.write_text(json.dumps({"access_token": "", "refresh_token": "r"}))
        # no usable access token → load returns None
        assert CodexTokens.load(path) is None

    def test_save_creates_parent_directory(self, tmp_path):
        path = tmp_path / "nested" / "dir" / "codex-auth.json"
        CodexTokens(access_token="a", refresh_token="r").save(path)
        assert path.exists()


# ── codex resolver hook (worker mode) ───────────────────────────────


class TestCodexResolverHook:
    def test_resolver_overrides_local_file(self, tmp_path, monkeypatch):
        from kohakuterrarium.llm.codex.auth import (
            CodexTokens,
            clear_codex_resolver,
            register_codex_resolver,
        )

        # Plant a local file the resolver should HIDE.
        monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
        CodexTokens(
            access_token="local-at",
            refresh_token="local-rt",
            expires_at=9999999999,
            id_token="",
            account_id="",
        ).save()

        try:
            register_codex_resolver(
                lambda: CodexTokens(
                    access_token="remote-at",
                    refresh_token="remote-rt",
                    expires_at=9999999999,
                    id_token="",
                    account_id="",
                )
            )
            out = CodexTokens.load()
            assert out is not None
            assert (
                out.access_token == "remote-at"
            ), "resolver result must override the local file in worker mode"
        finally:
            clear_codex_resolver()

    def test_resolver_miss_returns_none_not_local(self, tmp_path, monkeypatch):
        # Worker-mode miss: the resolver returns None; load() must NOT
        # silently fall back to the worker-local file (host-canonical
        # by design — same rule as the api-key resolver).
        from kohakuterrarium.llm.codex.auth import (
            CodexTokens,
            clear_codex_resolver,
            register_codex_resolver,
        )

        monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
        CodexTokens(
            access_token="local-at",
            refresh_token="local-rt",
            expires_at=9999999999,
            id_token="",
            account_id="",
        ).save()
        try:
            register_codex_resolver(lambda: None)
            assert CodexTokens.load() is None
        finally:
            clear_codex_resolver()

    def test_explicit_path_skips_resolver(self, tmp_path, monkeypatch):
        # When caller passes an explicit path, the resolver is bypassed
        # (used by ``kt login codex`` to write/read a specific file).
        from kohakuterrarium.llm.codex.auth import (
            CodexTokens,
            clear_codex_resolver,
            register_codex_resolver,
        )

        target = tmp_path / "explicit.json"
        CodexTokens(
            access_token="from-explicit",
            refresh_token="",
            expires_at=9999999999,
            id_token="",
            account_id="",
        ).save(target)
        try:
            register_codex_resolver(
                lambda: CodexTokens(
                    access_token="from-resolver",
                    refresh_token="",
                    expires_at=9999999999,
                    id_token="",
                    account_id="",
                )
            )
            out = CodexTokens.load(target)
            assert out is not None
            assert out.access_token == "from-explicit"
        finally:
            clear_codex_resolver()


@pytest.mark.parametrize("taken", [False, True], ids=["by us", "by another process"])
async def test_an_ended_login_is_renewed_once_for_everyone_who_waits(
    taken, monkeypatch
):
    """A refresh token works once: the second use would end the login."""
    CodexTokens("ended", "one-time", expires_at=1).save()
    fresh = CodexTokens("fresh", "next", expires_at=time.time() + 3600)
    spent = []

    async def renew(tokens):
        spent.append(tokens.refresh_token)
        await asyncio.sleep(0)
        fresh.save()
        if taken:
            request = httpx.Request("POST", "http://login.test")
            raise httpx.HTTPStatusError(
                "used", request=request, response=httpx.Response(400, request=request)
            )
        return fresh

    monkeypatch.setattr(auth, "_refresh_lock", asyncio.Lock())
    monkeypatch.setattr(auth, "refresh_tokens", renew)
    logins = await asyncio.gather(*(valid_subscription_tokens() for _ in range(3)))
    assert [login.access_token for login in logins] == ["fresh"] * 3
    assert spent == ["one-time"]


@pytest.mark.parametrize(
    ("answer", "kind", "retried"),
    [
        (400, "expired", False),
        (401, "expired", False),
        (403, "sign_in", False),
        (429, "away", True),
        (503, "away", True),
        (httpx.ConnectError("no route"), "away", True),
        (httpx.ReadTimeout(""), "away", True),
    ],
)
def test_only_a_refused_renewal_asks_to_sign_in_again(answer, kind, retried):
    error = answer
    if isinstance(answer, int):
        request = httpx.Request("POST", "https://auth.openai.com/oauth/token")
        with pytest.raises(httpx.HTTPStatusError) as failed:
            httpx.Response(answer, request=request).raise_for_status()
        error = failed.value
    fault = auth.renewal_fault(error)
    assert refusal_kind(fault, signed_in=True) == kind
    # A search or an image tool that meets it says the same.
    met = service_refusal(fault, "ChatGPT", "codex", signed_in=True)
    assert met.kind == {"sign_in": "no_sign_in"}.get(kind, kind)
    assert (classify_openai_error(fault) in RetryPolicy().retry_classes) is retried
    assert "developer.mozilla.org" not in str(fault)
