"""How long the prompt of a provider may still be cached, by model and setting.

Too long a time keeps old text beside the messages for nothing; too short a one
builds the prompt anew while the provider would still have read it from its cache.
"""

import pytest

from kohakuterrarium.llm.anthropic.provider import AnthropicProvider
from kohakuterrarium.llm.base import fork_llm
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


CLAUDE = {"model": "claude-opus-5-6"}
OLD_CLAUDE = {"model": "claude-sonnet-4-5"}
THINKS = {"thinking": {"type": "enabled", "budget_tokens": 2000}}
AT_OPENAI = {"model": "gpt-6"}


@pytest.mark.parametrize(
    ("provider", "options", "extra", "seconds"),
    [
        (AnthropicProvider, CLAUDE, {"prompt_cache_ttl": "1h"}, HOUR),
        (AnthropicProvider, CLAUDE, {"disable_prompt_caching": True}, None),
        (AnthropicProvider, CLAUDE | {"base_url": "https://acme.example"}, {}, None),
        # Without the thinking it is read from the cache, with it the next message
        # takes the thinking away and all behind it is written anew.
        (AnthropicProvider, OLD_CLAUDE, {}, 300),
        (AnthropicProvider, OLD_CLAUDE, THINKS, None),
        (AnthropicProvider, CLAUDE, THINKS, 300),
        (OpenAIProvider, AT_OPENAI, {}, 1800),
        (OpenAIProvider, {"model": "gpt-5.4"}, {}, None),
        (OpenAIProvider, {"model": "gpt-6", "base_url": "https://a.example"}, {}, None),
        (
            OpenAIProvider,
            {"model": "anthropic/claude-opus-5-6", "base_url": OPENROUTER},
            {"cache_control": {"type": "ephemeral"}},
            300,
        ),
        # Without the mark nothing of Claude is cached there.
        (
            OpenAIProvider,
            {"model": "anthropic/claude-opus-5-6", "base_url": OPENROUTER},
            {},
            None,
        ),
        (
            OpenAIProvider,
            {"model": "google/gemini-3-pro", "base_url": OPENROUTER},
            {},
            None,
        ),
    ],
)
def test_the_time_in_which_a_prompt_is_cached_for_sure(
    provider, options, extra, seconds
):
    """One that is wrong here would have a summary written that nobody reads from a
    cache: the whole conversation is paid for a second time."""
    made = provider(api_key="k", extra_body=extra, **options)
    assert made.cache_promise() == seconds


def test_the_chatgpt_login_says_nothing_of_its_cache():
    assert CodexOAuthProvider(model="gpt-6.1-sol").cache_promise() is None


def test_a_sibling_for_the_same_cache_goes_where_it_is():
    """OpenCode Go sends a conversation by this name to the machine that has it."""
    first = OpenAIProvider(api_key="k", model="gpt-6", api_dialect="opencode-go")
    first.prompt_cache_key = "mine"
    assert fork_llm(first, same_cache=True).prompt_cache_key == "mine"
    assert fork_llm(first).prompt_cache_key != "mine"
