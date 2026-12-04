import pytest

from kohakuterrarium.errors import ConfigError
from kohakuterrarium.llm.dialect import (
    configured_api_dialect,
    resolve_api_dialect,
    validate_api_dialect,
)


@pytest.mark.parametrize("value", ["auto", "openrouter", "", [], 42])
def test_invalid_override_does_not_fall_back_to_endpoint(value):
    with pytest.raises(ConfigError, match="api_dialect"):
        resolve_api_dialect(value, "https://generativelanguage.googleapis.com")


def test_only_openai_transport_accepts_dialect():
    assert validate_api_dialect(None, "anthropic") is None
    with pytest.raises(ConfigError, match="backend_type"):
        validate_api_dialect("anthropic", "anthropic")


def test_preview_uses_environment_and_keeps_native_transports_separate(monkeypatch):
    monkeypatch.setenv("GATEWAY", "https://api.anthropic.com")
    assert configured_api_dialect("openai", None, "${GATEWAY}") == "anthropic"
    assert configured_api_dialect("openai", "generic", "${GATEWAY}") == "generic"
    assert configured_api_dialect("anthropic", None, "${GATEWAY}") is None
