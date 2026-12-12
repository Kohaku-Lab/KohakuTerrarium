"""Unit tests for ``llm/presets/drafts.py``: presets for discovered models.

Behavior-first: the exact draft each discovery shape produces, against the
real built-in catalog where the scenario is a real provider (Codex) and a
small explicit catalog where the scenario needs a specific sibling shape.
"""

import logging

import pytest

from kohakuterrarium.llm.discovery import DiscoveredModel
from kohakuterrarium.llm.presets.catalog import get_all_presets
from kohakuterrarium.llm.presets.drafts import (
    builtin_speed_groups,
    catalog_rows,
    draft_kind,
    draft_preset,
    model_family,
    nearest_sibling,
    suggest_drafts,
)
from kohakuterrarium.llm.presets.groups import (
    _OR_REASONING_GROUP_TOP_TOGGLE,
    _OR_REASONING_TOGGLE_GROUP,
)
from kohakuterrarium.llm.profiles.backend_registry import package_backend
from kohakuterrarium.llm.profiles.backends import load_yaml_store, save_yaml_store
from kohakuterrarium.llm.profiles.resolve import (
    create_preset,
    list_all,
    resolve_controller_llm,
    save_backend,
    save_profile,
)
from kohakuterrarium.llm.profiles.types import LLMBackend, LLMPreset

from tests.unit._fakes.package_backend import (
    install_harness_package,
    kt_home,  # noqa: F401
)

CODEX_LEVELS = ("low", "medium", "high", "xhigh", "max", "ultra")


class TestModelFamily:
    @pytest.mark.parametrize(
        "model,family,version",
        [
            ("gpt-6.2-sol", "gpt-*-sol", (6, 2)),
            ("gpt-6-astra", "gpt-*-astra", (6,)),
            ("claude-opus-5-5", "claude-opus-*", (5, 5)),
            ("claude-opus-5", "claude-opus-*", (5,)),
            ("anthropic/claude-opus-5.5", "anthropic/claude-opus-*", (5, 5)),
            ("x-ai/grok-4.7", "x-ai/grok-*", (4, 7)),
            ("deepseek/deepseek-v4.1-flash", "deepseek/deepseek-v*-flash", (4, 1)),
            ("qwen3.8-max", "qwen*-max", (3, 8)),
        ],
    )
    def test_strips_the_last_version(self, model, family, version):
        assert model_family(model) == (family, version)

    @pytest.mark.parametrize("model", ["gpt-4o", "gpt-oss-120b", "sonar", ""])
    def test_ids_without_a_bounded_version_have_no_family(self, model):
        assert model_family(model) is None


class TestNearestSibling:
    CATALOG = {
        ("p", "a"): {"model": "fam-5-x"},
        ("p", "b"): {"model": "fam-6.1-x"},
        ("p", "c"): {"model": "fam-7-x"},
        ("q", "d"): {"model": "fam-6.5-x"},
    }

    def test_highest_version_below_wins(self):
        assert nearest_sibling("p", "fam-6.4-x", self.CATALOG) == {"model": "fam-6.1-x"}

    def test_lowest_version_above_when_none_below(self):
        assert nearest_sibling("p", "fam-4-x", self.CATALOG) == {"model": "fam-5-x"}

    def test_other_providers_and_families_are_ignored(self):
        assert nearest_sibling("q", "fam-9-x", self.CATALOG) == {"model": "fam-6.5-x"}
        assert nearest_sibling("p", "other-6-x", self.CATALOG) is None
        assert nearest_sibling("p", "gpt-4o", self.CATALOG) is None


