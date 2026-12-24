"""Which model a name means: selectors, the settings of a creature, the default.

Saving and deleting is in ``test_saved.py``.
"""

import sys

import pytest

from kohakuterrarium.bootstrap.llm import create_llm_from_profile_name
from kohakuterrarium.llm.codex.auth import CodexTokens
from kohakuterrarium.llm.profiles.api_keys import save_api_key
from kohakuterrarium.llm.profiles.backends import save_yaml_store
from kohakuterrarium.llm.profiles.resolve import (
    get_default_model,
    get_profile,
    list_all,
    near_models,
    profile_to_identifier,
    provider_available,
    resolve_controller_llm,
    save_backend,
    save_profile,
    set_default_model,
)
from kohakuterrarium.llm.profiles.types import LLMBackend, LLMPreset, LLMProfile
from kohakuterrarium.testing.llm_seam import real_llm_providers
from tests.unit._fakes.package_backend import echo_backend, install_backend_package

GROK_TOOLS = ["grok_image_gen", "video_gen"]
OPUS = "anthropic/claude-opus-4.7"


@pytest.mark.parametrize(
    "selector, provider, model, fields",
    [
        (
            "codex/gpt-6-sol",
            *("codex", "gpt-6-sol"),
            {
                "backend_type": "codex",
                "max_context": 1_000_000,
                "backend_native_tools": ["image_gen"],
            },
        ),
        (
            "openai/gpt-5.4",
            *("openai", "gpt-5.4"),
            {
                "base_url": "https://api.openai.com/v1",
                "api_key_env": "OPENAI_API_KEY",
                "backend_type": "openai",
            },
        ),
        *(
            (
                f"grok-subscription/{model}-subscription",
                *("grok-subscription", model),
                {
                    "backend_type": "grok-subscription",
                    "max_context": 500_000,
                    "api_key_env": "",
                    "backend_native_tools": GROK_TOOLS,
                },
            )
            for model in ("grok-4.7", "grok-4.7-build-fast", "grok-4.6", "grok-4.5")
        ),
        (
            "kimi-code/kimi-for-coding",
            *("kimi-code", "kimi-for-coding"),
            {"backend_type": "anthropic", "api_key_env": "KIMI_CODE_API_KEY"},
        ),
        (
            "glm-coding/glm-5.3",
            *("glm-coding", "glm-5.3"),
            {"backend_type": "anthropic", "extra_body": {"auth_as_bearer": True}},
        ),
        # short names follow the models of today
        ("opus", "anthropic", "claude-opus-5-6", {}),
        ("gemini", "gemini", "gemini-helium", {}),
        ("gemini-flash", "gemini", "gemini-3.8-flash", {}),
        ("gemini-lite", "gemini", "gemini-3.5-flash-lite", {}),
        ("mimo", "mimo", "mimo-v2.6-pro", {}),
    ],
)
def test_a_name_and_its_model(selector, provider, model, fields):
    profile = get_profile(selector)
    assert (profile.provider, profile.model) == (provider, model)
    assert {name: getattr(profile, name) for name in fields} == fields


@pytest.mark.parametrize(
    "selector",
    [
        "totally-made-up-model",
        "codex/no-such-model",
        "openrouter/grok-4.7-subscription",
        "default",
    ],
)
def test_a_name_without_a_model(selector):
    assert get_profile(selector) is None


@pytest.mark.parametrize(
    "selector, words",
    [
        ("/gpt-6-sol", "both halves must be non-empty"),
        ("codex/", "both halves must be non-empty"),
        ("gpt-6.2-sol", "exists under multiple providers"),
        ("gemini-3.1-pro", "exists under multiple providers"),
        (f"{OPUS}@reasoning=bogus", "Unknown variation option"),
        (f"{OPUS}@nogroup=low", "Unknown variation group"),
        ("openai/gpt-5.6-sol@reasoning=ultra", "Unknown variation option 'ultra'"),
        ("codex/gpt-6-sol@context=lots", "Invalid context size 'lots'"),
    ],
)
def test_a_name_that_is_refused(selector, words):
    with pytest.raises(ValueError, match=words):
        get_profile(selector)


@pytest.mark.parametrize(
    "asked, meant",
    [
        ("codex/gpt-6-sool", "codex/gpt-6-sol"),
        ("anthropic/claude-opus-47", OPUS),
        ("qqqqqq", None),
    ],
)
def test_the_models_that_an_unknown_name_may_mean(asked, meant):
    assert near_models(asked)[:1] == ([meant] if meant else [])


