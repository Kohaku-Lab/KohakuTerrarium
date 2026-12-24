"""Unit tests for ``llm/profiles/resolve.py`` — preset/backend resolution + CRUD.

Behavior-first: assert exact resolution results (model, provider,
backend_type, base_url, extra_body), override merging in
``resolve_controller_llm``, alias/ambiguity handling, default-model
upgrade, availability checks, and the backend/preset CRUD round-trips.

All file I/O is redirected to a per-test tmp dir; ``CodexTokens.load``
and the package scanner are stubbed so resolution stays deterministic.
"""

import sys
from collections import Counter

import pytest

from kohakuterrarium.bootstrap.llm import create_llm_from_profile_name
from kohakuterrarium.errors import ConfigError
from kohakuterrarium.llm.profiles import api_keys as ak
from kohakuterrarium.llm.presets.aliases import resolve_deprecated
from kohakuterrarium.llm.presets.store import load_presets
from kohakuterrarium.llm.presets import catalog as presets_mod
from kohakuterrarium.llm.profiles import resolve as profiles_mod
from kohakuterrarium.llm.codex.auth import CodexTokens
from kohakuterrarium.llm.grok.auth import GrokTokens
from kohakuterrarium.llm.profiles.backends import load_yaml_store, save_yaml_store
from kohakuterrarium.llm.profiles.removal import DeletedProvider, delete_backend
from kohakuterrarium.llm.profiles.types import LLMBackend, LLMPreset, LLMProfile
from kohakuterrarium.llm.profiles.resolve import (
    _find_profile_by_model,
    _is_available,
    _legacy_model_provider_hint,
    _split_provider_prefix,
    _upgrade_bare_default,
    delete_profile,
    get_default_model,
    get_profile,
    list_all,
    load_backends,
    load_profiles,
    near_models,
    profile_to_identifier,
    resolve_controller_llm,
    save_backend,
    save_profile,
    set_default_model,
)
from kohakuterrarium.testing.llm_seam import real_llm_providers

from tests.unit._fakes.package_backend import echo_backend, install_backend_package


@pytest.fixture(autouse=True)
def isolated_llm_store(tmp_path, monkeypatch):
    """Redirect every LLM-config file to tmp; reset preset caches.

    Also stubs ``CodexTokens.load`` (no codex creds by default) and the
    package scanner (no package presets) so resolution is deterministic.
    """
    # Isolate every LLM-config file under one tmp config dir — both
    # ``llm_profiles.yaml`` and ``api_keys.yaml`` resolve through
    # ``config_dir()`` / ``KT_CONFIG_DIR``.
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
    profiles_path = tmp_path / "llm_profiles.yaml"
    keys_path = tmp_path / "api_keys.yaml"

    presets_mod._all_presets_cache = None
    presets_mod._all_presets_key = None
    monkeypatch.setattr(presets_mod, "list_packages", lambda: [])

    monkeypatch.setattr(CodexTokens, "load", classmethod(lambda cls, path=None: None))
    monkeypatch.setattr(GrokTokens, "load_candidates", classmethod(lambda cls: []))

    # clear provider env vars so availability checks are deterministic
    for env in ak.PROVIDER_KEY_MAP.values():
        monkeypatch.delenv(env, raising=False)
    ak.clear_api_key_resolver()

    yield {"profiles_path": profiles_path, "keys_path": keys_path}

    presets_mod._all_presets_cache = None
    presets_mod._all_presets_key = None


# ---------------------------------------------------------------------------
# _split_provider_prefix
# ---------------------------------------------------------------------------


class TestSplitProviderPrefix:
    def test_no_slash_returns_empty_provider(self):
        assert _split_provider_prefix("gpt-6-sol") == ("", "gpt-6-sol")

    def test_provider_slash_name(self):
        assert _split_provider_prefix("codex/gpt-6-sol") == ("codex", "gpt-6-sol")

    def test_only_first_slash_splits(self):
        assert _split_provider_prefix("openrouter/openai/gpt-5.4") == (
            "openrouter",
            "openai/gpt-5.4",
        )

    def test_empty_provider_half_raises(self):
        with pytest.raises(ValueError, match="both halves must be non-empty"):
            _split_provider_prefix("/gpt-6-sol")

    def test_empty_name_half_raises(self):
        with pytest.raises(ValueError, match="both halves must be non-empty"):
            _split_provider_prefix("codex/")


# ---------------------------------------------------------------------------
# get_profile — resolution against built-in presets
# ---------------------------------------------------------------------------


