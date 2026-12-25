"""``llm/codex/claims.py``: which account an identity token belongs to."""

import base64
import json

import pytest

from kohakuterrarium.llm.codex.claims import account_id_from_id_token


def _token(claims):
    body = base64.urlsafe_b64encode(json.dumps(claims).encode()).rstrip(b"=")
    return f"header.{body.decode()}.signature"


AUTH = "https://api.openai.com/auth"


@pytest.mark.parametrize(
    ("token", "account"),
    [
        (_token({AUTH: {"chatgpt_account_id": "acct-123"}}), "acct-123"),
        (_token({AUTH: {"chatgpt_account_id": 12345}}), ""),
        (_token({"email": "user@example.test"}), ""),
        ("header.!!!not-base64!!!.sig", ""),
        ("not-a-jwt", ""),
        ("", ""),
    ],
)
def test_the_account_is_read_from_the_token_or_unknown(token, account):
    assert account_id_from_id_token(token) == account