def test_a_name_of_several_providers():
    profile = get_profile("gpt-5.5", provider="openrouter")
    assert (profile.provider, profile.model) == ("openrouter", "openai/gpt-5.5")
    assert get_profile("mimo-v2.6-pro").provider == "openrouter"
    assert get_profile("mimo-v2.6-pro", "mimo").provider == "mimo"


def test_a_preset_of_the_user_goes_before_one_of_kt():
    for provider, name in (("gemini", "gemini-3.1-pro"), ("codex", "gpt-6-sol")):
        save_profile(LLMPreset(name=name, model="own", provider=provider))
        assert get_profile(f"{provider}/{name}").model == "own"


@pytest.mark.parametrize(
    "selector, identifier, fields",
    [
        ("codex/gpt-6-sol", "codex/gpt-6-sol", {"selected_variations": {}}),
        (OPUS, OPUS, {"extra_body": "xhigh"}),
        (f"{OPUS}@reasoning=low", f"{OPUS}@reasoning=low", {"extra_body": "low"}),
        ("openai/gpt-5.4@context=150k", None, {"max_context": 150_000}),
        ("codex/gpt-6-astra", None, {"max_context": 1_000_000}),
        (
            "codex/gpt-6-astra@context=2m",
            None,
            {"max_context": 2_000_000, "context_window": 1_000_000},
        ),
        *(
            (
                f"codex/gpt-6-astra@reasoning=max,context={old}",
                f"codex/gpt-6-astra@context={old},reasoning=max",
                {"max_context": tokens, "reasoning_effort": "max"},
            )
            for old, tokens in (("1m", 10**6), ("272k", 272_000), ("700k", 700_000))
        ),
        (
            "codex/gpt-5.6-sol@1m",
            "codex/gpt-6.2-sol@context=1m",
            {"max_context": 1_000_000},
        ),
        (
            "codex/gpt-6.1-sol@reasoning=high,context=500000",
            "codex/gpt-6.1-sol@context=500k,reasoning=high",
            {"max_context": 500_000, "reasoning_effort": "high"},
        ),
        (
            "openai/gpt-5.6-sol@context=1.5m",
            "openai/gpt-5.6-sol@context=1500k",
            {"max_context": 1_500_000},
        ),
        # modes Codex took away lead to the ones that replaced them
        (
            "codex/gpt-6-astra@reasoning=ultra",
            "codex/gpt-6-astra@reasoning=max",
            {"reasoning_effort": "max"},
        ),
        (
            "codex/gpt-6-astra@ultra",
            "codex/gpt-6-astra@reasoning=max",
            {"reasoning_effort": "max"},
        ),
        (
            "codex/gpt-6-astra@reasoning=persistent",
            "codex/gpt-6-astra",
            {"reasoning_effort": "xhigh"},
        ),
    ],
)
def test_a_choice_of_a_model_and_the_name_it_is_kept_by(selector, identifier, fields):
    identifier = identifier or selector
    for name in (selector, identifier):
        profile = get_profile(name)
        assert profile_to_identifier(profile) == identifier
        for field, value in fields.items():
            found = getattr(profile, field)
            if field == "extra_body":
                found = found["output_config"]["effort"]
            assert found == value
    assert profile_to_identifier(None) == ""