class TestGetProfile:
    def test_qualified_name_resolves_builtin(self):
        profile = get_profile("codex/gpt-6-sol")
        assert profile is not None
        assert profile.name == "gpt-6-sol"
        assert profile.model == "gpt-6-sol"
        assert profile.provider == "codex"
        assert profile.backend_type == "codex"
        assert profile.max_context == 1_000_000
        assert profile.backend_native_tools == ["image_gen"]

    @pytest.mark.parametrize(
        "name", ["gpt-5.3-codex-spark", "gpt-5.5", "gpt-5.4", "gpt-5.4-mini"]
    )
    def test_retired_codex_presets_are_removed_not_redirected(self, name):
        assert get_profile(f"codex/{name}") is None
        assert ("codex", name) not in presets_mod.get_all_presets()
        assert resolve_deprecated(name, "codex") == []

    @pytest.mark.parametrize("alias", ["gpt5", "gpt55", "gpt54"])
    def test_retired_codex_short_aliases_are_removed(self, alias):
        assert get_profile(alias) is None

    def test_custom_codex_backend_inherits_image_gen_unless_explicitly_empty(self):
        codex = {"backend_type": "codex", "provider_name": "codex"}
        save_yaml_store(
            {
                "version": 3,
                "backends": {
                    "inherit": codex,
                    "optout": {**codex, "provider_native_tools": []},
                    "other": {"backend_type": "codex", "provider_name": "other"},
                },
                "presets": {
                    name: {"m": {"model": "gpt-5.4"}}
                    for name in ("inherit", "optout", "other")
                },
            }
        )
        save_backend(LLMBackend(name="spare", backend_type="openai"))

        assert load_yaml_store()["backends"]["inherit"] == codex
        assert get_profile("inherit/m").backend_native_tools == ["image_gen"]
        assert get_profile("optout/m").backend_native_tools == []
        assert get_profile("other/m").backend_native_tools == []

    @pytest.mark.parametrize(
        ("preset", "model", "max_context"),
        [
            ("grok-4.7-subscription", "grok-4.7", 500000),
            ("grok-4.7-build-fast-subscription", "grok-4.7-build-fast", 500000),
            ("grok-4.6-subscription", "grok-4.6", 500000),
            ("grok-4.5-subscription", "grok-4.5", 500000),
        ],
    )
    def test_grok_subscription_presets_use_dedicated_backend(
        self, preset, model, max_context
    ):
        profile = get_profile(f"grok-subscription/{preset}")
        assert profile is not None
        assert profile.model == model
        assert profile.provider == "grok-subscription"
        assert profile.backend_type == "grok-subscription"
        assert profile.max_context == max_context
        assert profile.max_output == 65536
        assert profile.base_url == ""
        assert profile.api_key_env == ""
        assert profile.backend_native_tools == ["grok_image_gen", "video_gen"]
        assert get_profile(f"openrouter/{preset}") is None
        assert resolve_controller_llm({"model": model}).provider == "grok-subscription"

    def test_provider_arg_disambiguates(self):
        profile = get_profile("gpt-5.5", provider="openrouter")
        assert profile is not None
        assert profile.provider == "openrouter"
        # OR variant has the prefixed model id
        assert profile.model == "openai/gpt-5.5"
        assert profile.base_url == "https://openrouter.ai/api/v1"

    def test_ambiguous_bare_name_raises(self):
        # 'gpt-5.6-sol' exists under codex, openai, openrouter
        with pytest.raises(ValueError, match="exists under multiple providers"):
            get_profile("gpt-5.6-sol")

    def test_alias_resolves(self):
        # 'opus' alias -> (anthropic, claude-opus-5.6)
        profile = get_profile("opus")
        assert profile is not None
        assert profile.provider == "anthropic"
        assert profile.model == "claude-opus-5-6"

    def test_unknown_name_returns_none(self):
        assert get_profile("totally-made-up-model") is None

    def test_unknown_qualified_name_returns_none(self):
        assert get_profile("codex/no-such-model") is None

    def test_resolved_profile_carries_backend_url_and_key_env(self):
        profile = get_profile("openai/gpt-5.4")
        assert profile.base_url == "https://api.openai.com/v1"
        assert profile.api_key_env == "OPENAI_API_KEY"
        assert profile.backend_type == "openai"

    def test_kimi_code_direct_profile_resolves(self):
        profile = get_profile("kimi-code/kimi-for-coding")
        assert profile is not None
        assert profile.provider == "kimi-code"
        assert profile.backend_type == "anthropic"
        assert profile.model == "kimi-for-coding"
        assert profile.base_url == "https://api.kimi.com/coding/"
        assert profile.api_key_env == "KIMI_CODE_API_KEY"

    def test_glm_coding_direct_profile_resolves_with_bearer_auth(self):
        profile = get_profile("glm-coding/glm-5.3")
        assert profile is not None
        assert profile.provider == "glm-coding"
        assert profile.backend_type == "anthropic"
        assert profile.model == "glm-5.3"
        assert profile.base_url == "https://open.bigmodel.cn/api/anthropic"
        assert profile.api_key_env == "GLM_CODING_API_KEY"
        assert profile.extra_body["auth_as_bearer"] is True


# ---------------------------------------------------------------------------
# Variation selectors
# ---------------------------------------------------------------------------


class TestDeprecatedPresets:
    @pytest.mark.parametrize(
        "selector,provider,model",
        [
            ("gemini/gemini-3.1-pro", "gemini", "gemini-4-argon"),
            ("gemini/gemini-3.5-flash", "gemini", "gemini-3.8-flash"),
            ("gemini/gemini-3.1-flash-lite", "gemini", "gemini-3.5-flash-lite"),
            ("openrouter/gemini-3.1-pro", "openrouter", "google/gemini-4-argon"),
            ("gemini-3.5-flash-or", "openrouter", "google/gemini-3.8-flash"),
            ("gemini-3.1-pro-direct", "gemini", "gemini-4-argon"),
        ],
    )
    def test_retired_preset_resolves_to_its_successor(self, selector, provider, model):
        profile = get_profile(selector)
        assert (profile.provider, profile.model) == (provider, model)

    def test_successor_variation_still_applies(self):
        profile = get_profile("gemini/gemini-3.1-pro@thinking=low")
        assert profile.extra_body == {
            "extra_body": {"google": {"thinking_config": {"thinking_level": "LOW"}}}
        }

    def test_bare_retired_name_on_several_providers_is_ambiguous(self):
        with pytest.raises(ValueError, match="Deprecated preset 'gemini-3.1-pro'"):
            get_profile("gemini-3.1-pro")

    def test_user_preset_with_a_retired_name_wins(self):
        save_profile(
            LLMPreset(
                name="gemini-3.1-pro", model="gemini-3.1-pro-preview", provider="gemini"
            )
        )
        profile = get_profile("gemini/gemini-3.1-pro")
        assert profile.model == "gemini-3.1-pro-preview"

    def test_short_aliases_follow_the_current_lineup(self):
        assert get_profile("gemini").model == "gemini-4-argon"
        assert get_profile("gemini-flash").model == "gemini-3.8-flash"
        assert get_profile("gemini-lite").model == "gemini-3.5-flash-lite"


class TestVariationSelectors:
    def test_selector_applies_variation_patch(self):
        # claude-opus-4.7 reasoning group: 'low' -> extra_body.output_config.effort
        profile = get_profile("anthropic/claude-opus-4.7@reasoning=low")
        assert profile is not None
        assert profile.extra_body["output_config"]["effort"] == "low"
        assert profile.selected_variations == {"reasoning": "low"}

    def test_selector_default_extra_body_preserved_when_unselected(self):
        profile = get_profile("anthropic/claude-opus-4.7")
        # the preset's own default extra_body
        assert profile.extra_body["output_config"]["effort"] == "xhigh"
        assert profile.selected_variations == {}

    def test_unknown_variation_option_raises(self):
        with pytest.raises(ValueError, match="Unknown variation option"):
            get_profile("anthropic/claude-opus-4.7@reasoning=bogus")

    def test_unknown_variation_group_raises(self):
        with pytest.raises(ValueError, match="Unknown variation group"):
            get_profile("anthropic/claude-opus-4.7@nogroup=low")


# ---------------------------------------------------------------------------
# profile_to_identifier
# ---------------------------------------------------------------------------


class TestProfileToIdentifier:
    def test_basic_identifier(self):
        profile = get_profile("codex/gpt-6-sol")
        assert profile_to_identifier(profile) == "codex/gpt-6-sol"

    def test_identifier_with_variations(self):
        profile = get_profile("anthropic/claude-opus-4.7@reasoning=high")
        assert (
            profile_to_identifier(profile) == "anthropic/claude-opus-4.7@reasoning=high"
        )

    def test_none_profile_returns_empty(self):
        assert profile_to_identifier(None) == ""

    def test_round_trips_through_get_profile(self):
        original = get_profile("anthropic/claude-opus-4.7@reasoning=medium")
        ident = profile_to_identifier(original)
        reparsed = get_profile(ident)
        assert reparsed.selected_variations == {"reasoning": "medium"}
        assert reparsed.extra_body["output_config"]["effort"] == "medium"


# ---------------------------------------------------------------------------
# resolve_controller_llm — override merging
# ---------------------------------------------------------------------------


