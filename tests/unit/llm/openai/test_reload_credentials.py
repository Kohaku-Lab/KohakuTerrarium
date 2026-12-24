"""``reload_credentials()``: a key changed in Settings is used by running creatures."""

import pytest

from kohakuterrarium.bootstrap.llm import _create_from_profile
from kohakuterrarium.llm.anthropic.provider import AnthropicProvider
from kohakuterrarium.llm.base import BaseLLMProvider
from kohakuterrarium.llm.openai.provider import OpenAIProvider
from kohakuterrarium.llm.profiles.api_keys import save_api_key
from kohakuterrarium.llm.profiles.types import LLMProfile

pytestmark = pytest.mark.real_llm_provider

OPENROUTER = "https://openrouter.ai/api/v1"


@pytest.fixture(autouse=True)
def keys(tmp_path, monkeypatch):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))


def _from_profile(name, backend, url):
    return _create_from_profile(
        LLMProfile(
            name="m",
            provider=name,
            model="m",
            backend_type=backend,
            base_url=url,
            api_key_env="",
        )
    )


@pytest.mark.parametrize(
    ("name", "backend", "url"),
    [
        ("openrouter", "openai", OPENROUTER),
        ("anthropic", "anthropic", "https://api.anthropic.com"),
    ],
)
def test_a_changed_key_is_used_by_the_provider_and_its_siblings(name, backend, url):
    save_api_key(name, "old-key-0123456789")
    provider = _from_profile(name, backend, url)
    sibling = provider.with_model("other")
    assert provider._client.api_key == "old-key-0123456789"
    assert provider.reload_credentials() is False
    save_api_key(name, "new-key-0123456789")
    for one in (provider, sibling):
        assert one.reload_credentials() is True
        assert one._client.api_key == "new-key-0123456789"
        assert one.reload_credentials() is False


def test_a_key_sent_as_bearer_stays_one():
    provider = AnthropicProvider(
        api_key="old-key-0123456789", base_url=OPENROUTER, auth_as_bearer=True
    )
    provider.provider_name = "openrouter"
    save_api_key("openrouter", "new-key-0123456789")
    assert provider.reload_credentials() is True
    assert provider._client.auth_token == "new-key-0123456789"
    assert provider._client.api_key is None


def test_without_a_known_name_or_key_nothing_changes():
    save_api_key("openrouter", "new-key-0123456789")
    unnamed = OpenAIProvider(api_key="old-key-0123456789", model="m")
    without_key = OpenAIProvider(api_key="old-key-0123456789", model="m")
    without_key.provider_name = "deepseek"
    for provider in (unnamed, without_key):
        assert provider.reload_credentials() is False
        assert provider._client.api_key == "old-key-0123456789"
    assert BaseLLMProvider().reload_credentials() is False
