"""The logins of the programs on this computer, for the chat and the media client."""

from types import SimpleNamespace

import pytest

from kohakuterrarium.llm.grok.auth import GrokToken, GrokTokens


@pytest.fixture
def logins(monkeypatch):
    """``found`` are the logins in order; the CLI gets ``renewed`` when forced to."""
    made = SimpleNamespace(found=[], renewed=None, forced=0)

    async def renew(*, force=False):
        if not force:
            return None
        made.forced += 1
        if made.renewed is not None:
            made.found[0] = made.renewed
        return made.renewed

    monkeypatch.setattr(GrokTokens, "load_candidates", lambda: list(made.found))
    monkeypatch.setattr(GrokTokens, "load_bootstrap_candidates", lambda: made.found)
    monkeypatch.setattr(GrokTokens, "ensure_fresh_cli", renew)
    return made


CLI = GrokToken(
    access_token="of-cli",
    source="grok-cli",
    base_url="https://cli-chat-proxy.grok.com/v1",
    extra_headers={
        "X-XAI-Token-Auth": "xai-grok-cli",
        "x-authenticateresponse": "authenticate-response",
        "x-grok-client-identifier": "grok-shell",
        "x-grok-client-mode": "interactive",
        "x-grok-client-version": "1.0.5",
    },
)
RENEWED = GrokToken(access_token="renewed", source="grok-cli")
OPENCODE = GrokToken(access_token="of-opencode", source="opencode")