class TestResolveControllerLlm:
    def test_resolves_by_llm_field(self):
        profile = resolve_controller_llm({"llm": "codex/gpt-6-sol"})
        assert profile is not None
        assert profile.model == "gpt-6-sol"

    def test_llm_arg_wins_over_config(self):
        profile = resolve_controller_llm(
            {"llm": "codex/gpt-6-sol"}, llm="openai/gpt-5.5"
        )
        assert profile.provider == "openai"
        assert profile.model == "gpt-5.5"

    def test_provider_field_disambiguates_bare_llm(self):
        profile = resolve_controller_llm(
            {"llm": "gpt-5.6-sol", "provider": "openrouter"}
        )
        assert profile.provider == "openrouter"

    def test_temperature_override_applied(self):
        profile = resolve_controller_llm({"llm": "codex/gpt-6-sol", "temperature": 0.3})
        assert profile.temperature == 0.3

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
        ("model", "written", "level"),
        [
            ("openrouter/claude-haiku-4.5", "high", "high"),
            ("openrouter/claude-haiku-4.5", "max", "high"),
            ("openrouter/claude-haiku-4.5", "none", "off"),
            ("openrouter/glm-5.2", "low", "high"),
            ("openrouter/glm-5.3", "medium", "low"),
            ("anthropic/claude-opus-4.7", "minimal", "low"),
            ("anthropic/claude-opus-4.7", "sometimes", None),
            ("anthropic/claude-opus-4.7@reasoning=max", "low", "low"),
        ],
    )
    def test_a_written_effort_is_the_nearest_level_of_the_model(
        self, model, written, level
    ):
        config = {"llm": model, "reasoning_effort": written}
        found = resolve_controller_llm(config)
        same = model.partition("@")[0] + (f"@reasoning={level}" if level else "")
        by_name = resolve_controller_llm({"llm": same})
        assert found.selected_variations == by_name.selected_variations
        assert found.extra_body == by_name.extra_body

    @pytest.mark.parametrize(
        ("asked", "meant"),
        [
            ("codex/gpt-6-sool", "codex/gpt-6-sol"),
            ("anthropic/claude-opus-47", "anthropic/claude-opus-4.7"),
            ("qqqqqq", None),
        ],
    )
    def test_the_models_that_an_unknown_name_may_mean(self, asked, meant):
        assert near_models(asked)[:1] == ([meant] if meant else [])

    def test_max_tokens_override_maps_to_max_output(self):
        profile = resolve_controller_llm({"llm": "codex/gpt-6-sol", "max_tokens": 4096})
        assert profile.max_output == 4096

    def test_none_override_value_ignored(self):
        baseline = resolve_controller_llm({"llm": "codex/gpt-6-sol"})
        profile = resolve_controller_llm(
            {"llm": "codex/gpt-6-sol", "temperature": None}
        )
        assert profile.temperature == baseline.temperature

    def test_extra_body_override_deep_merged(self):
        profile = resolve_controller_llm(
            {
                "llm": "anthropic/claude-opus-4.7",
                "extra_body": {"output_config": {"max_tokens": 999}},
            }
        )
        # merged: preset's effort key preserved + new key added
        assert profile.extra_body["output_config"]["effort"] == "xhigh"
        assert profile.extra_body["output_config"]["max_tokens"] == 999

    def test_variation_selections_override(self):
        profile = resolve_controller_llm(
            {
                "llm": "anthropic/claude-opus-4.7",
                "variation_selections": {"reasoning": "high"},
            }
        )
        assert profile.selected_variations == {"reasoning": "high"}

    def test_legacy_variation_shorthand_applied(self):
        profile = resolve_controller_llm(
            {"llm": "anthropic/claude-opus-4.7", "variation": "low"}
        )
        assert profile.selected_variations == {"reasoning": "low"}

    def test_resolve_by_raw_model_field(self):
        # 'claude-opus-4-7' is the API model id of the anthropic preset
        profile = resolve_controller_llm({"model": "claude-opus-4-7"})
        assert profile is not None
        assert profile.provider == "anthropic"

    def test_legacy_codex_auth_mode_hint(self):
        # raw model id shared across providers, disambiguated by auth_mode
        profile = resolve_controller_llm(
            {"model": "gpt-5.6-sol", "auth_mode": "codex-oauth"}
        )
        assert profile is not None
        assert profile.provider == "codex"

    def test_unknown_llm_returns_none(self):
        assert resolve_controller_llm({"llm": "nonexistent-xyz"}) is None

    def test_empty_config_with_no_default_returns_none(self):
        # no codex creds, no api keys, no explicit default -> nothing available
        assert resolve_controller_llm({}) is None

    def test_empty_config_uses_explicit_default_model(self):
        set_default_model("anthropic/claude-opus-4.7")
        profile = resolve_controller_llm({})
        assert profile is not None
        assert profile.provider == "anthropic"
        assert profile.name == "claude-opus-4.7"

    def test_the_word_default_names_the_default_model(self):
        assert get_profile("default") is None
        set_default_model("codex/gpt-6-sol@reasoning=low")
        assert get_profile("default").name == "gpt-6-sol"
        chosen = resolve_controller_llm({"llm": "nonexistent-xyz"}, llm="default")
        assert chosen.selected_variations == {"reasoning": "low"}
        louder = get_profile("default@reasoning=high")
        assert louder.selected_variations == {"reasoning": "high"}
        save_yaml_store({"default_model": "default"})
        assert get_profile("default") is None
        save_backend(
            LLMBackend(name="mine", backend_type="openai", base_url="http://x")
        )
        save_profile(LLMProfile(name="default", model="m", provider="mine"))
        assert get_profile("default").model == "m"

    def test_retry_policy_override_deep_copied(self):
        policy = {"max_attempts": 5, "backoff": [1, 2]}
        profile = resolve_controller_llm(
            {"llm": "codex/gpt-6-sol", "retry_policy": policy}
        )
        assert profile.retry_policy == policy
        # deep-copied, not aliased
        assert profile.retry_policy is not policy
        policy["max_attempts"] = 99
        assert profile.retry_policy["max_attempts"] == 5

    def test_reasoning_effort_override_applied(self):
        profile = resolve_controller_llm(
            {"llm": "codex/gpt-6-sol", "reasoning_effort": "low"}
        )
        assert profile.reasoning_effort == "low"


class TestLegacyModelProviderHint:
    def test_codex_oauth_auth_mode(self):
        assert _legacy_model_provider_hint({"auth_mode": "codex-oauth"}) == "codex"

    def test_other_auth_mode_empty(self):
        assert _legacy_model_provider_hint({"auth_mode": "api-key"}) == ""

    def test_missing_auth_mode_empty(self):
        assert _legacy_model_provider_hint({}) == ""


# ---------------------------------------------------------------------------
# _find_profile_by_model
# ---------------------------------------------------------------------------