class TestDraftKind:
    @pytest.mark.parametrize(
        "backend_type,base_url,kind",
        [
            ("codex", "", "codex"),
            ("codex", "https://responses.example/v1", "codex"),
            ("openai", "https://api.openai.com/v1", "openai"),
            ("openai", "https://openrouter.ai/api/v1", "openrouter"),
            (
                "openai",
                "https://generativelanguage.googleapis.com/v1beta/openai/",
                "gemini",
            ),
            ("openai", "https://api.deepseek.com/v1", "deepseek"),
            ("openai", "https://vllm.local/v1", ""),
            ("anthropic", "https://api.anthropic.com", "anthropic"),
            ("anthropic", "https://api.kimi.com/coding/", ""),
            ("grok-subscription", "", "grok"),
            ("echo", "", ""),
        ],
    )
    def test_kind_follows_backend_and_endpoint(self, backend_type, base_url, kind):
        backend = LLMBackend(name="x", backend_type=backend_type, base_url=base_url)
        assert draft_kind(backend) == kind
        assert draft_kind(None) == ""


def _codex(model, levels=CODEX_LEVELS, **limits):
    return DiscoveredModel(model, reasoning_levels=tuple(levels), **limits)


class TestSiblingInheritance:
    def test_codex_model_inherits_the_nearest_family_preset(self):
        draft = draft_preset(
            "codex",
            _codex("gpt-6.3-sol", max_context=500000),
            "codex",
            get_all_presets(),
        )
        sibling = get_all_presets()[("codex", "gpt-6.2-sol")]
        assert draft["name"] == draft["model"] == "gpt-6.3-sol"
        assert draft["max_context"] == sibling["max_context"]
        assert draft["context_window"] == 500000
        assert draft["max_output"] == 128000
        assert draft["reasoning_effort"] == "medium"
        assert draft["extra_body"] == {"websocket_mode": True}
        groups = draft["variation_groups"]
        assert groups["reasoning"] == sibling["variation_groups"]["reasoning"]
        assert groups["speed"] == {"normal": {}, "fast": {"service_tier": "priority"}}
        assert "ultrafast" in sibling["variation_groups"]["speed"]
        assert "context" not in groups

    def test_reasoning_group_is_trimmed_to_reported_levels(self):
        draft = draft_preset(
            "codex", _codex("gpt-6.3-sol", ["low", "high"]), "codex", get_all_presets()
        )
        assert draft["variation_groups"]["reasoning"] == {
            "low": {"reasoning_effort": "low"},
            "high": {"reasoning_effort": "high"},
        }
        # medium is gone: the highest reported level below it is low.
        assert draft["reasoning_effort"] == "low"
        assert draft["variation_groups"]["speed"]

    def test_default_falls_back_to_first_reported_level(self):
        draft = draft_preset(
            "codex",
            _codex("gpt-6.3-sol", ["xhigh", "high"]),
            "codex",
            get_all_presets(),
        )
        assert draft["reasoning_effort"] == "xhigh"

    def test_sibling_without_ultra_does_not_gain_it(self):
        # gpt-6.1-terra's nearest codex sibling is the 5.6 terra (no ultra).
        catalog = {
            k: v
            for k, v in get_all_presets().items()
            if k != ("codex", "gpt-6.1-terra")
        }
        draft = draft_preset("codex", _codex("gpt-6.1-terra"), "codex", catalog)
        assert list(draft["variation_groups"]["reasoning"]) == [
            "low",
            "medium",
            "high",
            "xhigh",
            "max",
        ]
        assert draft["reasoning_effort"] == "xhigh"

    def test_extra_body_default_follows_the_trimmed_group(self):
        catalog = {
            ("openrouter", "vendor-2"): {
                "model": "vendor/model-2",
                "max_context": 400000,
                "max_output": 9000,
                "context_window": 400000,
                "extra_body": {"reasoning": {"enabled": True, "effort": "high"}},
                "provider_native_tools": [],
                "variation_groups": {
                    "reasoning": _OR_REASONING_GROUP_TOP_TOGGLE,
                    "context": {"1m": {"max_context": 1000000}},
                },
            }
        }
        model = DiscoveredModel(
            "vendor/model-3",
            max_context=800000,
            max_output=4000,
            reasoning_levels=("low", "medium"),
        )
        draft = draft_preset("openrouter", model, "openrouter", catalog)
        assert draft["name"] == "vendor-model-3"
        assert draft["variation_groups"] == {
            "reasoning": {
                "low": {"extra_body.reasoning.effort": "low"},
                "medium": {"extra_body.reasoning.effort": "medium"},
            }
        }
        assert draft["extra_body"] == {
            "reasoning": {"enabled": True, "effort": "medium"}
        }
        assert draft["provider_native_tools"] == []
        assert (draft["max_context"], draft["context_window"]) == (400000, 800000)
        # The provider's own output cap beats the sibling's.
        assert draft["max_output"] == 4000

    def test_group_whose_options_are_not_levels_is_kept(self):
        catalog = {
            ("openrouter", "t-1"): {
                "model": "t-1",
                "variation_groups": {"reasoning": _OR_REASONING_TOGGLE_GROUP},
            }
        }
        model = DiscoveredModel("t-2", reasoning_levels=("low",))
        draft = draft_preset("openrouter", model, "openrouter", catalog)
        assert draft["variation_groups"] == {"reasoning": _OR_REASONING_TOGGLE_GROUP}


