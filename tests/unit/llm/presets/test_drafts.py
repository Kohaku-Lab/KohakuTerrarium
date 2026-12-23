"""Unit tests for ``llm/presets/drafts.py``: presets for discovered models.

Behavior-first: the exact draft each discovery shape produces, against the
real built-in catalog where the scenario is a real provider (Codex) and a
small explicit catalog where the scenario needs a specific sibling shape.
"""

import json
import logging

import pytest

from kohakuterrarium.llm.discovery import DiscoveredModel
from kohakuterrarium.llm.presets.catalog import get_all_presets
from kohakuterrarium.llm.presets.drafts import (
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

CODEX_LEVELS = ("low", "medium", "high", "xhigh", "max")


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
        # The window never shrinks below the sibling's context_window.
        assert draft["context_window"] == 1_000_000
        assert draft["max_output"] == 128000
        assert draft["reasoning_effort"] == "medium"
        assert draft["extra_body"] == {"websocket_mode": True}
        assert draft["variation_groups"] == sibling["variation_groups"]
        assert "context" not in draft["variation_groups"]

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

    def test_sibling_without_ultra_appends_the_reported_level(self):
        # gpt-6.1-terra's nearest codex sibling is the 5.6 terra (no ultra),
        # but the endpoint reported ultra: it is appended with the sibling's
        # wire shape instead of being dropped.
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
        assert draft["variation_groups"]["reasoning"]["max"] == {
            "reasoning_effort": "max"
        }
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

    def test_a_switch_of_the_sibling_stands_for_a_reported_none(self):
        catalog = {
            ("openrouter", "s-1"): {
                "model": "s-1",
                "variation_groups": {"reasoning": _OR_REASONING_GROUP_TOP_TOGGLE},
            }
        }
        model = DiscoveredModel("s-2", reasoning_levels=("none", "minimal", "high"))
        draft = draft_preset("openrouter", model, "openrouter", catalog)
        assert draft["variation_groups"]["reasoning"] == {
            "off": {"extra_body.reasoning.enabled": False},
            "minimal": {"extra_body.reasoning.effort": "minimal"},
            "high": {"extra_body.reasoning.effort": "high"},
        }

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
            ("gpt-6.2-astra", "reasoning", "max", "websocket_mode"),
            ("GOOGLE/GEMINI-4-ARGON", "reasoning", "low", "cache_control"),
            ("qwen3.8-max-2026-11-01", "reasoning", "high", "cache_control"),
            ("mimo-v2.6-flash", "thinking", "off", None),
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
        assert "xhigh" in row["reasoning_levels"]
        assert row["preset"]["reasoning_effort"] == "max"
        entry = next(e for e in list_all() if e["name"] == "gpt-6-astra-custom")
        assert "xhigh" in entry["variation_groups"]["reasoning"]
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
        assert builtin["preset"]["max_context"] == 1_000_000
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

    def test_custom_openai_relay_keeps_reported_levels(self):
        """A custom OpenAI-compatible relay maps levels to the chat shape.

        The draft kind for a relay is "" (no catalog kind), yet the endpoint
        reports reasoning levels; they must become the same
        ``extra_body.reasoning.effort`` group the builtin inference emits
        for such backends, not be dropped.
        """
        save_backend(
            LLMBackend(
                name="relay",
                backend_type="openai",
                base_url="https://relay.example/v1",
            )
        )
        (draft,) = suggest_drafts(
            "relay",
            [DiscoveredModel("m1", reasoning_levels=("low", "high"))],
        )
        assert draft["variation_groups"] == {
            "reasoning": {
                "low": {"extra_body.reasoning.effort": "low"},
                "high": {"extra_body.reasoning.effort": "high"},
            }
        }

    def test_custom_anthropic_relay_still_drops_reported_levels(self):
        """Anthropic relays keep the pre-existing behavior: no inferred group.

        The wire kind is "" and the backend is anthropic, so reported levels
        do not map onto a known request shape and are dropped, exactly as
        before the custom-openai mapping was added.
        """
        save_backend(
            LLMBackend(
                name="arelay",
                backend_type="anthropic",
                base_url="https://arelay.example",
            )
        )
        (draft,) = suggest_drafts(
            "arelay",
            [DiscoveredModel("claude-x", reasoning_levels=("low", "high"))],
        )
        assert draft.get("variation_groups") in (None, {})
        assert draft.get("extra_body") is None

    def test_known_kind_drafts_are_unaffected_by_wire_kind(self):
        """Known catalog kinds keep their own templates.

        deepseek and codex backends route through their own kinds even though
        the custom-openai mapping exists for kind "".
        """
        save_backend(
            LLMBackend(
                name="ds3",
                backend_type="openai",
                base_url="https://api.deepseek.com/v1",
            )
        )
        (deepseek_draft,) = suggest_drafts(
            "ds3", [DiscoveredModel("dsv4", reasoning_levels=("high",))]
        )
        assert deepseek_draft["variation_groups"] == {
            "reasoning": {"high": {"extra_body.reasoning_effort": "high"}}
        }

        save_backend(
            LLMBackend(
                name="cx",
                backend_type="codex",
                base_url="https://relay.example/v1",
            )
        )
        (codex_draft,) = suggest_drafts(
            "cx", [DiscoveredModel("m2", reasoning_levels=("low", "high"))]
        )
        assert codex_draft["variation_groups"] == {
            "reasoning": {
                "low": {"reasoning_effort": "low"},
                "high": {"reasoning_effort": "high"},
            }
        }
        assert codex_draft["reasoning_effort"] == "low"

    def test_sibling_group_is_not_trimmed_by_registry_levels(self):
        """A catalog sibling keeps its group when levels come from models.dev.

        A relay bound to the ``openai`` provider name has builtin catalog
        siblings (draft kind ""), so the sibling branch runs; registry-sourced
        levels must not trim the richer builtin group, while endpoint-reported
        levels still do.
        """
        save_backend(
            LLMBackend(
                name="openai",
                backend_type="openai",
                base_url="https://relay.example/v1",
            )
        )
        registry_model = DiscoveredModel(
            "gpt-5.6-luna-2026-08-15",
            reasoning_levels=("low", "high"),
            registry_fields=frozenset({"reasoning_levels"}),
        )
        (draft,) = suggest_drafts("openai", [registry_model])
        groups = draft["variation_groups"]["reasoning"]
        assert set(groups) >= {"none", "low", "medium", "high", "xhigh", "max"}

        endpoint_model = DiscoveredModel(
            "gpt-5.6-luna-2026-08-15",
            reasoning_levels=("low", "high"),
        )
        (endpoint_draft,) = suggest_drafts("openai", [endpoint_model])
        assert set(endpoint_draft["variation_groups"]["reasoning"]) == {
            "low",
            "high",
        }

    def test_catalog_rows_show_the_draft_levels_for_registry_levels(self):
        """The picker lists the levels the draft will use, not the registry's."""
        save_backend(
            LLMBackend(
                name="rows-relay",
                backend_type="openai",
                base_url="https://relay.example/v1",
            )
        )
        model = DiscoveredModel(
            "gpt-6.2-astra",
            max_context=922000,
            reasoning_levels=("weird",),
            registry_fields=frozenset({"reasoning_levels", "max_context"}),
        )
        (row,) = catalog_rows("rows-relay", [model])
        draft_levels = list(row["preset"]["variation_groups"]["reasoning"])
        assert row["reasoning_levels"] == draft_levels
        assert "weird" not in row["reasoning_levels"]
        assert row["registry_fields"] == ["max_context", "reasoning_levels"]
        json.dumps(row)

    def test_catalog_rows_list_latest_facts_for_saved_models(self):
        """A saved preset keeps its identity, but the row lists current facts."""
        save_backend(
            LLMBackend(
                name="rows-saved",
                backend_type="openai",
                base_url="https://relay.example/v1",
            )
        )
        save_profile(
            LLMPreset(
                name="fresh-model-old",
                model="fresh-model",
                provider="rows-saved",
                max_context=128000,
                temperature=0.3,
                variation_groups={
                    "reasoning": {"low": {"extra_body.reasoning.effort": "low"}},
                    "mine": {"a": {"temperature": 0.1}},
                },
            )
        )
        model = DiscoveredModel(
            "fresh-model",
            max_context=1_048_576,
            max_output=65_536,
            reasoning_levels=("low", "high", "max"),
            registry_fields=frozenset(
                {"reasoning_levels", "max_context", "max_output"}
            ),
        )
        (row,) = catalog_rows("rows-saved", [model])
        assert row["has_preset"] is True
        assert row["preset"]["name"] == "fresh-model-old"
        assert row["preset"]["max_context"] == 128000
        assert row["context_window"] == 1_048_576
        assert row["reasoning_levels"] == ["low", "high", "max"]
        latest = row["latest_preset"]
        assert latest["name"] == "fresh-model-old"
        assert latest["provider"] == "rows-saved"
        assert latest["max_context"] == latest["context_window"] == 1_048_576
        assert latest["max_output"] == 65_536
        assert latest["temperature"] == 0.3
        groups = latest["variation_groups"]
        assert list(groups["reasoning"]) == ["low", "high", "max"]
        assert groups["mine"] == {"a": {"temperature": 0.1}}
        json.dumps(row)

        # Once saved with those facts, the row has nothing newer to offer.
        save_profile(LLMPreset.from_dict("fresh-model-old", latest))
        (row,) = catalog_rows("rows-saved", [model])
        assert "latest_preset" not in row

    def test_catalog_rows_leave_saved_aliases_to_the_user(self):
        """Several saved aliases of one model get no refreshed preset."""
        save_backend(
            LLMBackend(
                name="rows-alias",
                backend_type="openai",
                base_url="https://relay.example/v1",
            )
        )
        for name in ("alias-a", "alias-b"):
            save_profile(
                LLMPreset(
                    name=name,
                    model="aliased",
                    provider="rows-alias",
                    max_context=128000,
                )
            )
        model = DiscoveredModel(
            "aliased",
            max_context=1_048_576,
            registry_fields=frozenset({"max_context"}),
        )
        (row,) = catalog_rows("rows-alias", [model])
        assert row["preset_choices"] == ["alias-a", "alias-b"]
        assert "latest_preset" not in row

    def test_codex_catalog_row_draft_follows_reported_default_and_levels(self):
        """A discovered GPT-6.3 Astra gets the catalog's own levels and default.

        No shipped preset exists for 6.3: the 6.2 sibling supplies the family
        fields (speed group, websocket_mode, 128k output, the 1M window), the
        catalog's reported levels are kept in order (a new one included) and
        its default_reasoning_level drives the draft default.
        """
        model = DiscoveredModel(
            "gpt-6.3-astra",
            max_context=1_000_000,
            reasoning_levels=(
                "low",
                "medium",
                "high",
                "xhigh",
                "max",
                "extreme",
            ),
            default_reasoning_level="low",
        )
        (draft,) = suggest_drafts("codex", [model])
        assert draft["max_context"] == 1_000_000
        assert draft["max_output"] == 128000
        assert draft["reasoning_effort"] == "low"
        assert draft["extra_body"] == {"websocket_mode": True}
        groups = draft["variation_groups"]
        assert set(groups) == {"reasoning", "speed"}
        assert list(groups["reasoning"]) == [
            "low",
            "medium",
            "high",
            "xhigh",
            "max",
            "extreme",
        ]
        # A level the sibling never had still maps to the family wire shape.
        assert groups["reasoning"]["extreme"] == {"reasoning_effort": "extreme"}

    def test_reported_default_outside_the_group_falls_back(self):
        """A default the endpoint names but does not list is not applied."""
        model = DiscoveredModel(
            "gpt-6.9-astra",
            reasoning_levels=("high", "xhigh"),
            default_reasoning_level="medium",
        )
        (draft,) = suggest_drafts("codex", [model])
        # medium is not among the reported levels: the sibling default stands.
        assert draft["reasoning_effort"] == "xhigh"

    def test_registry_levels_still_do_not_set_a_default(self):
        """Registry-sourced levels keep the builtin default, never a new one."""
        model = DiscoveredModel(
            "gpt-6.2-astra",
            reasoning_levels=("weird",),
            default_reasoning_level="weird",
            registry_fields=frozenset({"reasoning_levels"}),
        )
        (draft,) = suggest_drafts("codex", [model])
        # The builtin 6.2 default (xhigh) survives; "weird" never becomes it.
        assert draft["reasoning_effort"] == "xhigh"
        assert "weird" not in draft["variation_groups"]["reasoning"]

    def test_registry_speed_tiers_become_a_speed_group(self):
        """Registry fast/ultrafast modes add a speed group to a bare draft."""
        save_backend(
            LLMBackend(
                name="relay",
                backend_type="openai",
                base_url="https://relay.example/v1",
            )
        )
        (draft,) = suggest_drafts(
            "relay",
            [
                DiscoveredModel(
                    "mystery-model",
                    speed_tiers=(("fast", "priority"), ("ultrafast", "ultrafast")),
                )
            ],
        )
        groups = draft["variation_groups"]
        assert groups["speed"] == {
            "normal": {},
            "fast": {"service_tier": "priority"},
            "ultrafast": {"service_tier": "ultrafast"},
        }
        # The default (normal) sets no service_tier anywhere.
        assert "service_tier" not in draft

    def test_existing_speed_group_is_not_replaced(self):
        """A relay draft's speed group is never edited by registry modes.

        An openai-wire relay named like the official provider inherits the
        sibling preset's speed group; registry tiers may create a group on
        a bare draft but never edit an existing one.
        """
        save_backend(
            LLMBackend(
                name="openai",
                backend_type="openai",
                base_url="https://relay.example/v1",
            )
        )
        (draft,) = suggest_drafts(
            "openai",
            [
                DiscoveredModel(
                    # The 5.6-sol sibling (owner "openai") supplies the
                    # normal/fast group; the registry's ultrafast must not
                    # join it.
                    "gpt-6.9-sol",
                    speed_tiers=(
                        ("fast", "priority"),
                        ("ultrafast", "ultrafast"),
                    ),
                )
            ],
        )
        assert draft["variation_groups"]["speed"] == {
            "normal": {},
            "fast": {"extra_body.service_tier": "priority"},
        }

    def test_speed_tiers_skip_non_openai_backends(self):
        """Anthropic-style backends get no service_tier speed group."""
        save_backend(
            LLMBackend(
                name="arelay",
                backend_type="anthropic",
                base_url="https://arelay.example",
            )
        )
        (draft,) = suggest_drafts(
            "arelay",
            [DiscoveredModel("claude-x", speed_tiers=(("fast", "priority"),))],
        )
        assert draft.get("variation_groups") in (None, {})
        assert draft.get("extra_body") is None

    def test_mimo_toggle_sibling_is_untouched_by_reported_levels(self):
        """A MiMo-style off/on group survives reported low/high levels.

        The sibling group is a toggle, not a level scale; reported levels
        with no intersection keep it exactly as the sibling defines it —
        no low/high options with thinking.type values appear.
        """
        save_backend(
            LLMBackend(
                name="relay",
                backend_type="openai",
                base_url="https://relay.example/v1",
            )
        )
        # The catalog sibling supplies the MiMo off/on thinking group.
        catalog = {
            ("relay", "mimo-x"): {
                "provider": "relay",
                "model": "mimo-x",
                "variation_groups": {
                    "thinking": {
                        "off": {"extra_body.thinking.type": "disabled"},
                        "on": {"extra_body.thinking.type": "enabled"},
                    }
                },
            }
        }
        draft = draft_preset(
            "relay",
            DiscoveredModel("mimo-x", reasoning_levels=("low", "high")),
            "",
            catalog,
        )
        assert draft["variation_groups"]["thinking"] == {
            "off": {"extra_body.thinking.type": "disabled"},
            "on": {"extra_body.thinking.type": "enabled"},
        }

    def test_registry_limits_lose_to_the_sibling(self):
        """max_context/max_output from models.dev defer to family values.

        A relay fronting gpt-6.2-astra gets the registry's context and
        output filled onto the discovered model, but the draft still uses
        the builtin sibling's limits (1M) rather than the registry's.
        """
        save_backend(
            LLMBackend(
                name="openai",
                backend_type="openai",
                base_url="https://relay.example/v1",
            )
        )
        # openai owner gives gpt-5.6-luna as a catalog sibling (1M family).
        model = DiscoveredModel(
            "gpt-5.6-luna",
            max_context=131072,
            max_output=16384,
            reasoning_levels=("low",),
            registry_fields=frozenset(
                {"max_context", "max_output", "reasoning_levels"}
            ),
        )
        (draft,) = suggest_drafts("openai", [model])
        # The sibling's family values, not the registry's smaller row.
        assert draft["max_context"] == 1_050_000
        assert draft["max_output"] == 128000
        assert draft["context_window"] == 1_050_000

    def test_context_window_never_shrinks_below_the_sibling(self):
        """With a sibling, context_window covers both windows.

        The sibling's operating budget wins over a smaller reported value,
        and the window never ends up smaller than that budget.
        """
        save_backend(
            LLMBackend(
                name="codex",
                backend_type="codex",
                base_url="https://relay.example/v1",
            )
        )
        draft = draft_preset(
            "codex",
            _codex("gpt-6.9-sol", max_context=400000),
            "codex",
            get_all_presets(),
        )
        # The sibling's 1M budget wins; the window covers it.
        assert (draft["max_context"], draft["context_window"]) == (
            1_000_000,
            1_000_000,
        )
        assert draft["max_context"] <= draft["context_window"]

    def test_catalog_rows_show_a_thinking_group_for_gemini(self):
        """A relay-served gemini model shows the draft's thinking levels.

        The registry reports gemini levels; the draft falls back to the
        builtin gemini group named "thinking", and the discovery row must
        show those levels, not the raw registry names.
        """
        save_backend(
            LLMBackend(
                name="relay",
                backend_type="openai",
                base_url="https://relay.example/v1",
            )
        )
        model = DiscoveredModel(
            "gemini-4-carbon",
            max_context=1048576,
            reasoning_levels=("low", "medium", "high"),
            registry_fields=frozenset({"max_context", "reasoning_levels"}),
        )
        (row,) = catalog_rows("relay", [model])
        # The draft's thinking group (from the builtin gemini family) drives
        # the row's reasoning_levels, keyed by group order rather than a
        # fixed "reasoning" name.
        assert row["reasoning_levels"] == ["low", "medium", "high"]
        assert "thinking" in row["preset"]["variation_groups"]


class TestCodexSpeedFromRegistry:
    """Codex catalog drafts take their speed tiers from models.dev."""

    def test_sibling_group_gains_the_registry_ultrafast(self):
        """A Codex row whose registry entry has fast+ultrafast merges both.

        gpt-6.3-astra has no exact preset: the 6.2 sibling's speed group
        keeps its options and gains the registry's ultrafast; normal stays
        the default.
        """
        save_backend(
            LLMBackend(
                name="codex",
                backend_type="codex",
            )
        )
        (draft,) = suggest_drafts(
            "codex",
            [
                DiscoveredModel(
                    "gpt-6.3-astra",
                    max_context=1_000_000,
                    reasoning_levels=("low",),
                    speed_tiers=(
                        ("fast", "priority"),
                        ("ultrafast", "ultrafast"),
                    ),
                )
            ],
        )
        assert draft["variation_groups"]["speed"] == {
            "normal": {},
            "fast": {"service_tier": "priority"},
            "ultrafast": {"service_tier": "ultrafast"},
        }

    def test_fast_only_registry_keeps_normal_and_fast(self):
        """A terra-family row (registry lists fast only) stays normal/fast.

        gpt-6.3-terra has no exact preset: the 6.1-terra sibling's builtin
        group is normal/fast and the registry adds no new tier, so the
        draft offers exactly that. (An astra-family row inherits
        ultrafast from the 6.2 builtin — see the merge test above.)
        """
        save_backend(
            LLMBackend(
                name="codex",
                backend_type="codex",
            )
        )
        (draft,) = suggest_drafts(
            "codex",
            [
                DiscoveredModel(
                    "gpt-6.3-terra",
                    max_context=1_000_000,
                    reasoning_levels=("low",),
                    speed_tiers=(("fast", "priority"),),
                )
            ],
        )
        assert list(draft["variation_groups"]["speed"]) == ["normal", "fast"]

    def test_registry_failure_leaves_the_draft_unchanged(self):
        """No registry entry: the sibling group stands as the catalog left it.

        A terra-family row whose registry lookup yields nothing keeps the
        sibling's normal/fast group untouched.
        """
        save_backend(
            LLMBackend(
                name="codex",
                backend_type="codex",
            )
        )
        (draft,) = suggest_drafts(
            "codex",
            [
                DiscoveredModel(
                    "gpt-6.3-terra",
                    max_context=1_000_000,
                    reasoning_levels=("low",),
                )
            ],
        )
        assert list(draft["variation_groups"]["speed"]) == ["normal", "fast"]

    def test_registry_fields_are_ignored_for_codex_drafts(self):
        """The merge keys on the request shape, not on registry_fields."""
        save_backend(
            LLMBackend(
                name="codex",
                backend_type="codex",
            )
        )
        (draft,) = suggest_drafts(
            "codex",
            [
                DiscoveredModel(
                    "gpt-6.3-astra",
                    max_context=1_000_000,
                    reasoning_levels=("low",),
                    speed_tiers=(("fast", "priority"), ("ultrafast", "ultrafast")),
                    registry_fields=frozenset({"speed_tiers"}),
                )
            ],
        )
        # Codex shape still merges even when the tiers are registry-sourced.
        assert "ultrafast" in draft["variation_groups"]["speed"]

    def test_exact_builtin_match_is_untouched(self):
        """A model with an exact builtin keeps that preset's speed group.

        gpt-6.2-sol's builtin now ships ultrafast itself, so the draft row
        for it carries the builtin group unchanged; gpt-6-luna's builtin
        (normal/fast only) stays untouched even when tiers are reported.
        """
        save_backend(
            LLMBackend(
                name="codex",
                backend_type="codex",
            )
        )
        for model, expect in (
            ("gpt-6.2-sol", ["normal", "fast", "ultrafast"]),
            ("gpt-6-luna", ["normal", "fast"]),
        ):
            (draft,) = suggest_drafts(
                "codex",
                [
                    DiscoveredModel(
                        model,
                        max_context=1_000_000,
                        reasoning_levels=("low",),
                        speed_tiers=(("fast", "priority"), ("ultrafast", "ultrafast")),
                    )
                ],
            )
            assert list(draft["variation_groups"]["speed"]) == expect, model


class TestCodexSpeedPruning:
    """A registry that reports tiers prunes modes it does not list."""

    def test_inherited_ultrafast_is_pruned_for_models_without_it(self):
        """gpt-6.3-astra inherits the 6.2-astra group but loses ultrafast.

        models.dev lists ultrafast for the 6.2 models and not for 6.3: the
        sibling group's inherited ultrafast is dropped so the family mode
        does not leak onto a model that lacks it.
        """
        save_backend(
            LLMBackend(
                name="codex",
                backend_type="codex",
            )
        )
        (draft,) = suggest_drafts(
            "codex",
            [
                DiscoveredModel(
                    "gpt-6.3-astra",
                    max_context=1_000_000,
                    reasoning_levels=("low",),
                    speed_tiers=(("fast", "priority"),),
                )
            ],
        )
        assert draft["variation_groups"]["speed"] == {
            "normal": {},
            "fast": {"service_tier": "priority"},
        }

    def test_no_tiers_leaves_the_sibling_group_untouched(self):
        """Without registry tiers the sibling group stands, ultrafast included."""
        save_backend(
            LLMBackend(
                name="codex",
                backend_type="codex",
            )
        )
        (draft,) = suggest_drafts(
            "codex",
            [
                DiscoveredModel(
                    "gpt-6.3-astra",
                    max_context=1_000_000,
                    reasoning_levels=("low",),
                )
            ],
        )
        # No registry voice: the 6.2-astra sibling's group is inherited whole.
        assert list(draft["variation_groups"]["speed"]) == [
            "normal",
            "fast",
            "ultrafast",
        ]


class TestRouteRoundTrip:
    """save_profile_record <-> catalog_rows: what a POST /profiles can restore."""

    def _backend(self, name="rt-relay"):
        save_backend(
            LLMBackend(
                name=name,
                backend_type="openai",
                base_url=f"https://{name}.example/v1",
            )
        )
        return name

    def _model(self):
        return DiscoveredModel(
            "rt-model",
            max_context=262144,
            max_output=65536,
            reasoning_levels=("low", "high"),
            registry_fields=frozenset(
                {"reasoning_levels", "max_context", "max_output"}
            ),
        )

    def _save_stale(self, provider, name="rt-older"):
        """An older saved preset for the same model, so a refresh is due."""
        save_profile(
            LLMPreset(
                name=name,
                model="rt-model",
                provider=provider,
                max_context=128000,
                max_output=16384,
                temperature=0.3,
                variation_groups={"mine": {"a": {"temperature": 0.1}}},
            )
        )

    def test_route_saved_latest_preset_needs_no_refresh(self):
        """Saving row['latest_preset'] with the route's kwargs clears it."""
        from kohakuterrarium.studio.identity.llm.profiles import save_profile_record

        provider = self._backend()
        self._save_stale(provider)
        model = self._model()
        (row,) = catalog_rows(provider, [model])
        assert row["latest_preset"] is not None
        latest = row["latest_preset"]

        # Exactly what POST /profiles builds from the row's latest preset.
        saved = save_profile_record(
            name=latest["name"],
            model=latest["model"],
            provider=latest["provider"],
            max_context=latest["max_context"],
            max_output=latest["max_output"],
            context_window=latest.get("context_window"),
            temperature=latest.get("temperature"),
            reasoning_effort=latest.get("reasoning_effort") or "",
            service_tier=latest.get("service_tier") or "",
            extra_body=latest.get("extra_body") or {},
            provider_native_tools=latest.get("provider_native_tools"),
            variation_groups=latest.get("variation_groups") or {},
            context_aliases=latest.get("context_aliases") or {},
            create_only=False,
            catalog_model_id=None,
            api_dialect=latest.get("api_dialect"),
        )
        assert saved.model == "rt-model"

        (row,) = catalog_rows(provider, [model])
        assert "latest_preset" not in row, "the saved preset must be current"
        assert row["preset"]["name"] == latest["name"]

    def test_context_fold_and_none_survive_a_route_save(self):
        """A legacy context fold and omitted (None) fields round-trip."""
        from kohakuterrarium.studio.identity.llm.profiles import save_profile_record

        provider = self._backend("rt-fold")
        save_profile(
            LLMPreset(
                name="legacy",
                model="rt-model",
                provider=provider,
                max_context=128000,
                context_window=None,
                context_aliases={"half": 65536},
                variation_groups={"reasoning": {"low": {"temperature": 0.2}}},
            )
        )
        model = self._model()
        (row,) = catalog_rows(provider, [model])
        latest = row["latest_preset"]
        assert latest is not None

        save_profile_record(
            name=latest["name"],
            model=latest["model"],
            provider=latest["provider"],
            max_context=latest["max_context"],
            max_output=latest["max_output"],
            context_window=latest.get("context_window"),
            temperature=latest.get("temperature"),
            reasoning_effort=latest.get("reasoning_effort") or "",
            service_tier=latest.get("service_tier") or "",
            extra_body=latest.get("extra_body") or {},
            provider_native_tools=latest.get("provider_native_tools"),
            variation_groups=latest.get("variation_groups") or {},
            context_aliases=latest.get("context_aliases") or {},
            create_only=False,
            catalog_model_id=None,
            api_dialect=latest.get("api_dialect"),
        )
        (row,) = catalog_rows(provider, [model])
        assert "latest_preset" not in row
        saved = row["preset"]
        # The alias table was folded in, not dropped.
        assert saved.get("context_aliases") == {"half": 65536}
