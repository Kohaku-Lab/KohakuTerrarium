"""What Codex OAuth tokens say about themselves: the account and the end."""

import base64
import json
from typing import Any

# OpenAI places the ChatGPT account id under this namespaced OIDC claim.
ID_TOKEN_AUTH_CLAIM = "https://api.openai.com/auth"


def _claims(token: str) -> dict[str, Any]:
    """The payload of a JWT, not verified; empty when ``token`` is not one."""
    try:
        payload_b64 = token.split(".")[1]
        padding = "=" * (-len(payload_b64) % 4)
        payload = json.loads(
            base64.urlsafe_b64decode(payload_b64 + padding).decode("utf-8")
        )
    except Exception:
        return {}
    return payload if isinstance(payload, dict) else {}


def end_of_token(token: str) -> float:
    """When ``token`` says it ends, in epoch seconds; 0 when it does not say."""
    end = _claims(token).get("exp")
    is_number = isinstance(end, (int, float)) and not isinstance(end, bool)
    return float(end) if is_number else 0.0


def account_id_from_id_token(id_token: str) -> str:
    """Extract the ChatGPT account id, returning an empty string if unavailable."""
    auth = _claims(id_token).get(ID_TOKEN_AUTH_CLAIM)
    account_id = auth.get("chatgpt_account_id") if isinstance(auth, dict) else None
    return account_id if isinstance(account_id, str) else ""