class TestBuiltinReasoningFallback:
    @pytest.mark.parametrize(
        "model,group,key,forbidden",
        [
            ("gpt-6.2-astra", "reasoning", "ultra", "websocket_mode"),
            ("GOOGLE/GEMINI-4-ARGON", "reasoning", "low", "cache_control"),
            ("qwen3.8-max-2026-11-01", "reasoning", "high", "cache_control"),
            ("mimo-v2.5-pro", "thinking", "off", None),
        ],
    )
    def test_custom_drafts_reuse_all_families(self, model, group, key, forbidden):
        draft = draft_preset("custom", DiscoveredModel(model), "", get_all_presets())
        assert key in draft["variation_groups"][group]
        assert "reasoning_effort" not in draft
        if forbidden:
            assert forbidden not in draft.get("extra_body", {})

    def test_future_catalog_additions_and_reported_levels_priority(self):
        catalog = {
            ("openrouter", "m42"): {
                "model": "m42",
                "extra_body": {
                    "reasoning": {"effort": "high"},
                    "provider": {"order": ["x"]},
                    "transforms": ["middle-out"],
                },
                "variation_groups": {
                    "reasoning": {
                        "low": {"extra_body.reasoning.effort": "low"},
                        "high": {"extra_body.reasoning.effort": "high"},
                        "max": {"extra_body.reasoning.effort": "max"},
                    }
                },
            }
        }
        auto = draft_preset("custom", DiscoveredModel("m42"), "", catalog)
        assert list(auto["variation_groups"]["reasoning"]) == ["low", "high", "max"]
        assert auto["extra_body"] == {"reasoning": {"effort": "high"}}

        # Cross-protocol translation works for OpenRouter -> Codex & Anthropic.
        codex = draft_preset(
            "mp",
            DiscoveredModel("m42"),
            "codex",
            catalog,
            backend=LLMBackend("mp", "codex", "https://relay.example/v1"),
        )
        assert codex["reasoning_effort"] == "high"
        assert codex["variation_groups"]["reasoning"]["max"] == {
            "reasoning_effort": "max"
        }
        assert "extra_body" not in codex

        save_backend(LLMBackend("anth", "anthropic", "https://relay.example"))
        (anth,) = suggest_drafts("anth", [DiscoveredModel("google/gemini-4-carbon")])
        assert anth["extra_body"] == {"output_config": {"effort": "medium"}}
        assert anth["variation_groups"]["reasoning"]["high"] == {
            "extra_body.output_config.effort": "high"
        }

        # Reported /models levels win over builtin catalog inference.
        reported = draft_preset(
            "mp",
            DiscoveredModel("m42", reasoning_levels=("low", "medium")),
            "codex",
            catalog,
            backend=LLMBackend("mp", "codex", "https://relay.example/v1"),
        )
        assert list(reported["variation_groups"]["reasoning"]) == ["low", "medium"]

    def test_saved_alias_backfill_missing_provider_and_package_isolation(self):
        save_backend(LLMBackend("magic-pot", "codex", "https://relay.example/v1"))
        save_profile(
            LLMPreset(
                name="gpt-6-astra-custom",
                model="gpt-6-astra",
                provider="magic-pot",
                reasoning_effort="max",
            )
        )
        (row,) = catalog_rows("magic-pot", [DiscoveredModel("gpt-6-astra")])
        assert "ultra" in row["reasoning_levels"]
        assert row["preset"]["reasoning_effort"] == "max"
        entry = next(e for e in list_all() if e["name"] == "gpt-6-astra-custom")
        assert "ultra" in entry["variation_groups"]["reasoning"]
        # Default resolution keeps the user's saved reasoning_effort="max".
        assert (
            resolve_controller_llm({}, "magic-pot/gpt-6-astra-custom").reasoning_effort
            == "max"
        )
        assert (
            resolve_controller_llm(
                {}, "magic-pot/gpt-6-astra-custom@reasoning=high"
            ).reasoning_effort
            == "high"
        )

        # User preset whose provider is missing does not crash list_all().
        store = load_yaml_store()
        store.setdefault("presets", {})["deleted-prov"] = {
            "orphan": {"model": "gpt-6-astra"}
        }
        save_yaml_store(store)
        assert any(e["name"] == "orphan" and e["provider_missing"] for e in list_all())

        # Non-standard/package backend ignores foreign catalog entries cleanly.
        pkg_backend = LLMBackend("ext-pkg", "ext-pkg", "")
        assert (
            draft_preset(
                "ext-pkg",
                DiscoveredModel("gpt-6-astra"),
                "",
                get_all_presets(),
                backend=pkg_backend,
            ).get("variation_groups")
            is None
        )


