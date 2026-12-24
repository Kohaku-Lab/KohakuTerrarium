"""What KT asks ChatGPT about the usage of an account, and what it makes of the answer."""

import base64
import json

import httpx
import pytest

from kohakuterrarium.llm.codex.auth import CodexTokens
from kohakuterrarium.studio.identity.codex.account import (
    CONSUME_URL,
    RESET_CREDITS_URL,
    USAGE_URL,
    consume_reset_credit,
    fetch_usage,
    list_reset_credits,
)

_CLAIM = {"https://api.openai.com/auth": {"chatgpt_account_id": "acct-derived"}}
ID_TOKEN = f"h.{base64.urlsafe_b64encode(json.dumps(_CLAIM).encode()).decode()}.s"


def _tokens(account_id="acct-777", id_token=ID_TOKEN) -> CodexTokens:
    return CodexTokens(
        access_token="access-XYZ",
        refresh_token="refresh-1",
        expires_at=9999999999,
        id_token=id_token,
        account_id=account_id,
    )


class _Server:
    """Answers one address and keeps what was asked."""

    def __init__(self, url: str, body: dict, status: int = 200):
        self.url, self.body, self.status = url, body, status
        self.asked: list[httpx.Request] = []

    @property
    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self._answer)

    def _answer(self, request: httpx.Request) -> httpx.Response:
        self.asked.append(request)
        found = str(request.url) == self.url
        return httpx.Response(self.status if found else 404, json=self.body)


@pytest.mark.parametrize(
    "account_id, id_token, sent",
    [
        ("acct-777", ID_TOKEN, "acct-777"),
        ("", ID_TOKEN, "acct-derived"),
        ("", "", None),
    ],
)
async def test_the_usage_is_asked_for_with_the_access_token(account_id, id_token, sent):
    window = {"used_percent": 25, "limit_window_seconds": 300, "reset_at": 111}
    server = _Server(
        USAGE_URL,
        {
            "plan_type": "pro",
            "rate_limit": {"primary_window": window},
            "rate_limit_reset_credits": {"available_count": 3},
        },
    )
    out = await fetch_usage(_tokens(account_id, id_token), transport=server.transport)
    [asked] = server.asked
    assert asked.method == "GET"
    assert asked.headers["Authorization"] == "Bearer access-XYZ"
    assert asked.headers.get("ChatGPT-Account-Id") == sent
    assert asked.headers["User-Agent"].startswith("codex_cli_rs/")
    assert out["available_count"] == 3
    assert out["snapshots"][0]["primary"]["used_percent"] == 25.0


async def test_a_refused_usage_read_is_an_error():
    server = _Server(USAGE_URL, {"detail": "nope"}, 401)
    with pytest.raises(httpx.HTTPStatusError):
        await fetch_usage(_tokens(), transport=server.transport)


async def test_the_credits_or_at_least_their_number():
    credit = {
        "id": "credit-1",
        "reset_type": "codex_rate_limits",
        "status": "available",
        "granted_at": "2026-06-17T00:00:00Z",
        "expires_at": "2026-07-17T00:00:00Z",
        "title": "Full reset",
        "description": "Ready",
    }
    body = {"available_count": 2, "credits": [credit, {"id": "", "reset_type": "x"}]}
    server = _Server(RESET_CREDITS_URL, body)
    out = await list_reset_credits(_tokens(), transport=server.transport)
    assert out == {"available_count": 2, "credits": [credit]}
    server.status = 500
    out = await list_reset_credits(
        _tokens(), fallback_count=5, transport=server.transport
    )
    assert out == {"available_count": 5, "credits": []}


@pytest.mark.parametrize(
    "code, outcome",
    [
        ("reset", "reset"),
        ("nothing_to_reset", "nothingToReset"),
        ("no_credit", "noCredit"),
        ("already_redeemed", "alreadyRedeemed"),
        ("alreadyRedeemed", "alreadyRedeemed"),
    ],
)
async def test_what_became_of_a_credit(code, outcome):
    server = _Server(CONSUME_URL, {"code": code})
    result = await consume_reset_credit(_tokens(), "r-1", transport=server.transport)
    assert result == outcome


@pytest.mark.parametrize("chosen", [{}, {"credit_id": "credit-1"}])
async def test_a_credit_is_used_with_the_key_of_the_request(chosen):
    server = _Server(CONSUME_URL, {"code": "reset"})
    await consume_reset_credit(_tokens(), "r-1", transport=server.transport, **chosen)
    [asked] = server.asked
    assert asked.method == "POST"
    assert json.loads(asked.content) == {"redeem_request_id": "r-1", **chosen}


@pytest.mark.parametrize("key, chosen", [("", {}), ("r-1", {"credit_id": ""})])
async def test_a_request_that_could_use_a_wrong_credit_is_not_sent(key, chosen):
    server = _Server(CONSUME_URL, {"code": "reset"})
    with pytest.raises(ValueError):
        await consume_reset_credit(_tokens(), key, transport=server.transport, **chosen)
    assert server.asked == []


async def test_an_answer_without_an_outcome_is_no_success():
    server = _Server(CONSUME_URL, {"nope": 1})
    with pytest.raises(RuntimeError):
        await consume_reset_credit(_tokens(), "r-1", transport=server.transport)