class TestFindProfileByModel:
    def test_unique_model_resolves(self):
        # 'claude-opus-4-7' is unique to the anthropic preset
        profile = _find_profile_by_model("claude-opus-4-7")
        assert profile is not None
        assert profile.provider == "anthropic"

    def test_unknown_model_returns_none(self):
        assert _find_profile_by_model("no-such-model-id") is None

    def test_provider_filter_narrows_match(self):
        # 'gpt-5.4-nano' model id exists under openai + openrouter
        # (as 'openai/gpt-5.4-nano'); the provider filter pins it.
        profile = _find_profile_by_model("gpt-5.4-nano", provider="openai")
        assert profile.provider == "openai"

    def test_ambiguous_model_uses_preference_order(self):
        # 'gpt-5.6-sol' model id appears under codex + openai (OpenRouter's is
        # 'openai/gpt-5.6-sol'), so the first preferred provider that has it
        # wins, deterministically.
        profile = _find_profile_by_model("gpt-5.6-sol")
        assert profile is not None
        # codex is first in _LEGACY_MODEL_PROVIDER_PREFERENCE and has it
        assert profile.provider == "codex"


# ---------------------------------------------------------------------------
# Default model
# ---------------------------------------------------------------------------


class TestDefaultModel:
    def test_no_default_no_creds_returns_empty(self):
        assert get_default_model() == ""

    def test_explicit_qualified_default_returned_verbatim(self):
        set_default_model("openrouter/mimo-v2.6-pro")
        assert get_default_model() == "openrouter/mimo-v2.6-pro"

    def test_explicit_bare_default_upgraded_to_qualified(self):
        # legacy bare default written by old builds. 'claude-opus-4.7'
        # exists under both anthropic and openrouter; _upgrade_bare_default
        # picks the first provider in _PROVIDER_DEFAULT_MODELS order that
        # has it — openrouter precedes anthropic in that list.
        set_default_model("claude-opus-4.7")
        assert get_default_model() == "openrouter/claude-opus-4.7"

    def test_default_picks_first_available_provider(self, monkeypatch):
        # make openrouter available via api key
        from kohakuterrarium.llm.profiles.api_keys import save_api_key

        save_api_key("openrouter", "sk-or-key")
        # codex unavailable (no tokens), openrouter is first available
        assert get_default_model() == "openrouter/mimo-v2.6-pro"

    def test_default_with_only_an_anthropic_key_is_sonnet(self):
        ak.save_api_key("anthropic", "example")
        assert get_default_model() == "anthropic/claude-sonnet-5.6"
        assert get_profile("claude-sonnet-5.6", "anthropic").model == (
            "claude-sonnet-5-6"
        )
        assert [
            entry["name"]
            for entry in list_all()
            if entry["is_default"] and entry["provider"] == "anthropic"
        ] == ["claude-sonnet-5.6"]

    def test_default_follows_provider_order_as_keys_are_added(self):
        for provider, expected in (
            ("glm-coding", "glm-coding/glm-5.3"),
            ("kimi-code", "kimi-code/kimi-for-coding"),
            ("mimo", "mimo/mimo-v2.6-pro"),
            ("gemini", "gemini/gemini-4-carbon"),
            ("openai", "openai/gpt-5.6-sol"),
            ("anthropic", "anthropic/claude-sonnet-5.6"),
            ("openrouter", "openrouter/mimo-v2.6-pro"),
        ):
            ak.save_api_key(provider, "example")
            assert get_default_model() == expected

    def test_default_picks_kimi_code_when_only_kimi_key_available(self):
        from kohakuterrarium.llm.profiles.api_keys import save_api_key

        save_api_key("kimi-code", "sk-kimi")
        assert get_default_model() == "kimi-code/kimi-for-coding"

    def test_mimo_key_uses_current_direct_model_and_preserves_openrouter_name(self):
        ak.save_api_key("mimo", "example")
        assert get_default_model() == "mimo/mimo-v2.6-pro"
        assert get_profile("mimo").model == "mimo-v2.6-pro"
        assert get_profile("mimo-v2.6-pro").provider == "openrouter"
        assert get_profile("mimo-v2.6-pro", "mimo").provider == "mimo"

    def test_default_picks_glm_coding_when_only_glm_key_available(self):
        from kohakuterrarium.llm.profiles.api_keys import save_api_key

        save_api_key("glm-coding", "glm-key")
        assert get_default_model() == "glm-coding/glm-5.3"

    def test_upgrade_bare_default_via_alias(self):
        # 'gpt-5.5-or' is an alias -> (openrouter, gpt-5.5)
        assert _upgrade_bare_default("gpt-5.5-or") == "openrouter/gpt-5.5"

    def test_upgrade_bare_default_unknown_returns_empty(self):
        assert _upgrade_bare_default("not-a-model") == ""

    def test_upgrade_bare_default_prefers_provider_order(self):
        # bare 'gpt-5.6-sol' exists under codex/openai/openrouter; codex first
        assert _upgrade_bare_default("gpt-5.6-sol") == "codex/gpt-5.6-sol"

    def test_provider_default_models_point_at_real_presets(self):
        # every fallback entry must name an existing (provider, name)
        # preset — a stale entry here silently breaks default-model
        # selection for that provider (caught nowhere else).
        from kohakuterrarium.llm.profiles.resolve import _PROVIDER_DEFAULT_MODELS

        catalogue = presets_mod.get_all_presets()
        for provider, name in _PROVIDER_DEFAULT_MODELS:
            assert (
                provider,
                name,
            ) in catalogue, f"default entry ({provider}, {name}) not in preset view"


# ---------------------------------------------------------------------------
# _is_available
# ---------------------------------------------------------------------------