class TestBuiltinSpeedFallback:
    @pytest.mark.parametrize("dialect", ["generic", "anthropic", "gemini"])
    def test_creating_a_discovered_preset_keeps_the_backend_dialect(self, dialect):
        save_backend(
            LLMBackend(
                "relay", "openai", "https://api.openai.com/v1", api_dialect=dialect
            )
        )
        preset, created = create_preset(
            DiscoveredModel("gpt-5.6-sol"), provider="relay"
        )
        assert created
        assert ("speed" in preset.variation_groups) == (dialect == "generic")
        assert "service_tier" not in preset.extra_body

    def test_unknown_models_do_not_scan_the_catalog_twice(self):
        class Catalog(dict):
            scans = 0

            def items(self):
                self.scans += 1
                return super().items()

        catalog = Catalog({("codex", "other"): {"model": "other"}})
        assert builtin_speed_groups("unknown-model", "codex", catalog) == {}
        assert catalog.scans == 1

    @pytest.mark.parametrize(
        "transport,model,path",
        [
            ("codex", "gpt-6-astra", "service_tier"),
            ("codex", "gpt-6-astra-2026-12-01", "service_tier"),
            ("openai", "gpt-5.6-sol", "extra_body.service_tier"),
        ],
    )
    def test_custom_drafts_offer_known_speed_without_enabling_it(
        self, transport, model, path
    ):
        backend = LLMBackend("relay", transport, "https://relay.example/v1")
        draft = draft_preset(
            "relay",
            DiscoveredModel(model, reasoning_levels=("high",)),
            draft_kind(backend),
            get_all_presets(),
            backend=backend,
        )
        expected = {"normal": {}, "fast": {path: "priority"}}
        if transport == "codex":
            expected["ultrafast"] = {path: "ultrafast"}
        assert draft["variation_groups"]["speed"] == expected
        assert "service_tier" not in draft
        assert "service_tier" not in draft.get("extra_body", {})

    @pytest.mark.parametrize(
        "model", ["gpt-6-astra", "gpt-6.1-sol", "gpt-6.2-astra", "gpt-6.2-sol"]
    )
    def test_ultrafast_reaches_custom_discovery_and_saved_presets(self, model):
        save_backend(LLMBackend("relay", "codex", "https://relay.example/v1"))
        (row,) = catalog_rows("relay", [DiscoveredModel(model)])
        assert row["preset"]["variation_groups"]["speed"]["ultrafast"] == {
            "service_tier": "ultrafast"
        }
        save_profile(LLMPreset("mine", model, "relay"))
        selected = resolve_controller_llm({}, "relay/mine@speed=ultrafast")
        assert selected.service_tier == "ultrafast"
        assert not resolve_controller_llm({}, "relay/mine").service_tier
        stored = load_yaml_store()["presets"]["relay"]["mine"]
        assert not stored.get("variation_groups")
        assert not stored.get("service_tier")

    @pytest.mark.parametrize("provider", ["codex", "relay"])
    def test_dated_supported_models_keep_ultrafast(self, provider):
        backend = LLMBackend(provider, "codex", "https://relay.example/v1")
        draft = draft_preset(
            provider,
            DiscoveredModel("gpt-6.2-sol-2026-12-01"),
            "codex",
            get_all_presets(),
            backend=backend,
        )
        assert draft["variation_groups"]["speed"]["ultrafast"] == {
            "service_tier": "ultrafast"
        }

    @pytest.mark.parametrize("provider", ["codex", "relay"])
    @pytest.mark.parametrize("model", ["gpt-6.3-astra", "gpt-6.8-astra", "gpt-6.8-sol"])
    def test_future_siblings_never_inherit_ultrafast(self, provider, model):
        backend = LLMBackend(provider, "codex", "https://relay.example/v1")
        draft = draft_preset(
            provider,
            DiscoveredModel(model),
            "codex",
            get_all_presets(),
            backend=backend,
        )
        assert "ultrafast" not in draft.get("variation_groups", {}).get("speed", {})

    def test_explicit_user_ultrafast_is_not_removed(self):
        save_backend(LLMBackend("relay", "codex", "https://relay.example/v1"))
        speed = {"ultrafast": {"service_tier": "ultrafast"}}
        save_profile(
            LLMPreset(
                "mine", "future-model", "relay", variation_groups={"speed": speed}
            )
        )
        (row,) = catalog_rows("relay", [DiscoveredModel("future-model")])
        assert row["preset"]["variation_groups"]["speed"] == speed
        assert (
            resolve_controller_llm({}, "relay/mine@speed=ultrafast").service_tier
            == "ultrafast"
        )

    @pytest.mark.parametrize("transport", ["codex", "openai"])
    def test_saved_custom_reasoning_and_tier_survive_speed_backfill(self, transport):
        model = "gpt-6-astra" if transport == "codex" else "gpt-5.6-sol"
        path = "service_tier" if transport == "codex" else "extra_body.service_tier"
        save_backend(LLMBackend("relay", transport, "https://relay.example/v1"))
        custom = {"my-effort": {"reasoning_effort": "high"}}
        save_profile(
            LLMPreset(
                "mine",
                model,
                "relay",
                reasoning_effort="high",
                service_tier="flex",
                extra_body={"keep": True},
                variation_groups={"reasoning": custom},
            )
        )
        row = next(entry for entry in list_all() if entry["provider"] == "relay")
        assert row["variation_groups"]["reasoning"] == custom
        assert row["variation_groups"]["speed"]["fast"] == {path: "priority"}
        (discovered,) = catalog_rows("relay", [DiscoveredModel(model)])
        assert discovered["preset"]["variation_groups"] == row["variation_groups"]
        default = resolve_controller_llm({}, "relay/mine")
        assert default.service_tier == "flex"
        assert default.extra_body == {"keep": True}
        fast = resolve_controller_llm({}, "relay/mine@speed=fast")
        assert fast.reasoning_effort == "high" and fast.extra_body["keep"] is True
        assert (
            fast.service_tier
            if transport == "codex"
            else fast.extra_body["service_tier"]
        ) == "priority"
        stored = load_yaml_store()["presets"]["relay"]["mine"]
        assert stored["variation_groups"] == {"reasoning": custom}

    def test_an_explicit_speed_group_is_never_replaced(self):
        save_backend(LLMBackend("relay", "codex", "https://relay.example/v1"))
        speed = {"cheap": {"service_tier": "flex"}}
        save_profile(
            LLMPreset("mine", "gpt-6-astra", "relay", variation_groups={"speed": speed})
        )
        row = next(entry for entry in list_all() if entry["provider"] == "relay")
        assert row["variation_groups"]["speed"] == speed
        assert (
            resolve_controller_llm({}, "relay/mine@speed=cheap").service_tier == "flex"
        )

    @pytest.mark.parametrize(
        "transport,url,model,dialect",
        [
            ("codex", "https://relay.example/v1", "unknown-model", None),
            ("openai", "https://relay.example/v1", "gpt-6-astra", None),
            ("codex", "https://relay.example/v1", "gpt-5.6-sol-api", None),
            ("anthropic", "https://api.anthropic.com", "gpt-6-astra", None),
            ("openai", "https://api.anthropic.com", "gpt-5.6-sol", None),
            ("openai", "https://openrouter.ai/api/v1", "gpt-5.6-sol", None),
            ("openai", "https://relay.example/v1", "gpt-5.6-sol", "anthropic"),
            ("openai", "https://relay.example/v1", "gpt-5.6-sol", "gemini"),
        ],
    )
    def test_unknown_models_and_other_protocols_gain_no_speed(
        self, transport, url, model, dialect
    ):
        backend = LLMBackend("relay", transport, url, api_dialect=dialect)
        save_backend(backend)
        draft = draft_preset(
            "relay",
            DiscoveredModel(model),
            draft_kind(backend),
            get_all_presets(),
            backend=backend,
        )
        assert "speed" not in draft.get("variation_groups", {})
        save_profile(LLMPreset("mine", model, "relay"))
        row = next(entry for entry in list_all() if entry["provider"] == "relay")
        assert "speed" not in row["variation_groups"]

    def test_preset_dialect_override_blocks_speed_backfill(self):
        save_backend(LLMBackend("relay", "openai", "https://relay.example/v1"))
        save_profile(LLMPreset("mine", "gpt-5.6-sol", "relay", api_dialect="anthropic"))
        row = next(entry for entry in list_all() if entry["provider"] == "relay")
        assert "speed" not in row["variation_groups"]
        (discovered,) = catalog_rows("relay", [DiscoveredModel("gpt-5.6-sol")])
        assert "speed" not in discovered["preset"].get("variation_groups", {})


