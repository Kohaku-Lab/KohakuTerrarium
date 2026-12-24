"""How long the prompt of a provider may still be cached, by model and setting.

Too long a time keeps old text beside the messages for nothing; too short a one
builds the prompt anew while the provider would still have read it from its cache.
"""

import pytest

from kohakuterrarium.llm.anthropic.provider import AnthropicProvider
from kohakuterrarium.llm.codex.provider import CodexOAuthProvider
from kohakuterrarium.llm.openai.provider import OpenAIProvider

pytestmark = pytest.mark.real_llm_provider

OPENROUTER = "https://openrouter.ai/api/v1"
HOUR = 3600


@pytest.mark.parametrize(
    ("provider", "options", "extra", "seconds"),
    [
        (AnthropicProvider, {"model": "claude-opus-5-6"}, {}, 300),
        (
            AnthropicProvider,
            {"model": "claude-opus-5-6"},
            {"prompt_cache_ttl": "1h"},
            HOUR,
        ),
        (
            AnthropicProvider,
            {"model": "claude-opus-5-6"},
            {"prompt_cache_ttl": "1h", "disable_prompt_caching": True},
            0,
        ),
        (OpenAIProvider, {"model": "gpt-6"}, {}, 1800),
        (
            OpenAIProvider,
            {"model": "gpt-5.6-sol"},
            {"prompt_cache_options": {"ttl": "12h"}},
            12 * HOUR,
        ),
        (OpenAIProvider, {"model": "gpt-5.4"}, {}, 24 * HOUR),
        (
            OpenAIProvider,
            {"model": "gpt-5.4"},
            {"prompt_cache_retention": "in_memory"},
            HOUR,
        ),
        (
            OpenAIProvider,
            {"model": "openai/gpt-6", "base_url": OPENROUTER},
            {},
            1800,
        ),
        (
            OpenAIProvider,
            {"model": "anthropic/claude-opus-5-6", "base_url": OPENROUTER},
            {},
            300,
        ),
        (OpenAIProvider, {"model": "some-model"}, {}, 24 * HOUR),
        (CodexOAuthProvider, {"model": "gpt-6.1-sol"}, {}, 1800),
    ],
)
def test_the_time_a_provider_promises(provider, options, extra, seconds):
    made = provider(api_key="k", extra_body=extra, **options)
    assert made.cache_lifetime() == seconds