class TestTheSettingsOfACreature:
    @pytest.mark.parametrize(
        "config, argument, provider, model",
        [
            ({"llm": "codex/gpt-6-sol"}, None, "codex", "gpt-6-sol"),
            ({"llm": "codex/gpt-6-sol"}, "openai/gpt-5.5", "openai", "gpt-5.5"),
            (
                {"llm": "gpt-5.6-sol", "provider": "openrouter"},
                *(None, "openrouter", "openai/gpt-5.6-sol"),
            ),
            ({"model": "claude-opus-4-7"}, None, "anthropic", "claude-opus-4-7"),
            ({"model": "grok-4.7"}, None, "grok-subscription", "grok-4.7"),
            (
                {"model": "gpt-5.4-nano", "provider": "openai"},
                *(None, "openai", "gpt-5.4-nano"),
            ),
            # several providers have it: the order of the default decides
            ({"model": "gpt-6.2-sol"}, None, "codex", "gpt-6.2-sol"),
            # one that is gone runs where it still answers, else as its successor
            ({"model": "gpt-5.4"}, None, "openai", "gpt-5.4"),
            (
                {"model": "gpt-5.4", "auth_mode": "codex-oauth"},
                *(None, "codex", "gpt-6.2-sol"),
            ),
            ({"llm": "nonexistent-xyz"}, None, None, None),
            ({"model": "no-such-model-id"}, None, None, None),
            ({}, None, None, None),
        ],
    )
    def test_the_model_they_name(self, config, argument, provider, model):
        profile = resolve_controller_llm(config, llm=argument)
        if provider is None:
            assert profile is None
        else:
            assert (profile.provider, profile.model) == (provider, model)

    @pytest.mark.parametrize(
        "config, fields",
        [
            ({"temperature": 0.3}, {"temperature": 0.3}),
            ({"temperature": None}, {"temperature": None}),
            ({"max_tokens": 4096}, {"max_output": 4096}),
            ({"variation": "low"}, {"selected_variations": {"reasoning": "low"}}),
            (
                {"variation_selections": {"reasoning": "high", "context": "400k"}},
                {
                    "selected_variations": {"reasoning": "high", "context": "400k"},
                    "max_context": 400_000,
                },
            ),
        ],
    )
    def test_what_they_change_of_it(self, config, fields):
        profile = resolve_controller_llm({"llm": OPUS, **config})
        assert {name: getattr(profile, name) for name in fields} == fields

    @pytest.mark.parametrize(
        ("config", "picked", "effort", "named"),
        [
            ({}, None, "low", "low"),
            ({"reasoning_effort": "medium"}, None, "medium", "medium"),
            ({"reasoning_effort": "high"}, "codex/gpt-6-sol", "high", "high"),
            (
                {"reasoning_effort": "high"},
                "codex/gpt-6-sol@reasoning=xhigh",
                "xhigh",
                "xhigh",
            ),
            (
                {"llm": "codex/gpt-6-sol@reasoning=low", "reasoning_effort": "high"},
                None,
                "high",
                "high",
            ),
        ],
        ids=["default model", "config", "pick without", "pick with", "own selector"],
    )
    def test_the_more_special_word_wins(self, config, picked, effort, named):
        set_default_model("codex/gpt-6-sol@reasoning=low")
        profile = resolve_controller_llm(config, llm=picked)
        assert profile.reasoning_effort == effort
        assert profile.selected_variations == {"reasoning": named}

    @pytest.mark.parametrize(
        "model, written, level",
        [
            ("openrouter/claude-haiku-4.5", "high", "high"),
            ("openrouter/claude-haiku-4.5", "max", "high"),
            ("openrouter/claude-haiku-4.5", "none", "off"),
            ("openrouter/glm-5.2", "low", "high"),
            ("openrouter/glm-5.3", "medium", "low"),
            (OPUS, "minimal", "low"),
            (OPUS, "sometimes", None),
            (f"{OPUS}@reasoning=max", "low", "low"),
        ],
    )
    def test_a_written_effort_is_the_nearest_level_of_the_model(
        self, model, written, level
    ):
        found = resolve_controller_llm({"llm": model, "reasoning_effort": written})
        same = model.partition("@")[0] + (f"@reasoning={level}" if level else "")
        by_name = resolve_controller_llm({"llm": same})
        assert found.selected_variations == by_name.selected_variations
        assert found.extra_body == by_name.extra_body

    def test_what_they_add_to_the_body_of_a_request(self):
        added = {"extra_body": {"output_config": {"max_tokens": 9}}}
        output = resolve_controller_llm({"llm": OPUS, **added}).extra_body
        assert output["output_config"]["effort"] == "xhigh"
        assert output["output_config"]["max_tokens"] == 9

    def test_a_model_with_a_choice(self):
        config = {"model": "gpt-6-sol@context=64k", "provider": "codex"}
        assert resolve_controller_llm(config).max_context == 64_000

    def test_a_retry_policy_is_a_copy_of_its_own(self):
        policy = {"max_attempts": 5}
        config = {"llm": "codex/gpt-6-sol", "retry_policy": policy}
        profile = resolve_controller_llm(config)
        policy["max_attempts"] = 99
        assert profile.retry_policy == {"max_attempts": 5}