class TestReasoningGroupsWithoutSibling:
    @pytest.mark.parametrize(
        "kind,group,patch",
        [
            ("codex", "reasoning", {"reasoning_effort": "high"}),
            ("openai", "reasoning", {"extra_body.reasoning.effort": "high"}),
            ("openrouter", "reasoning", {"extra_body.reasoning.effort": "high"}),
            ("anthropic", "reasoning", {"extra_body.output_config.effort": "high"}),
            ("grok", "reasoning", {"extra_body.reasoning.effort": "high"}),
            ("deepseek", "reasoning", {"extra_body.reasoning_effort": "high"}),
            ("opencode-go", "reasoning", {"extra_body.reasoning_effort": "high"}),
            (
                "gemini",
                "thinking",
                {"extra_body.extra_body.google.thinking_config.thinking_level": "HIGH"},
            ),
        ],
    )
    def test_reported_levels_become_the_kind_group(self, kind, group, patch):
        model = DiscoveredModel("solo-model", reasoning_levels=("low", "high"))
        draft = draft_preset("prov", model, kind, {})
        options = draft["variation_groups"][group]
        assert list(options) == ["low", "high"]
        assert options["high"] == patch

    def test_codex_without_medium_defaults_to_first_reported(self):
        model = DiscoveredModel("solo", reasoning_levels=("high", "xhigh"))
        assert draft_preset("codex", model, "codex", {})["reasoning_effort"] == "high"
        model = DiscoveredModel("solo", reasoning_levels=("low", "medium"))
        assert draft_preset("codex", model, "codex", {})["reasoning_effort"] == "medium"

    @pytest.mark.parametrize("kind", ["", "qwen", "mimo", "package"])
    def test_unknown_wire_field_adds_no_group(self, kind):
        model = DiscoveredModel("solo", reasoning_levels=("low", "high"))
        draft = draft_preset("prov", model, kind, {})
        assert "variation_groups" not in draft
        assert "reasoning_effort" not in draft

    def test_no_reported_levels_adds_no_group(self):
        draft = draft_preset("codex", DiscoveredModel("solo"), "codex", {})
        assert draft == {"provider": "codex", "name": "solo", "model": "solo"}

    def test_reported_limits_fill_the_bare_draft(self):
        model = DiscoveredModel("solo", max_context=64000, max_output=8000)
        assert draft_preset("x", model, "", {}) == {
            "provider": "x",
            "name": "solo",
            "model": "solo",
            "max_context": 64000,
            "max_output": 8000,
            "context_window": 64000,
        }


