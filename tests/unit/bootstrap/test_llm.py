"""Which provider a profile or the inline settings of a config become.

No service is asked: every provider is only made.
"""

import sys
from types import SimpleNamespace

import pytest

from kohakuterrarium.bootstrap.llm import (
    _create_from_inline,
    _create_from_profile,
    coerce_llm_provider,
    config_names_llm,
)
from kohakuterrarium.bootstrap.problems import noting
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.core.config.words import in_all_languages
from kohakuterrarium.errors import LLMNotConfiguredError
from kohakuterrarium.llm import create
from kohakuterrarium.llm.codex.provider import CodexOAuthProvider
from kohakuterrarium.llm.discovery.discovery import DiscoveredModel
from kohakuterrarium.llm.grok.auth import GrokToken
from kohakuterrarium.llm.profiles.resolve import (
    create_preset,
    save_backend,
    save_profile,
)
from kohakuterrarium.llm.profiles.types import LLMBackend, LLMPreset, LLMProfile

from tests.unit._fakes.package_backend import (
    echo_backend,
    install_backend_package,
    kt_home,  # noqa: F401
)

pytestmark = pytest.mark.real_llm_provider


class TestConfigNamesLLM:
    @pytest.mark.parametrize(
        "fields",
        [{"model": "gpt-4"}, {"llm_profile": "openai/gpt-4"}],
    )
    def test_a_named_model_or_profile_counts(self, fields):
        assert config_names_llm(AgentConfig(name="a", **fields)) is True

    @pytest.mark.parametrize(
        "fields",
        [{}, {"provider": "openai"}, {"temperature": 0.1}, {"extra_body": {"k": 1}}],
    )
    def test_settings_without_a_model_do_not_count(self, fields):
        assert config_names_llm(AgentConfig(name="a", **fields)) is False


@pytest.mark.parametrize(
    ("key_env", "hint"),
    [("NONEXISTENT_KEY_XYZ", "Set the NONEXISTENT_KEY_XYZ"), ("", "kt login")],
)
def test_an_inline_model_without_a_key_says_what_to_do(key_env, hint):
    config = AgentConfig(name="a", model="inline-model", api_key_env=key_env)
    with pytest.raises(LLMNotConfiguredError, match=hint) as told:
        _create_from_inline(config)
    assert "Set  environment" not in str(told.value)


@pytest.mark.parametrize(
    ("auth_mode", "made"),
    [("anthropic", "AnthropicProvider"), ("", "OpenAIProvider")],
)
def test_the_transport_of_an_inline_model(monkeypatch, auth_mode, made):
    monkeypatch.setenv("INLINE_KEY_X", "k")
    config = AgentConfig(
        name="a", model="m-1", api_key_env="INLINE_KEY_X", auth_mode=auth_mode
    )
    provider = _create_from_inline(config)
    assert (type(provider).__name__, provider.config.model) == (made, "m-1")


class LiteLLMProvider:
    """In the place of the one that imports the optional LiteLLM."""

    def __init__(self, **kwargs):
        self.config = SimpleNamespace(model=kwargs["model"])


@pytest.mark.parametrize(
    ("backend", "made"),
    [
        # That of a package has a login of its own: no key is looked for.
        ("echo", "EchoProvider"),
        ("grok-subscription", "GrokSubscriptionProvider"),
        ("anthropic", "AnthropicProvider"),
        ("litellm", "LiteLLMProvider"),
        ("openai", "OpenAIProvider"),
    ],
)
def test_a_profile_becomes_the_provider_of_its_backend(
    kt_home, monkeypatch, backend, made  # noqa: F811
):
    install_backend_package(kt_home, "p", [echo_backend(credentials="external")])
    monkeypatch.setitem(
        sys.modules,
        "kohakuterrarium.llm.litellm_provider",
        SimpleNamespace(LiteLLMProvider=LiteLLMProvider),
    )
    monkeypatch.setattr(
        "kohakuterrarium.llm.grok.provider.GrokTokens.load_candidates",
        lambda: [GrokToken(access_token="secret", source="grok-cli")],
    )
    if backend != "echo":
        monkeypatch.setenv("KEY_OF_MINE", "k")
    profile = LLMProfile(
        name="mine",
        model="m-1",
        provider=backend,
        backend_type=backend,
        api_key_env="KEY_OF_MINE",
        max_context=4321,
    )
    provider = _create_from_profile(profile)
    assert (type(provider).__name__, provider.config.model) == (made, "m-1")
    # The compaction goes by it.
    assert provider._profile_max_context == 4321


ASTRA = {"model": "gpt-6.3-astra", "provider": "gate"}
SHORT = {"output": {"short": {"max_output": 700}}}


