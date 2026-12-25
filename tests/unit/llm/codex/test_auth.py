"""``llm/codex/auth.py``: reading, keeping and renewing the login of Codex.

``test_cli_login.py`` has the login shared with the Codex CLI, ``sign_in/`` getting one.
"""

import asyncio
import json
import time

import httpx
import pytest

from kohakuterrarium.llm.codex import auth
from kohakuterrarium.llm.codex.auth import (
    CodexTokens,
    clear_codex_resolver,
    register_codex_resolver,
    valid_subscription_tokens,
)
from kohakuterrarium.llm.recovery.errors import RetryPolicy, classify_openai_error
from kohakuterrarium.llm.recovery.refusal import refusal_kind
from kohakuterrarium.llm.recovery.service import service_refusal


@pytest.mark.parametrize(
    ("seconds_left", "expired"), [(3600, False), (30, True), (-10, True)]
)
def test_a_token_counts_as_ended_a_minute_early(seconds_left, expired):
    tokens = CodexTokens("a", "r", expires_at=time.time() + seconds_left)
    assert tokens.is_expired() is expired


CLI_LOGIN = {
    "tokens": {
        "access_token": "a",
        "refresh_token": "r",
        "id_token": "i",
        "account_id": "acct",
    },
    "last_refresh": "2026-05-14T00:00:00Z",
}


@pytest.mark.parametrize(
    ("saved", "loaded"),
    [
        (CLI_LOGIN, CodexTokens("a", "r", 1778720400.0, "i", "acct")),
        (
            {**CLI_LOGIN, "last_refresh": "not-a-date"},
            CodexTokens("a", "r", 0.0, "i", "acct"),
        ),
        (
            {"access_token": "a", "refresh_token": "r", "expires_at": 5},
            CodexTokens("a", "r", 5.0),
        ),
        ({"access_token": "", "refresh_token": "r"}, None),
        ("no login", None),
    ],
)
def test_a_file_of_kt_or_of_the_cli_is_read(tmp_path, saved, loaded):
    path = tmp_path / "auth.json"
    path.write_text(json.dumps(saved), encoding="utf-8")
    assert CodexTokens.load(path) == loaded


def test_a_saved_login_is_the_one_that_is_read(tmp_path):
    path = tmp_path / "nested" / "codex-auth.json"
    assert CodexTokens.load(path) is None
    tokens = CodexTokens("acc", "ref", 12345.0, "idt", "acct")
    tokens.save(path)
    assert CodexTokens.load(path) == tokens


@pytest.mark.parametrize("lent", [CodexTokens("remote", "", 9999999999), None])
def test_a_worker_uses_the_login_of_its_host_and_never_its_own(tmp_path, lent):
    CodexTokens("local", "r", 9999999999).save()
    other = tmp_path / "named.json"
    CodexTokens("named", "r", 9999999999).save(other)
    register_codex_resolver(lambda: lent)
    try:
        assert CodexTokens.load() == lent
        assert CodexTokens.load(other).access_token == "named"
    finally:
        clear_codex_resolver()
    assert CodexTokens.load().access_token == "local"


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