class TestDatedSnapshots:
    def test_snapshot_inherits_its_base_preset(self):
        catalog = {
            ("p", "team"): {
                "model": "team",
                "max_context": 64000,
                "max_output": 4000,
                "reasoning_effort": "high",
                "variation_groups": {
                    "reasoning": {
                        "low": {"reasoning_effort": "low"},
                        "high": {"reasoning_effort": "high"},
                    },
                    "speed": {"fast": {"service_tier": "priority"}},
                },
            }
        }
        draft = draft_preset("p", DiscoveredModel("team-2026-11-01"), "", catalog)
        assert (draft["max_context"], draft["max_output"]) == (64000, 4000)
        assert draft["reasoning_effort"] == "high"
        assert set(draft["variation_groups"]) == {"reasoning", "speed"}

    def test_snapshot_reported_levels_trim_the_inherited_group(self):
        catalog = {
            ("p", "team"): {
                "model": "team",
                "reasoning_effort": "high",
                "variation_groups": {
                    "reasoning": {
                        "low": {"reasoning_effort": "low"},
                        "high": {"reasoning_effort": "high"},
                    }
                },
            }
        }
        model = DiscoveredModel("team-20261101", reasoning_levels=("low",))
        draft = draft_preset("p", model, "", catalog)
        assert list(draft["variation_groups"]["reasoning"]) == ["low"]
        assert draft["reasoning_effort"] == "low"

    def test_snapshot_without_a_base_preset_uses_the_kind_group(self):
        catalog = {("p", "other"): {"model": "other", "max_context": 64000}}
        model = DiscoveredModel("team-2026-11-01", reasoning_levels=("low",))
        draft = draft_preset("p", model, "deepseek", catalog)
        assert "max_context" not in draft
        assert draft["variation_groups"] == {
            "reasoning": {"low": {"extra_body.reasoning_effort": "low"}}
        }


