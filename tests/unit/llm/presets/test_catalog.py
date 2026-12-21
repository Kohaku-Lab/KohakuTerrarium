"""Unit tests for ``llm/presets/catalog.py`` — built-in preset data + nested view.

Behavior-first: assert the exact contents/shape of the canonical preset
view, preset data integrity (every preset names a provider + model and
its variation_groups patch only allowed roots), and alias resolution.

``presets`` has module-global caches (``_all_presets_cache`` /
``_all_presets_key``); the ``reset_preset_caches`` fixture clears
them around each test so cache state never leaks.
"""

import shutil

import pytest

from kohakuterrarium.llm.presets import catalog as presets_mod
from kohakuterrarium.llm.presets.catalog import (
    PRESETS,
    get_all_presets,
    iter_all_presets,
    resolve_alias,
)
from kohakuterrarium.llm.presets.catalog import _canonical_entry
from kohakuterrarium.llm.presets.aliases import _CANONICAL_NAMES, ALIASES
from kohakuterrarium.llm.profiles.variations import (
    _ALLOWED_VARIATION_ROOTS,
    apply_variation_groups,
)


@pytest.fixture(autouse=True)
def reset_preset_caches():
    """Clear module-global preset caches before AND after each test."""
    presets_mod._all_presets_cache = None
    presets_mod._all_presets_key = None
    yield
    presets_mod._all_presets_cache = None
    presets_mod._all_presets_key = None


# ---------------------------------------------------------------------------
# _canonical_entry
# ---------------------------------------------------------------------------


class TestCanonicalEntry:
    def test_strips_provider_and_maps_canonical_name(self):
        result = _canonical_entry(
            "gpt-5.4-api", {"provider": "openai", "model": "gpt-5.4", "max_context": 1}
        )
        assert result == ("openai", "gpt-5.4", {"model": "gpt-5.4", "max_context": 1})

    def test_keeps_key_as_name_when_not_in_canonical_map(self):
        result = _canonical_entry("grok-4", {"provider": "openrouter", "model": "m"})
        assert result == ("openrouter", "grok-4", {"model": "m"})

    def test_missing_provider_returns_none(self):
        assert _canonical_entry("x", {"model": "m"}) is None

    def test_empty_provider_returns_none(self):
        assert _canonical_entry("x", {"provider": "", "model": "m"}) is None


# ---------------------------------------------------------------------------
# get_all_presets / iter_all_presets
# ---------------------------------------------------------------------------


class TestGetAllPresets:
    def test_keyed_by_provider_name_tuple(self):
        allp = get_all_presets()
        assert ("codex", "gpt-6-sol") in allp
        assert ("codex", "gpt-5.4") not in allp
        # the -api variant collapses to bare 'gpt-5.4' under openai
        assert ("openai", "gpt-5.4") in allp
        # the -or variant collapses to the bare name under openrouter
        assert ("openrouter", "gpt-5.5") in allp

    def test_entry_values_drop_the_provider_key(self):
        allp = get_all_presets()
        codex_entry = allp[("codex", "gpt-6-sol")]
        assert "provider" not in codex_entry
        assert codex_entry["model"] == "gpt-6-sol"
        assert codex_entry["max_context"] == 1_000_000

    def test_or_variant_has_distinct_model_id(self):
        allp = get_all_presets()
        assert allp[("openrouter", "gpt-6-sol")]["model"] == "openai/gpt-6-sol"
        assert allp[("codex", "gpt-6-sol")]["model"] == "gpt-6-sol"
        assert allp[("openrouter", "gpt-5.5")]["model"] == "openai/gpt-5.5"

    def test_result_is_cached(self):
        first = get_all_presets()
        second = get_all_presets()
        assert first is second

    def test_iter_all_presets_matches_get_all_presets(self):
        as_list = iter_all_presets()
        as_dict = get_all_presets()
        assert len(as_list) == len(as_dict)
        for provider, name, data in as_list:
            assert as_dict[(provider, name)] == data

    def test_every_builtin_preset_with_provider_is_present(self):
        allp = get_all_presets()
        for key, data in PRESETS.items():
            provider = data.get("provider")
            if not provider:
                continue
            canonical = _CANONICAL_NAMES.get(key, key)
            assert (provider, canonical) in allp


# ---------------------------------------------------------------------------
# resolve_alias
# ---------------------------------------------------------------------------