@pytest.mark.parametrize(
    ("preset", "config", "selector", "limit"),
    [
        ({}, {}, None, None),
        # What KT fills in by itself, and what it knows of the built-in model.
        ({"max_output": 16384}, {}, None, None),
        ({"max_output": 128000}, {}, None, None),
        ({"max_output": 9000}, {}, None, 9000),
        ({"max_output": 9000}, {"max_tokens": 16384}, None, 16384),
        ({"variation_groups": SHORT}, {}, None, None),
        ({"variation_groups": SHORT}, {"max_tokens": 5}, "gate/mine@output=short", 700),
    ],
)
def test_a_responses_service_gets_the_output_limit_that_a_person_set(
    kt_home, monkeypatch, preset, config, selector, limit  # noqa: F811
):
    monkeypatch.setenv("GATE_KEY", "k")
    save_backend(LLMBackend("gate", "codex", "https://gate/v1", "GATE_KEY"))
    save_profile(LLMPreset(name="mine", **ASTRA, **preset))
    config = AgentConfig(name="a", llm_profile="gate/mine", **config)
    provider = coerce_llm_provider(selector, config)
    assert (provider.output_limit, provider.unsent_output_limit) == (limit, None)


def test_the_size_of_a_listed_model_is_no_limit_that_a_person_set(
    kt_home, monkeypatch  # noqa: F811
):
    monkeypatch.setenv("GATE_KEY", "k")
    save_backend(LLMBackend("gate", "codex", "https://gate/v1", "GATE_KEY"))
    create_preset(DiscoveredModel("own-1", max_output=4096), provider="gate")
    config = AgentConfig(name="a", llm_profile="gate/own-1")
    assert coerce_llm_provider(None, config).output_limit is None


@pytest.mark.parametrize("auth_mode", ["", "codex-oauth"])
def test_an_output_limit_that_the_chatgpt_login_does_not_take_is_told(
    kt_home, auth_mode  # noqa: F811
):
    model = {"llm_profile": "codex/gpt-6-sol"}
    if auth_mode:
        model = {"model": "gpt-of-tomorrow", "auth_mode": auth_mode}
    notes = []
    with noting(notes):
        coerce_llm_provider(None, AgentConfig(name="a", **model))
        assert notes == []
        coerce_llm_provider(None, AgentConfig(name="a", max_tokens=900, **model))
    [note] = notes
    assert "`max_tokens: 900`" in note and len(in_all_languages(note)) == 5


def test_a_model_that_is_named_goes_before_that_of_the_config(kt_home):  # noqa: F811
    """What ``kt doctor --ping`` is given, too."""
    presets = [
        {"name": name, "provider": "echo", "model": f"{name}-1"}
        for name in ("small", "large")
    ]
    backends = [echo_backend(credentials="external")]
    install_backend_package(kt_home, "p", backends, presets=presets)
    config = AgentConfig(name="a", llm_profile="echo/small")
    assert coerce_llm_provider(None, config).config.model == "small-1"
    assert coerce_llm_provider("echo/large", config).config.model == "large-1"


def test_the_backend_of_a_package_that_is_gone_is_named(kt_home):  # noqa: F811
    profile = LLMProfile(name="x", model="m", provider="ghost", backend_type="ghost")
    with pytest.raises(LLMNotConfiguredError, match="'ghost'"):
        _create_from_profile(profile)


@pytest.mark.parametrize(
    ("on_a_worker", "hint"), [(False, "kt login openai"), (True, "worker.*on the host")]
)
def test_a_missing_key_says_where_to_set_it(monkeypatch, on_a_worker, hint):
    # A worker asks its host for keys and does not look at its own.
    asks = (lambda *_: None) if on_a_worker else None
    monkeypatch.setattr(create._api_keys, "_resolver", asks)
    profile = LLMProfile(
        name="needy", model="gpt-4", provider="openai", backend_type="openai"
    )
    with pytest.raises(ValueError, match=hint):
        _create_from_profile(profile)


def test_a_backend_can_offer_no_native_tool_at_all():
    profile = LLMProfile(
        name="gpt-6-sol",
        model="gpt-6-sol",
        provider="codex",
        backend_type="codex",
        backend_provider_name="codex",
        backend_native_tools=[],
    )
    assert CodexOAuthProvider(model="gpt-6-sol").provider_native_tools
    assert _create_from_profile(profile).provider_native_tools == frozenset()


@pytest.mark.parametrize(
    ("of_the_computer", "used"),
    [(None, "https://fallback/v1/"), ("https://mine/v1", "https://mine/v1/")],
)
def test_the_address_may_name_a_variable(monkeypatch, of_the_computer, used):
    monkeypatch.setenv("TEAM_KEY", "team")
    monkeypatch.delenv("TEAM_ADDRESS", raising=False)
    if of_the_computer:
        monkeypatch.setenv("TEAM_ADDRESS", of_the_computer)
    profile = LLMProfile(
        name="work",
        model="ds",
        provider="team",
        backend_type="openai",
        base_url="${TEAM_ADDRESS:https://fallback/v1}",
        api_key_env="TEAM_KEY",
    )
    assert str(_create_from_profile(profile)._client.base_url) == used


@pytest.mark.parametrize("transport", ["openai", "anthropic"])
async def test_catalog_chat_and_reload_use_configured_key(monkeypatch, transport):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "official")
    monkeypatch.setenv("TEAM_KEY", "team")
    profile = LLMProfile(
        name="work",
        model="ds",
        provider="deepseek",
        backend_type=transport,
        base_url="http://localhost:9/v1",
        api_key_env="TEAM_KEY",
    )
    provider = _create_from_profile(profile)
    try:
        assert provider._api_key == "team"
        monkeypatch.setenv("TEAM_KEY", "rotated")
        assert provider.reload_credentials()
        assert provider._api_key == "rotated"
    finally:
        await provider.close()