class TestPackageSuggestions:
    SIBLING = {
        ("echo", "m-1"): {
            "model": "m-1",
            "max_context": 50000,
            "reasoning_effort": "high",
            "variation_groups": {
                "reasoning": {
                    "low": {"reasoning_effort": "low"},
                    "high": {"reasoning_effort": "high"},
                }
            },
        }
    }

    def test_package_fields_win_over_inferred_ones(self):
        model = DiscoveredModel(
            "m-2",
            max_context=90000,
            preset={
                "max_context": 70000,
                "reasoning_effort": "low",
                "variation_groups": {"mode": {"pro": {"extra_body.mode": "pro"}}},
                "unknown_field": 1,
            },
        )
        draft = draft_preset("echo", model, "package", self.SIBLING)
        assert draft["max_context"] == 70000
        assert draft["context_window"] == 90000
        assert draft["reasoning_effort"] == "low"
        assert draft["variation_groups"] == {
            "mode": {"pro": {"extra_body.mode": "pro"}}
        }
        assert "unknown_field" not in draft

    def test_legacy_context_group_in_a_suggestion_is_folded(self):
        legacy = {
            "context": {
                "200k": {"max_context": 200000},
                "long": {"max_context": 1000000},
            },
            "mode": {"pro": {"extra_body.mode": "pro"}},
        }
        reported = DiscoveredModel(
            "m-2", max_context=90000, preset={"variation_groups": legacy}
        )
        draft = draft_preset("echo", reported, "package", self.SIBLING)
        assert draft["variation_groups"] == {"mode": legacy["mode"]}
        assert draft["context_window"] == 90000
        assert draft["context_aliases"] == {"long": 1000000}

        unreported = DiscoveredModel(
            "m-2", preset={"variation_groups": {"context": legacy["context"]}}
        )
        draft = draft_preset("echo", unreported, "", {})
        assert "variation_groups" not in draft
        assert draft["context_window"] == 1000000

    def test_existing_package_preset_draft_has_no_legacy_group(self):
        catalog = {
            ("echo", "cc"): {
                "model": "m-2",
                "variation_groups": {"context": {"1m": {"max_context": 1000000}}},
            }
        }
        draft = draft_preset("echo", DiscoveredModel("m-2"), "", catalog)
        assert "variation_groups" not in draft
        assert draft["context_window"] == 1000000

    @pytest.mark.parametrize(
        "preset",
        [
            {"variation_groups": {"g": {"o": {"model": "other"}}}},
            {"max_output": "lots"},
            {"context_window": -1},
            {"extra_body": "not-a-map"},
            "not-a-dict",
        ],
    )
    def test_invalid_package_draft_is_dropped_with_a_warning(self, preset, caplog):
        model = DiscoveredModel("m-2", max_context=90000, preset=preset)
        with caplog.at_level(logging.WARNING):
            draft = draft_preset("echo", model, "package", self.SIBLING)
        assert draft == draft_preset(
            "echo", DiscoveredModel("m-2", max_context=90000), "package", self.SIBLING
        )
        assert draft["reasoning_effort"] == "high"
        assert "package preset" in caplog.text.lower()