class TestIsAvailable:
    def test_empty_provider_not_available(self):
        assert _is_available("") is False

    def test_package_backend_with_own_login_is_available(self, tmp_path, monkeypatch):
        monkeypatch.setattr(sys, "path", list(sys.path))
        install_backend_package(tmp_path, "p", [echo_backend(credentials="external")])
        assert _is_available("echo") is True

    def test_package_backend_with_api_key_needs_a_key(self, tmp_path, monkeypatch):
        monkeypatch.setattr(sys, "path", list(sys.path))
        install_backend_package(tmp_path, "p", [echo_backend()])
        assert _is_available("echo") is False
        ak.save_api_key("echo", "k")
        assert _is_available("echo") is True

    @pytest.mark.parametrize(
        ("fields", "usable"),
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
        assert _is_available("mine") is usable
        with real_llm_providers():
            if usable:
                assert create_llm_from_profile_name("mine/m")
            else:
                with pytest.raises(ValueError, match="API key"):
                    create_llm_from_profile_name("mine/m")
        ak.save_api_key("mine", "k")
        assert _is_available("mine") is True

    def test_codex_unavailable_without_tokens(self):
        # CodexTokens.load stubbed to None
        assert _is_available("codex") is False

    def test_codex_available_with_tokens(self, monkeypatch):
        monkeypatch.setattr(
            CodexTokens, "load", classmethod(lambda cls, path=None: object())
        )
        assert _is_available("codex") is True

    def test_custom_codex_backend_available_via_api_key(self):
        # A codex (Responses-API) backend with a custom endpoint + key is
        # available even with no OAuth token (CodexTokens.load -> None).
        from kohakuterrarium.llm.profiles.api_keys import save_api_key
        from kohakuterrarium.llm.profiles.backends import save_yaml_store

        save_yaml_store(
            {
                "backends": {
                    "myresp": {
                        "backend_type": "codex",
                        "base_url": "https://my.host/v1",
                        "api_key_env": "MYRESP_KEY",
                    }
                }
            }
        )
        save_api_key("myresp", "sk-resp")
        assert _is_available("myresp") is True

    def test_provider_available_with_stored_key(self):
        from kohakuterrarium.llm.profiles.api_keys import save_api_key

        save_api_key("openai", "sk-openai")
        assert _is_available("openai") is True

    def test_provider_available_via_api_key_env(self, monkeypatch):
        monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-env")
        assert _is_available("openrouter") is True

    def test_new_coding_providers_available_via_keys(self, monkeypatch):
        from kohakuterrarium.llm.profiles.api_keys import save_api_key

        save_api_key("kimi-code", "sk-kimi")
        monkeypatch.setenv("GLM_CODING_API_KEY", "glm-env-key")
        assert _is_available("kimi-code") is True
        assert _is_available("glm-coding") is True

    def test_provider_unavailable_without_any_key(self):
        assert _is_available("gemini") is False

    def test_unknown_provider_not_available(self):
        assert _is_available("made-up-provider") is False


# ---------------------------------------------------------------------------
# Backend CRUD
# ---------------------------------------------------------------------------


class TestBackendCrud:
    def test_all_yaml_rewrites_preserve_subagent_models_profiles_and_backends(self):
        from kohakuterrarium.llm.profiles.backends import (
            load_yaml_store,
            save_yaml_store,
        )

        mapping = {
            "explore": "anthropic/worker@reasoning=high",
            "Reviewer": "raw-review-model",
        }
        child_models = {
            "default": "openrouter/cheap",
            "@biome/creatures/swe": "codex/gpt",
        }
        save_yaml_store(
            {
                "version": 3,
                "subagent_models": mapping,
                "child_models": child_models,
            }
        )

        save_backend(LLMBackend(name="proxy", backend_type="openai"))
        save_profile(LLMPreset(name="worker", model="m1", provider="proxy"))
        set_default_model("proxy/worker")
        save_backend(LLMBackend(name="spare", backend_type="openai"))
        assert delete_backend("spare")
        save_profile(LLMPreset(name="temporary", model="m2", provider="proxy"))
        assert delete_profile("temporary", provider="proxy") is True

        stored = load_yaml_store()
        assert stored["subagent_models"] == mapping
        assert stored["child_models"] == child_models
        assert stored["default_model"] == "proxy/worker"
        assert stored["backends"]["proxy"]["backend_type"] == "openai"
        assert stored["presets"]["proxy"]["worker"]["model"] == "m1"

    def test_save_then_load_custom_backend(self):
        backend = LLMBackend(
            name="my-proxy",
            backend_type="openai",
            base_url="http://proxy/v1",
            api_key_env="PROXY_KEY",
        )
        save_backend(backend)
        from kohakuterrarium.llm.profiles.backends import load_backends

        backends = load_backends()
        assert "my-proxy" in backends
        assert backends["my-proxy"].base_url == "http://proxy/v1"
        assert backends["my-proxy"].backend_type == "openai"

    def test_save_backend_normalizes_legacy_type(self):
        save_backend(LLMBackend(name="legacy", backend_type="codex-oauth"))
        from kohakuterrarium.llm.profiles.backends import load_backends

        assert load_backends()["legacy"].backend_type == "codex"

    def test_save_backend_rejects_unknown_type(self):
        with pytest.raises(ValueError, match="Unsupported backend_type"):
            save_backend(LLMBackend(name="bad", backend_type="grpc"))

    def test_delete_builtin_provider_rejected(self):
        with pytest.raises(ValueError, match="Cannot delete built-in provider"):
            delete_backend("codex")

    def test_delete_missing_backend_returns_false(self):
        assert delete_backend("never-existed") is None

    def test_delete_custom_backend_round_trip(self):
        save_backend(LLMBackend(name="temp", backend_type="openai"))
        from kohakuterrarium.llm.profiles.backends import load_backends

        assert "temp" in load_backends()
        assert delete_backend("temp") == DeletedProvider("temp")
        assert "temp" not in load_backends()


# ---------------------------------------------------------------------------
# Preset CRUD
# ---------------------------------------------------------------------------


class TestPresetCrud:
    def test_save_preset_requires_provider(self):
        with pytest.raises(ValueError, match="Preset provider is required"):
            save_profile(LLMPreset(name="p", model="m", provider=""))

    def test_save_preset_unknown_provider_rejected(self):
        with pytest.raises(ValueError, match="Provider not found: ghost"):
            save_profile(LLMPreset(name="p", model="m", provider="ghost"))

    def test_save_preset_then_resolvable(self):
        # 'openai' is a built-in provider
        save_profile(
            LLMPreset(name="my-gpt", model="gpt-x", provider="openai", max_context=123)
        )
        profile = get_profile("openai/my-gpt")
        assert profile is not None
        assert profile.model == "gpt-x"
        assert profile.max_context == 123

    def test_user_preset_overrides_builtin_same_key(self):
        # override the built-in (codex, gpt-6-sol) with a custom model id
        save_profile(
            LLMPreset(name="gpt-6-sol", model="custom-model", provider="codex")
        )
        profile = get_profile("codex/gpt-6-sol")
        assert profile.model == "custom-model"

    def test_delete_preset_by_provider(self):
        save_profile(LLMPreset(name="tmp", model="m", provider="openai"))
        assert get_profile("openai/tmp") is not None
        assert delete_profile("tmp", provider="openai") is True
        assert get_profile("openai/tmp") is None

    def test_delete_missing_preset_returns_false(self):
        assert delete_profile("nope", provider="openai") is False

    def test_delete_bare_name_ambiguous_returns_false(self):
        save_profile(LLMPreset(name="dup", model="m1", provider="openai"))
        save_profile(LLMPreset(name="dup", model="m2", provider="openrouter"))
        # bare name under two providers -> refuse to delete
        assert delete_profile("dup") is False
        # both still present
        assert get_profile("openai/dup") is not None
        assert get_profile("openrouter/dup") is not None

    def test_delete_bare_name_unique_succeeds(self):
        save_profile(LLMPreset(name="solo", model="m", provider="openai"))
        assert delete_profile("solo") is True


# ---------------------------------------------------------------------------
# load_profiles / list_all
# ---------------------------------------------------------------------------


class TestLoadProfilesAndListAll:
    def test_catalog_reuses_backends_and_availability_only_within_call(
        self, monkeypatch
    ):
        for i in range(12):
            save_profile(
                LLMPreset(name=f"custom-{i}", model=f"m-{i}", provider="openai")
            )
        backend_reads = []
        availability_reads = Counter()
        load = profiles_mod.load_backends
        available = profiles_mod._is_available

        def observed_backends(**kwargs):
            backend_reads.append(True)
            return load(**kwargs)

        def observed_available(provider, *args, **kwargs):
            availability_reads[provider] += 1
            return available(provider, *args, **kwargs)

        monkeypatch.setattr(profiles_mod, "load_backends", observed_backends)
        monkeypatch.setattr(profiles_mod, "_is_available", observed_available)
        first = list_all()
        assert len(backend_reads) == 1
        assert availability_reads == Counter({e["provider"]: 1 for e in first})
        assert not any(e["available"] for e in first if e["provider"] == "openai")

        save_profile(LLMPreset(name="custom-0", model="changed", provider="openai"))
        monkeypatch.setenv("OPENAI_API_KEY", "new-key")
        backend_reads.clear()
        availability_reads.clear()
        second = list_all()
        assert len(backend_reads) == 1
        assert availability_reads == Counter({e["provider"]: 1 for e in second})
        assert all(e["available"] for e in second if e["provider"] == "openai")
        assert next(e for e in second if e["name"] == "custom-0")["model"] == "changed"
        assert [(e["provider"], e["name"]) for e in second] == [
            (e["provider"], e["name"]) for e in first
        ]

    def test_load_profiles_empty_when_no_user_presets(self):
        assert load_profiles() == {}

    def test_load_profiles_resolves_user_preset(self):
        save_profile(LLMPreset(name="up", model="m", provider="openai"))
        profiles = load_profiles()
        assert ("openai", "up") in profiles
        assert profiles[("openai", "up")].model == "m"

    def test_list_all_includes_builtin_presets(self):
        entries = list_all()
        keys = {(e["provider"], e["name"]) for e in entries}
        assert ("codex", "gpt-6-sol") in keys
        assert ("codex", "gpt-5.4") not in keys
        assert ("openai", "gpt-5.4") in keys
        grok_names = {
            name for provider, name in keys if provider == "grok-subscription"
        }
        assert grok_names == {
            "grok-4.7-subscription",
            "grok-4.7-build-fast-subscription",
            "grok-4.6-subscription",
            "grok-4.5-subscription",
        }
        assert ("anthropic", "claude-opus-4.7") in keys

    def test_list_all_marks_user_source(self):
        save_profile(LLMPreset(name="mine", model="m", provider="openai"))
        entries = list_all()
        mine = [e for e in entries if e["name"] == "mine"]
        assert len(mine) == 1
        assert mine[0]["source"] == "user"

    def test_list_all_builtin_source_label(self):
        entries = list_all()
        codex = [
            e for e in entries if e["provider"] == "codex" and e["name"] == "gpt-6-sol"
        ]
        assert codex[0]["source"] == "preset"

    def test_list_all_availability_reflects_keys(self, monkeypatch):
        monkeypatch.setenv("OPENAI_API_KEY", "sk-openai")
        entries = list_all()
        openai_entry = next(
            e for e in entries if e["provider"] == "openai" and e["name"] == "gpt-5.4"
        )
        assert openai_entry["available"] is True
        gemini_entry = next(e for e in entries if e["provider"] == "gemini")
        assert gemini_entry["available"] is False

    def test_list_all_marks_default(self):
        set_default_model("codex/gpt-6-sol")
        entries = list_all()
        defaults = [e for e in entries if e["is_default"]]
        assert len(defaults) == 1
        assert (defaults[0]["provider"], defaults[0]["name"]) == ("codex", "gpt-6-sol")

    def test_list_all_user_preset_overrides_builtin_pair(self):
        # a user preset at (codex, gpt-6-sol) replaces the builtin entry
        save_profile(LLMPreset(name="gpt-6-sol", model="my-custom", provider="codex"))
        entries = list_all()
        codex_sol = [
            e for e in entries if e["provider"] == "codex" and e["name"] == "gpt-6-sol"
        ]
        # exactly one entry — the user one wins, builtin not duplicated
        assert len(codex_sol) == 1
        assert codex_sol[0]["source"] == "user"
        assert codex_sol[0]["model"] == "my-custom"

    def test_list_all_default_marking_handles_bare_default(self):
        # a legacy unqualified default falls back to name/model matching
        from kohakuterrarium.llm.profiles.backends import save_yaml_store

        save_yaml_store({"version": 3, "default_model": "gpt-5.5"})
        entries = list_all()
        # 'gpt-5.5' is a bare name shared across providers — every entry
        # with that name is flagged (documented bare-name fallback)
        gpt55 = [e for e in entries if e["is_default"]]
        assert gpt55
        assert all(e["name"] == "gpt-5.5" for e in gpt55)


# ---------------------------------------------------------------------------
# get_preset + _login_provider_for
# ---------------------------------------------------------------------------


class TestMiscHelpers:
    def test_get_preset_resolves_like_get_profile(self):
        from kohakuterrarium.llm.profiles.resolve import get_preset

        a = get_preset("codex/gpt-6-sol")
        b = get_profile("codex/gpt-6-sol")
        assert a.model == b.model
        assert a.provider == b.provider

    def test_login_provider_for_profile_with_provider(self):
        from kohakuterrarium.llm.profiles.resolve import _login_provider_for

        profile = get_profile("anthropic/claude-opus-4.7")
        assert _login_provider_for(profile) == "anthropic"

    def test_login_provider_for_dict_with_provider(self):
        from kohakuterrarium.llm.profiles.resolve import _login_provider_for

        assert _login_provider_for({"provider": "openrouter"}) == "openrouter"

    def test_login_provider_for_dict_infers_from_base_url(self):
        from kohakuterrarium.llm.profiles.resolve import _login_provider_for

        # no explicit provider -> legacy inference from base_url
        inferred = _login_provider_for({"base_url": "https://openrouter.ai/api/v1"})
        assert inferred == "openrouter"


# ---------------------------------------------------------------------------
# context=<n> selections and the informational context_window
# ---------------------------------------------------------------------------


class TestContextSelection:
    def test_any_preset_accepts_a_numeric_context(self):
        # openai/gpt-5.4 never had a context group or window.
        profile = get_profile("openai/gpt-5.4@context=150k")
        assert profile.max_context == 150_000
        assert profile.selected_variations == {"context": "150k"}

    def test_default_max_context_is_unchanged_without_a_selection(self):
        assert get_profile("codex/gpt-6.1-sol").max_context == 1_000_000
        assert get_profile("codex/gpt-6-astra").max_context == 1_000_000

    @pytest.mark.parametrize(
        "old,tokens", [("1m", 1_000_000), ("272k", 272_000), ("700k", 700_000)]
    )
    def test_removed_group_option_names_still_resolve(self, old, tokens):
        profile = get_profile(f"codex/gpt-6-astra@reasoning=max,context={old}")
        assert profile.max_context == tokens
        assert profile.reasoning_effort == "max"

    def test_a_retired_codex_mode_resolves_to_its_replacement(self):
        ultra = get_profile("codex/gpt-6-astra@reasoning=ultra")
        assert ultra.reasoning_effort == "max"
        assert profile_to_identifier(ultra) == "codex/gpt-6-astra@reasoning=max"
        assert get_profile("codex/gpt-6-astra@ultra").reasoning_effort == "max"
        persistent = get_profile("codex/gpt-6-astra@reasoning=persistent")
        assert persistent.reasoning_effort == "xhigh"
        assert profile_to_identifier(persistent) == "codex/gpt-6-astra"
        with pytest.raises(ValueError, match="Unknown variation option 'ultra'"):
            get_profile("openai/gpt-5.6-sol@reasoning=ultra")

    def test_old_shorthand_size_still_resolves(self):
        assert get_profile("codex/gpt-5.6-sol@1m").max_context == 1_000_000

    def test_combined_selection_round_trips_through_the_identifier(self):
        profile = get_profile("codex/gpt-6.1-sol@reasoning=high,context=500000")
        ident = profile_to_identifier(profile)
        assert ident == "codex/gpt-6.1-sol@context=500k,reasoning=high"
        again = get_profile(ident)
        assert (again.max_context, again.reasoning_effort) == (500_000, "high")
        assert profile_to_identifier(again) == ident

    def test_decimal_size_round_trips(self):
        ident = profile_to_identifier(get_profile("openai/gpt-5.6-sol@context=1.5m"))
        assert ident == "openai/gpt-5.6-sol@context=1500k"
        assert get_profile(ident).max_context == 1_500_000

    def test_invalid_context_raises(self):
        with pytest.raises(ValueError, match="Invalid context size 'lots'"):
            get_profile("codex/gpt-6-sol@context=lots")

    def test_controller_variation_selections_carry_context(self):
        profile = resolve_controller_llm(
            {
                "llm": "codex/gpt-6.1-sol",
                "variation_selections": {"context": "400k", "reasoning": "max"},
            }
        )
        assert profile.max_context == 400_000
        assert profile.reasoning_effort == "max"
        assert profile.selected_variations == {"context": "400k", "reasoning": "max"}

    def test_raw_model_selector_carries_context(self):
        profile = resolve_controller_llm(
            {"model": "gpt-6-sol@context=64k", "provider": "codex"}
        )
        assert profile.max_context == 64_000

    def test_context_window_is_resolved_but_never_caps(self):
        profile = get_profile("codex/gpt-6-astra@context=2m")
        assert profile.context_window == 1_000_000
        assert profile.max_context == 2_000_000

    def test_user_preset_context_window_round_trips_and_lists(self):
        save_profile(
            LLMPreset(
                name="wide",
                model="m",
                provider="openai",
                max_context=300_000,
                context_window=400_000,
            )
        )
        assert get_profile("openai/wide").context_window == 400_000
        entries = {(e["provider"], e["name"]): e for e in list_all()}
        assert entries[("openai", "wide")]["context_window"] == 400_000
        assert entries[("openai", "wide")]["max_context"] == 300_000
        assert entries[("codex", "gpt-6-astra")]["context_window"] == 1_000_000
        assert entries[("openai", "gpt-5.4")]["context_window"] is None

    def test_saving_a_profile_keeps_the_stored_context_window(self):
        save_profile(
            LLMPreset(name="kept", model="m", provider="openai", context_window=9000)
        )
        profile = get_profile("openai/kept")
        profile.max_context = 5000
        save_profile(profile)
        again = get_profile("openai/kept")
        assert (again.max_context, again.context_window) == (5000, 9000)

    @pytest.mark.parametrize(
        "field,value",
        [
            ("max_context", 0),
            ("max_output", -1),
            ("context_window", 0),
            ("context_window", "big"),
            ("variation_groups", {"g": {"o": {"model": "x"}}}),
            ("variation_groups", {"g": ["not", "a", "map"]}),
            ("extra_body", ["x"]),
            ("provider_native_tools", "image_gen"),
            ("context_aliases", {"long": 0}),
            ("context_aliases", ["long"]),
        ],
    )
    def test_invalid_preset_fields_are_rejected_on_save(self, field, value):
        preset = LLMPreset(name="bad", model="m", provider="openai")
        setattr(preset, field, value)
        with pytest.raises(ValueError):
            save_profile(preset)
        assert get_profile("openai/bad") is None


# ---------------------------------------------------------------------------
# Legacy ``context`` groups read as the numeric context
# ---------------------------------------------------------------------------

_CC_CONTEXT = {
    "200k": {"max_context": 200000},
    "400k": {"max_context": 400000},
    "700k": {"max_context": 700000},
    "1m": {"max_context": 1000000},
}


def _install_cc_package(monkeypatch, context=None):
    """A kt-claude-code-shaped package preset with a legacy context group."""
    presets_mod._all_presets_cache = None
    presets_mod._all_presets_key = None
    monkeypatch.setattr(
        presets_mod,
        "list_packages",
        lambda: [
            {
                "name": "kt-claude-code",
                "llm_presets": [
                    {
                        "name": "cc-opus",
                        "provider": "openai",
                        "model": "claude-opus",
                        "max_context": 200000,
                        "variation_groups": {
                            "context": context or _CC_CONTEXT,
                            "reasoning": {"high": {"reasoning_effort": "high"}},
                        },
                    }
                ],
            }
        ],
    )


class TestLegacyContextGroups:
    def test_package_preset_group_is_folded_into_numeric_context(self, monkeypatch):
        _install_cc_package(monkeypatch)
        assert get_profile("openai/cc-opus@context=1m").max_context == 1000000
        assert get_profile("openai/cc-opus@context=200k").max_context == 200000
        assert get_profile("openai/cc-opus@700k").max_context == 700000
        assert get_profile("openai/cc-opus@context=300k").max_context == 300000
        plain = get_profile("openai/cc-opus")
        assert (plain.max_context, plain.context_window) == (200000, 1000000)
        entry = next(e for e in list_all() if e["name"] == "cc-opus")
        assert entry["variation_groups"] == {
            "reasoning": {"high": {"reasoning_effort": "high"}}
        }
        assert entry["context_window"] == 1000000

    def test_group_numbers_win_and_identifiers_re_resolve(self, monkeypatch):
        _install_cc_package(
            monkeypatch,
            {"long": {"max_context": 900000}, "1m": {"max_context": 1048576}},
        )
        long = get_profile("openai/cc-opus@context=long")
        assert long.max_context == 900000
        remapped = get_profile("openai/cc-opus@1m")
        assert remapped.max_context == 1048576
        # A resumed session re-resolves the stored identifier to the same size.
        assert profile_to_identifier(long) == "openai/cc-opus@context=900k"
        assert get_profile(profile_to_identifier(long)).max_context == 900000
        assert get_profile(profile_to_identifier(remapped)).max_context == 1048576

    def test_mixed_context_group_keeps_its_named_options(self, monkeypatch):
        mixed = {"1m": {"max_context": 1000000, "extra_body.beta": "1m"}}
        _install_cc_package(monkeypatch, mixed)
        profile = get_profile("openai/cc-opus@context=1m")
        assert profile.extra_body == {"beta": "1m"}
        assert profile.context_window is None
        entry = next(e for e in list_all() if e["name"] == "cc-opus")
        assert entry["variation_groups"]["context"] == mixed

    def test_user_preset_file_keeps_its_group_across_saves(self):
        legacy = {
            "model": "m",
            "max_context": 200000,
            "max_output": 65536,
            "variation_groups": {
                "context": {"long": {"max_context": 900000}, **_CC_CONTEXT}
            },
        }
        save_yaml_store({"version": 3, "presets": {"openai": {"leg": legacy}}})
        assert get_profile("openai/leg@context=long").max_context == 900000
        assert get_profile("openai/leg").context_window == 1000000

        # Saving another preset leaves this one as the user wrote it.
        save_profile(LLMPreset(name="other", model="o", provider="openai"))
        stored = profiles_mod._load_yaml()["presets"]["openai"]["leg"]
        assert stored == legacy

        # Editing it through a resolved profile keeps the alias working.
        edited = get_profile("openai/leg")
        edited.max_output = 4096
        save_profile(edited)
        stored = profiles_mod._load_yaml()["presets"]["openai"]["leg"]
        assert stored["max_output"] == 4096
        assert stored["variation_groups"] == legacy["variation_groups"]
        assert get_profile("openai/leg@context=long").max_context == 900000
        entry = next(e for e in list_all() if e["name"] == "leg")
        assert entry["variation_groups"] == {}


class TestApiDialect:
    def test_precedence_inventory_and_round_trip(self):
        backend = LLMBackend(
            "team",
            "openai",
            "https://generativelanguage.googleapis.com/v1beta/openai/team/",
            api_key_env="TEAM_GEMINI",
            api_dialect="anthropic",
        )
        save_backend(backend)
        save_profile(LLMPreset("inherited", "m", "team"))
        save_profile(LLMPreset("override", "m", "team", api_dialect="generic"))

        inherited = get_profile("team/inherited")
        override = get_profile("team/override")
        assert inherited.api_dialect is None
        assert inherited.selected_api_dialect == "anthropic"
        assert override.selected_api_dialect == "generic"
        inventory = {e["name"]: e for e in list_all() if e["provider"] == "team"}
        assert inventory["inherited"]["api_dialect"] is None
        assert inventory["inherited"]["effective_api_dialect"] == "anthropic"
        assert inventory["override"]["api_dialect"] == "generic"
        assert inventory["override"]["effective_api_dialect"] == "generic"

        serialized = inherited.to_dict()
        assert "api_dialect" not in serialized
        rebuilt = LLMProfile.from_dict(inherited.name, serialized)
        assert rebuilt.selected_api_dialect == "anthropic"
        save_profile(rebuilt)
        override.api_dialect = None
        save_profile(override)
        stored = profiles_mod._load_yaml()
        assert stored["backends"]["team"]["api_dialect"] == "anthropic"
        assert "api_dialect" not in stored["presets"]["team"]["inherited"]
        assert stored["presets"]["team"]["override"]["api_dialect"] == "generic"

        backend.api_dialect = None
        save_backend(backend)
        restored = get_profile("team/inherited")
        assert restored.selected_api_dialect is None
        assert restored.base_url == backend.base_url
        assert restored.api_key_env == backend.api_key_env
        assert get_profile("team/override").selected_api_dialect == "generic"
        row = next(e for e in list_all() if e["name"] == "inherited")
        assert row["effective_api_dialect"] == "gemini"

    def test_omitted_edits_preserve_raw_dialect_and_explicit_null_clears(self):
        save_backend(LLMBackend("team", "openai", api_dialect="anthropic"))
        save_profile(LLMPreset("override", "old", "team", api_dialect="generic"))
        backend = LLMBackend("team", "openai", base_url="https://team.example/v1")
        preset = LLMPreset("override", "new", "team")

        save_backend(backend, preserve_api_dialect=True)
        save_profile(preset, preserve_api_dialect=True)
        updated = get_profile("team/override")
        assert updated.model == "new" and updated.base_url == backend.base_url
        assert updated.api_dialect == "generic"
        assert updated.backend_api_dialect == "anthropic"

        save_profile(preset)
        assert get_profile("team/override").selected_api_dialect == "anthropic"
        save_backend(backend)
        assert get_profile("team/override").selected_api_dialect is None

    @pytest.mark.parametrize("transport", ["anthropic", "codex"])
    def test_omitted_dialect_is_not_carried_to_native_transport(self, transport):
        save_backend(LLMBackend("team", "openai", api_dialect="gemini"))

        save_backend(LLMBackend("team", transport), preserve_api_dialect=True)

        saved = load_backends()["team"]
        assert saved.backend_type == transport
        assert saved.api_dialect is None
        with pytest.raises(ConfigError, match="api_dialect"):
            save_backend(LLMBackend("team", transport, api_dialect="gemini"))

    def test_fixed_backend_dialect_is_rejected_but_preset_override_works(self):
        with pytest.raises(ConfigError, match="fixed built-in provider"):
            save_backend(LLMBackend("gemini", "openai", api_dialect="generic"))
        save_profile(LLMPreset("override", "m", "gemini", api_dialect="generic"))
        assert get_profile("gemini/override").selected_api_dialect == "generic"

    def test_invalid_backend_change_cannot_rewrite_compatible_preset(
        self, isolated_llm_store
    ):
        backend = LLMBackend("team", "openai")
        save_backend(backend)
        save_profile(LLMPreset("override", "m", "team", api_dialect="generic"))
        path = isolated_llm_store["profiles_path"]
        original = path.read_bytes()
        backend.backend_type = "anthropic"
        with pytest.raises(ConfigError, match="api_dialect"):
            save_backend(backend, preserve_api_dialect=True)
        with pytest.raises(ConfigError, match="api_dialect"):
            save_profile(LLMPreset("override", "m", "anthropic", api_dialect="generic"))
        assert path.read_bytes() == original

    @pytest.mark.parametrize("value", [True, "", "unknown", "generic"])
    def test_bad_yaml_dialect_rejected_without_rewriting(
        self, value, isolated_llm_store
    ):
        save_yaml_store(
            {"presets": {"anthropic": {"bad": {"model": "m", "api_dialect": value}}}}
        )
        path = isolated_llm_store["profiles_path"]
        original = path.read_bytes()
        with pytest.raises(ConfigError, match="api_dialect"):
            load_presets()
        with pytest.raises(ConfigError, match="api_dialect"):
            set_default_model("openai/unchanged")
        assert path.read_bytes() == original