class TestResolveAlias:
    def test_short_friendly_alias(self):
        assert resolve_alias("opus") == ("anthropic", "claude-opus-5.5")
        assert resolve_alias("fable") == ("anthropic", "claude-fable-5.2")
        assert resolve_alias("sonnet") == ("anthropic", "claude-sonnet-5.5")
        assert resolve_alias("gpt6") == ("codex", "gpt-6-astra")
        assert resolve_alias("kimi-code") == ("kimi-code", "kimi-for-coding")
        assert resolve_alias("glm-coding") == ("glm-coding", "glm-5.3")

    def test_legacy_suffixed_alias(self):
        assert resolve_alias("gpt-5.4-or") == ("openrouter", "gpt-5.5")
        assert resolve_alias("claude-opus-4.6-direct") == (
            "anthropic",
            "claude-opus-4.8",
        )

    def test_unknown_name_returns_none(self):
        assert resolve_alias("not-an-alias") is None

    def test_canonical_name_is_not_an_alias(self):
        # a bare canonical name is NOT itself an alias entry
        assert resolve_alias("grok-4") is None


# ---------------------------------------------------------------------------
# PRESETS data integrity
# ---------------------------------------------------------------------------


class TestPresetsDataIntegrity:
    def test_every_preset_has_provider_and_model(self):
        for name, data in PRESETS.items():
            assert data.get("provider"), f"{name} missing provider"
            assert data.get("model"), f"{name} missing model"

    def test_every_preset_max_context_is_positive_int(self):
        for name, data in PRESETS.items():
            mc = data.get("max_context")
            assert isinstance(mc, int) and mc > 0, f"{name} bad max_context"

    def test_variation_group_patches_only_target_allowed_roots(self):
        # variations.py rejects patches outside _ALLOWED_VARIATION_ROOTS at
        # apply time — every built-in preset must already comply.
        for name, data in PRESETS.items():
            groups = data.get("variation_groups", {})
            for group_name, options in groups.items():
                for option_name, patch in options.items():
                    for path in patch:
                        root = path.split(".", 1)[0]
                        assert root in _ALLOWED_VARIATION_ROOTS, (
                            f"{name}/{group_name}/{option_name}: "
                            f"patch '{path}' targets disallowed root '{root}'"
                        )

    def test_canonical_names_map_to_real_preset_keys(self):
        # every key in _CANONICAL_NAMES must be a real PRESETS key
        for legacy_key in _CANONICAL_NAMES:
            assert legacy_key in PRESETS, f"{legacy_key} not in PRESETS"

    def test_aliases_resolve_to_existing_canonical_presets(self):
        # every alias target (provider, name) must exist in the nested view
        allp = get_all_presets()
        for alias, (provider, name) in ALIASES.items():
            assert (
                provider,
                name,
            ) in allp, f"alias '{alias}' -> ({provider}, {name}) not in preset view"

    def test_codex_presets_use_codex_provider(self):
        # the headline ChatGPT-subscription presets bind to the codex provider
        assert PRESETS["gpt-6-astra"]["provider"] == "codex"
        assert PRESETS["gpt-6-sol"]["provider"] == "codex"
        assert PRESETS["gpt-5.6-sol"]["provider"] == "codex"
        assert PRESETS["gpt-daybreak-blue-latest"]["provider"] == "codex"

    def test_daybreak_blue_uses_published_alias_metadata(self):
        preset = PRESETS["gpt-daybreak-blue-latest"]
        assert preset["provider"] == "codex"
        assert preset["model"] == "gpt-daybreak-blue-latest"
        assert preset["max_context"] == 1_000_000
        assert preset["max_output"] == 128_000
        assert preset["reasoning_effort"] == "medium"
        assert set(preset["variation_groups"]) == {"reasoning"}
        assert preset["context_window"] == 1_000_000
        assert "ultra" not in preset["variation_groups"]["reasoning"]
        assert "max" in preset["variation_groups"]["reasoning"]
        assert "websocket_mode" not in preset.get("extra_body", {})
        assert "access_programs" not in preset.get("extra_body", {})

        all_presets = get_all_presets()
        assert ("codex", "gpt-daybreak-blue-latest") in all_presets
        assert (
            all_presets[("codex", "gpt-daybreak-blue-latest")]["model"]
            == "gpt-daybreak-blue-latest"
        )

    def test_deleted_presets_are_not_advertised(self):
        all_presets = get_all_presets()
        for provider, names in {
            "codex": ("gpt-5.3-codex-spark", "gpt-5.4", "gpt-5.4-mini", "gpt-5.5"),
            "mimo": ("mimo-v2.5-pro", "mimo-v2.5"),
            "openrouter": ("mimo-v2.5-pro", "mimo-v2.5", "devstral-2"),
            "glm-coding": ("glm-5.2", "glm-5.2-1m"),
        }.items():
            for name in names:
                assert (provider, name) not in all_presets

    def test_deprecated_but_served_presets_remain_advertised(self):
        assert {
            ("openai", "gpt-5.4-nano"),
            ("openrouter", "glm-5.2"),
            ("openrouter", "codestral"),
            ("openrouter", "mistral-medium-3.5"),
            ("gemini", "gemini-4-argon"),
            ("gemini", "gemini-3.8-flash"),
            ("openrouter", "gemini-4-argon"),
            ("openrouter", "gemini-3.8-flash"),
            ("grok-subscription", "grok-4.7-build-fast-subscription"),
        } <= get_all_presets().keys()

    def test_ultra_is_gpt6_only(self):
        # ``ultra`` is a real wire value (Codex's ``ReasoningEffort`` serializes
        # it, nothing rewrites it to max), but only GPT-6 honours it. The 5.6
        # backend does not, so offering it there would only produce errors.
        astra = PRESETS["gpt-6-astra"]["variation_groups"]["reasoning"]
        assert astra["ultra"] == {"reasoning_effort": "ultra"}

        for name in ("gpt-5.6-sol", "gpt-5.6-terra", "gpt-5.6-luna"):
            group = PRESETS[name]["variation_groups"]["reasoning"]
            assert "ultra" not in group, name
            assert "max" in group, name

    def test_direct_api_routes_stop_at_max(self):
        # The Codex catalog is authoritative for the Codex backend only. No
        # OpenAI or OpenRouter source confirms ultra there, so those routes
        # keep their own groups and top out at max.
        for name in (
            "gpt-5.6-sol-api",
            "gpt-5.6-terra-api",
            "gpt-5.6-luna-api",
            "gpt-5.6-sol-or",
            "gpt-5.6-terra-or",
            "gpt-5.6-luna-or",
        ):
            group = PRESETS[name]["variation_groups"]["reasoning"]
            assert "ultra" not in group, name
            assert "max" in group, name

    def test_codex_context_defaults_and_windows(self):
        # ``max_context`` drives the compaction threshold, so it is behaviour,
        # not metadata. Any preset takes ``@context=<n>``, so no codex preset
        # carries a context group; ``context_window`` records the full window.
        assert PRESETS["gpt-6-astra"]["max_context"] == 1_000_000
        for name in ("gpt-5.6-sol", "gpt-5.6-terra", "gpt-5.6-luna"):
            assert PRESETS[name]["max_context"] == 400_000, name
        for name in (
            "gpt-6.1-sol",
            "gpt-6-sol",
            "gpt-6-luna",
            "gpt-6.2-sol",
            "gpt-6.2-astra",
            "gpt-6.1-terra",
        ):
            assert PRESETS[name]["max_context"] == 1_000_000, name

        for name, data in PRESETS.items():
            if data.get("provider") == "codex":
                assert "context" not in data.get("variation_groups", {}), name
        for name in (
            "gpt-6-astra",
            "gpt-6.1-sol",
            "gpt-6-sol",
            "gpt-6-luna",
            "gpt-daybreak-blue-latest",
            "gpt-5.6-sol",
            "gpt-5.6-terra",
            "gpt-5.6-luna",
        ):
            assert PRESETS[name]["context_window"] == 1_000_000, name

        # The direct-API routes keep their own, larger documented context.
        assert PRESETS["gpt-5.6-sol-api"]["max_context"] > 400_000

    def test_no_builtin_preset_offers_a_context_group(self):
        for key, data in get_all_presets().items():
            assert "context" not in data.get("variation_groups", {}), key
            window = data.get("context_window")
            assert window is None or (type(window) is int and window > 0), key

    def test_astra_mirrors_the_codex_catalog(self):
        # Codex catalog (codex-rs/models-manager/models.json), 2026-09:
        # slug gpt-6-astra, prefer_websockets, context 272k/872k, efforts
        # low..ultra, supported_in_api, visibility "hide" (rolled out but not
        # yet in the picker).
        preset = PRESETS["gpt-6-astra"]
        assert preset["provider"] == "codex"
        assert preset["model"] == "gpt-6-astra"
        assert preset["extra_body"]["websocket_mode"] is True
        assert set(preset["variation_groups"]) == {"reasoning", "speed"}

        # Same shape as the 5.6 flagship it sits above, with two differences:
        # GPT-6 defaults to the full window, and it is the only one that
        # honours the ultra effort.
        sol = PRESETS["gpt-5.6-sol"]
        assert preset["max_context"] == 1_000_000
        assert sol["max_context"] == 400_000
        assert preset["max_output"] == sol["max_output"]
        assert preset["context_window"] == sol["context_window"]
        assert set(preset["variation_groups"]["reasoning"]) == set(
            sol["variation_groups"]["reasoning"]
        ) | {"ultra"}

    def test_mode_group_is_direct_api_only(self):
        # ``reasoning.mode = standard | pro`` is a Responses-API knob. The
        # Codex OAuth backend rejects ``pro`` outright, so the codex routes
        # must not offer it.
        for name in (
            "gpt-5.6-sol-api",
            "gpt-5.6-terra-api",
            "gpt-5.6-luna-api",
            "gpt-5.6-sol-or",
            "gpt-5.6-terra-or",
            "gpt-5.6-luna-or",
        ):
            group = PRESETS[name]["variation_groups"]["mode"]
            assert set(group) == {"standard", "pro"}, name
            assert group["standard"] == {}, name

        for name in ("gpt-6-astra", "gpt-5.6-sol", "gpt-5.6-terra", "gpt-5.6-luna"):
            assert "mode" not in PRESETS[name]["variation_groups"], name

    def test_openai_direct_speed_group_mirrors_codex_fast_mode(self):
        # -api GPT presets expose fast mode via the priority service tier;
        # the mini/nano tiers do not support it (same rule as codex).
        for name in (
            "gpt-5.4-api",
            "gpt-5.5-api",
            "gpt-5.6-sol-api",
            "gpt-5.6-terra-api",
            "gpt-5.6-luna-api",
        ):
            group = PRESETS[name]["variation_groups"]["speed"]
            assert group["normal"] == {}, name
            assert group["fast"] == {"extra_body.service_tier": "priority"}, name
        for name in ("gpt-5.4-mini-api", "gpt-5.4-nano-api"):
            assert "speed" not in PRESETS[name]["variation_groups"], name

    def test_websocket_mode_default_on_codex_and_openai_direct(self):
        # Responses WebSocket mode is on for the routes that speak the
        # Responses API natively; OpenRouter has no such transport.
        ws_on = (
            "gpt-5.6-sol",
            "gpt-5.6-terra",
            "gpt-5.6-luna",
            "gpt-6-sol",
            "gpt-6-astra",
            "gpt-5.6-sol-api",
            "gpt-5.6-terra-api",
            "gpt-5.6-luna-api",
            "gpt-5.5-api",
            "gpt-5.4-api",
        )
        for name in ws_on:
            assert PRESETS[name]["extra_body"]["websocket_mode"] is True, name
        for name in ("gpt-5.6-sol-or", "gpt-5.5-or"):
            assert "websocket_mode" not in PRESETS[name].get("extra_body", {}), name

    def test_gpt56_mode_composes_with_reasoning_selection(self):
        # mode and effort patch sibling paths under extra_body.reasoning, so
        # a combined selector must merge instead of colliding.
        preset = PRESETS["gpt-5.6-sol-api"]
        patched = apply_variation_groups(
            preset,
            preset["variation_groups"],
            {"reasoning": "max", "mode": "pro"},
        )
        assert patched["extra_body"]["reasoning"]["mode"] == "pro"
        assert patched["extra_body"]["reasoning"]["effort"] == "max"
        # The default-mode option leaves the base preset byte-identical.
        untouched = apply_variation_groups(
            preset, preset["variation_groups"], {"mode": "standard"}
        )
        assert untouched == preset

    def test_anthropic_direct_presets_use_anthropic_provider(self):
        assert PRESETS["claude-opus-4.7"]["provider"] == "anthropic"
        assert PRESETS["claude-opus-4.7"]["model"] == "claude-opus-4-7"
        assert PRESETS["claude-opus-4.8"]["provider"] == "anthropic"
        assert PRESETS["claude-opus-4.8"]["model"] == "claude-opus-4-8"
        assert PRESETS["claude-fable-5"]["provider"] == "anthropic"
        assert PRESETS["claude-fable-5"]["model"] == "claude-fable-5"
        assert PRESETS["claude-sonnet-5"]["provider"] == "anthropic"
        assert PRESETS["claude-sonnet-5"]["model"] == "claude-sonnet-5"

    def test_kimi_code_direct_preset_uses_kimi_code_provider(self):
        preset = PRESETS["kimi-for-coding"]
        assert preset["provider"] == "kimi-code"
        assert preset["model"] == "kimi-for-coding"
        assert preset["max_context"] == 262144
        assert preset["max_output"] == 32768

    def test_glm_coding_direct_presets_use_supported_model_id_and_bearer_auth(self):
        expected = {
            "glm-5.3": ("glm-5.3", 262144, 131072),
            "glm-5.3-1m": ("glm-5.3", 1000000, 131072),
            "glm-5.3-flash": ("glm-5.3-flash", 262144, 131072),
            "glm-5.3-flash-1m": ("glm-5.3-flash", 1000000, 131072),
        }
        for name, (model, max_context, max_output) in expected.items():
            preset = PRESETS[name]
            assert preset["provider"] == "glm-coding"
            assert preset["model"] == model
            assert preset["max_context"] == max_context
            assert preset["max_output"] == max_output
            assert preset["extra_body"]["auth_as_bearer"] is True