class TestCatalogRowsAndSaved:
    def test_rows_report_existing_presets_levels_and_window(self):
        save_profile(
            LLMPreset(
                name="mine", model="gpt-9-mine", provider="codex", max_context=1234
            )
        )
        models = [
            _codex("gpt-6.1-sol", max_context=500000),
            _codex("gpt-9-mine"),
            DiscoveredModel("brand-new", max_context=None),
        ]
        rows = catalog_rows("codex", models)
        builtin, saved, new = rows
        assert builtin["has_preset"] is True
        assert builtin["id"] == "gpt-6.1-sol"
        assert builtin["reasoning_levels"] == list(CODEX_LEVELS)
        assert builtin["context_window"] == 500000
        # An existing preset is mirrored, not re-inferred.
        assert builtin["preset"]["name"] == "gpt-6.1-sol"
        assert builtin["preset"]["max_context"] == 272000
        assert builtin["preset"]["context_window"] == 1000000
        assert saved["has_preset"] is True
        assert saved["preset"]["max_context"] == 1234
        assert new["has_preset"] is False
        assert new["context_window"] is None
        assert new["reasoning_levels"] == []
        assert new["preset"] == {
            "provider": "codex",
            "name": "brand-new",
            "model": "brand-new",
        }

    def test_rows_carry_the_backend_exclusivity(self, kt_home):
        install_harness_package(
            kt_home, with_provider=True, exclusive_models=True, model_discovery=True
        )
        class_id = package_backend("fakeh").creature_class
        [row] = catalog_rows("fakeh", [DiscoveredModel("m7")])
        assert row["exclusive_to"] == class_id
        [plain] = catalog_rows("codex", [_codex("gpt-6.1-sol")])
        assert plain["exclusive_to"] is None

    def test_suggest_drafts_uses_the_backend_kind(self):
        save_backend(
            LLMBackend(
                name="ds2",
                backend_type="openai",
                base_url="https://api.deepseek.com/v1",
            )
        )
        (draft,) = suggest_drafts(
            "ds2", [DiscoveredModel("ds-x", reasoning_levels=("high",))]
        )
        assert draft["variation_groups"] == {
            "reasoning": {"high": {"extra_body.reasoning_effort": "high"}}
        }