class TestTheDefaultModel:
    def test_the_best_model_there_is_a_key_for(self):
        assert get_default_model() == ""
        for provider, expected in (
            ("glm-coding", "glm-coding/glm-5.4"),
            ("kimi-code", "kimi-code/kimi-for-coding"),
            ("mimo", "mimo/mimo-v2.6-pro"),
            ("gemini", "gemini/gemini-helium"),
            ("openai", "openai/gpt-6.2-sol"),
            ("anthropic", "anthropic/claude-sonnet-5.6"),
            ("openrouter", "openrouter/deepseek-v4.1-flash-1214"),
        ):
            save_api_key(provider, "example")
            assert get_default_model() == expected
        marked = [e for e in list_all() if e["is_default"]]
        assert [(e["provider"], e["name"]) for e in marked] == [
            ("openrouter", "deepseek-v4.1-flash-1214")
        ]

    @pytest.mark.parametrize(
        "written, meant",
        [
            ("openrouter/mimo-v2.6-pro", "openrouter/mimo-v2.6-pro"),
            ("claude-opus-4.7", "openrouter/claude-opus-4.7"),
            ("gpt-5.5-or", "openrouter/gpt-5.5"),
            ("gpt-6.2-sol", "codex/gpt-6.2-sol"),
        ],
    )
    def test_one_the_user_chose(self, written, meant):
        set_default_model(written)
        assert get_default_model() == meant
        profile = resolve_controller_llm({})
        assert f"{profile.provider}/{profile.name}" == meant
        marked = [e for e in list_all() if e["is_default"]]
        assert marked and {e["name"] for e in marked} == {meant.partition("/")[2]}

    def test_a_short_name_means_the_provider_that_can_be_used(self):
        set_default_model("claude-opus-4.7")
        save_api_key("anthropic", "example")
        assert get_default_model() == OPUS

    def test_a_model_that_is_gone_is_shown_by_its_new_name(self):
        set_default_model("codex/gpt-5.6-terra@speed=ultrafast,reasoning=max")
        assert get_default_model() == "codex/gpt-6.1-terra@reasoning=max"
        marked = [e for e in list_all() if e["is_default"]]
        assert [(e["provider"], e["name"]) for e in marked] == [
            ("codex", "gpt-6.1-terra")
        ]

    def test_the_word_default_names_it(self):
        set_default_model("codex/gpt-6-sol@reasoning=low")
        assert get_profile("default").name == "gpt-6-sol"
        chosen = resolve_controller_llm({"llm": "nonexistent-xyz"}, llm="default")
        assert chosen.selected_variations == {"reasoning": "low"}
        louder = get_profile("default@reasoning=high")
        assert louder.selected_variations == {"reasoning": "high"}
        save_yaml_store({"default_model": "default"})
        assert get_profile("default") is None
        save_backend(LLMBackend("mine", "openai", "http://x"))
        save_profile(LLMProfile(name="default", model="m", provider="mine"))
        assert get_profile("default").model == "m"


class TestAProviderThatCanBeUsed:
    def test_a_key_in_the_store_or_the_environment(self, monkeypatch):
        names = ("openai", "openrouter", "kimi-code", "glm-coding", "gemini")
        assert not any(map(provider_available, (*names, "", "made-up")))
        save_api_key("openai", "k")
        save_api_key("kimi-code", "k")
        monkeypatch.setenv("OPENROUTER_API_KEY", "k")
        monkeypatch.setenv("GLM_CODING_API_KEY", "k")
        assert [provider_available(name) for name in names] == [True] * 4 + [False]

    def test_codex_needs_its_login_and_a_server_like_it_a_key(self, monkeypatch):
        own = {"backend_type": "codex", "base_url": "https://h/v1", "api_key_env": "K"}
        save_yaml_store({"backends": {"mine": own}})
        assert not provider_available("codex") and not provider_available("mine")
        save_api_key("mine", "k")
        assert provider_available("mine")
        signed_in = classmethod(lambda cls, path=None: object())
        monkeypatch.setattr(CodexTokens, "load", signed_in)
        assert provider_available("codex")

    @pytest.mark.parametrize("credentials", ["external", "api_key"])
    def test_a_provider_of_a_package(self, tmp_path, monkeypatch, credentials):
        monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
        monkeypatch.setattr(sys, "path", list(sys.path))
        install_backend_package(tmp_path, "p", [echo_backend(credentials=credentials)])
        assert provider_available("echo") is (credentials == "external")
        save_api_key("echo", "k")
        assert provider_available("echo")

    @pytest.mark.parametrize(
        "fields, usable",
        [
            ({"base_url": "http://localhost:11434/v1"}, True),
            ({"base_url": "http://192.168.1.5:8000/v1"}, True),
            ({"base_url": "http://nas.local/v1"}, True),
            ({"base_url": "http://127.0.0.1:1/v1", "backend_type": "codex"}, True),
            ({"base_url": "http://localhost:1/v1", "api_key_env": "MY_KEY"}, False),
            ({"base_url": "https://models.example.com/v1"}, False),
            ({"base_url": ""}, False),
        ],
    )
    def test_only_a_server_nearby_is_used_without_a_key(self, fields, usable):
        save_backend(LLMBackend(**{"name": "mine", "backend_type": "openai", **fields}))
        save_profile(LLMPreset("m", "m-1", "mine"))
        assert provider_available("mine") is usable
        with real_llm_providers():
            if usable:
                assert create_llm_from_profile_name("mine/m")
            else:
                with pytest.raises(ValueError, match="API key"):
                    create_llm_from_profile_name("mine/m")
        save_api_key("mine", "k")
        assert provider_available("mine")