# ---------------------------------------------------------------------------
# Package preset merging
# ---------------------------------------------------------------------------


class TestPackagePresetMerge:
    def test_package_preset_added_under_its_provider(self, monkeypatch):
        monkeypatch.setattr(
            presets_mod,
            "list_packages",
            lambda: [
                {
                    "name": "pkg-a",
                    "llm_presets": [
                        {
                            "name": "fancy-model",
                            "provider": "my-provider",
                            "model": "fancy-1",
                            "max_context": 5000,
                        }
                    ],
                }
            ],
        )
        allp = get_all_presets()
        assert ("my-provider", "fancy-model") in allp
        entry = allp[("my-provider", "fancy-model")]
        # provider + name stripped from the stored body
        assert entry == {"model": "fancy-1", "max_context": 5000}

    def test_package_preset_without_name_or_provider_skipped(self, monkeypatch):
        monkeypatch.setattr(
            presets_mod,
            "list_packages",
            lambda: [
                {
                    "name": "pkg-b",
                    "llm_presets": [
                        {"provider": "p", "model": "m"},  # no name
                        {"name": "n", "model": "m"},  # no provider
                        "not-a-dict",
                    ],
                }
            ],
        )
        allp = get_all_presets()
        # nothing from pkg-b made it in
        assert ("p", "n") not in allp

    def test_package_preset_does_not_override_builtin(self, monkeypatch):
        monkeypatch.setattr(
            presets_mod,
            "list_packages",
            lambda: [
                {
                    "name": "pkg-c",
                    "llm_presets": [
                        {
                            "name": "gpt-6-sol",
                            "provider": "codex",
                            "model": "HIJACKED",
                        }
                    ],
                }
            ],
        )
        allp = get_all_presets()
        assert allp[("codex", "gpt-6-sol")]["model"] == "gpt-6-sol"

    def test_duplicate_package_preset_first_wins(self, monkeypatch):
        monkeypatch.setattr(
            presets_mod,
            "list_packages",
            lambda: [
                {
                    "name": "pkg-d",
                    "llm_presets": [
                        {"name": "dupe", "provider": "px", "model": "first"},
                        {"name": "dupe", "provider": "px", "model": "second"},
                    ],
                }
            ],
        )
        allp = get_all_presets()
        assert allp[("px", "dupe")]["model"] == "first"

    def test_package_scan_failure_is_swallowed(self, monkeypatch):
        def _boom():
            raise RuntimeError("package scan exploded")

        monkeypatch.setattr(presets_mod, "list_packages", _boom)
        # built-in presets still resolve despite the package scan failing
        allp = get_all_presets()
        assert ("codex", "gpt-6-sol") in allp

    def test_cache_follows_the_installed_package_set(self, tmp_path, monkeypatch):
        monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
        packages = tmp_path / "packages"

        def install(name, preset, provider, model):
            (packages / name).mkdir(parents=True)
            (packages / name / "kohaku.yaml").write_text(
                f"name: {name}\nllm_presets:\n"
                f"  - {{name: {preset}, provider: {provider}, model: {model}}}\n"
            )

        install("a", "m1", "px", "one")
        first = get_all_presets()
        assert first[("px", "m1")]["model"] == "one"
        assert get_all_presets() is first
        install("b", "m2", "py", "two")
        assert get_all_presets()[("py", "m2")]["model"] == "two"
        shutil.rmtree(packages / "a")
        assert ("px", "m1") not in get_all_presets()


class TestAnthropicCacheLifetimeGroup:
    def test_every_direct_anthropic_preset_offers_both_lifetimes(self):
        direct = {n: d for n, d in PRESETS.items() if d.get("provider") == "anthropic"}
        assert direct
        for name, data in direct.items():
            assert data["variation_groups"]["cache"] == {
                "5m": {"extra_body.prompt_cache_ttl": "5m"},
                "1h": {"extra_body.prompt_cache_ttl": "1h"},
            }, name

    def test_no_other_provider_offers_it(self):
        for name, data in PRESETS.items():
            if data.get("provider") != "anthropic":
                assert "cache" not in data.get("variation_groups", {}), name
