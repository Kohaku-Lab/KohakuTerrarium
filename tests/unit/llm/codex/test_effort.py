"""Unit tests for ``llm.codex.effort``: client modes are not wire efforts."""

import pytest

from kohakuterrarium.llm.codex.effort import CODEX_CLIENT_MODES, wire_effort
from kohakuterrarium.llm.codex.provider import CodexOAuthProvider


@pytest.mark.parametrize(
    "configured,sent",
    [("ultra", "max"), ("persistent", ""), ("high", "high"), ("none", "none")],
)
def test_wire_effort_replaces_client_modes_only(configured, sent):
    assert wire_effort(configured) == sent
    assert (configured in CODEX_CLIENT_MODES) == (configured != sent)


@pytest.mark.real_llm_provider
@pytest.mark.parametrize(
    "configured,reasoning",
    [("ultra", {"effort": "max"}), ("persistent", {}), ("high", {"effort": "high"})],
)
def test_the_provider_never_sends_a_client_mode(configured, reasoning):
    provider = CodexOAuthProvider(model="gpt-6-astra", reasoning_effort=configured)
    assert provider._merged_reasoning() == reasoning
