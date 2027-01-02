"""What KT proposes for a model that a provider lists and nobody has set up yet."""

import json

import pytest

from kohakuterrarium.llm.discovery.discovery import DiscoveredModel
from kohakuterrarium.llm.presets.catalog import get_all_presets
from kohakuterrarium.llm.presets.drafts import (
    catalog_rows,
    draft_kind,
    draft_preset,
    model_family,
    nearest_sibling,
    suggest_drafts,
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

FROM_REGISTRY = frozenset({"max_context", "max_output", "reasoning_levels"})
FAST = ("fast", "priority")
ULTRAFAST = ("ultrafast", "ultrafast")


@pytest.mark.parametrize(
    "model, family, version",
    [
        ("gpt-6.2-sol", "gpt-*-sol", (6, 2)),
        ("gpt-6-astra", "gpt-*-astra", (6,)),
        ("claude-opus-5-5", "claude-opus-*", (5, 5)),
        ("anthropic/claude-opus-5.5", "anthropic/claude-opus-*", (5, 5)),
        ("deepseek/deepseek-v4.1-flash", "deepseek/deepseek-v*-flash", (4, 1)),
        ("qwen3.8-max", "qwen*-max", (3, 8)),
        *((name, None, None) for name in ("gpt-4o", "gpt-oss-120b", "sonar", "")),
    ],
)
def test_the_family_of_a_model(model, family, version):
    assert model_family(model) == ((family, version) if family else None)


@pytest.mark.parametrize(
    "provider, model, nearest",
    [
        ("p", "fam-6.4-x", "fam-6.1-x"),
        ("p", "fam-4-x", "fam-5-x"),
        ("q", "fam-9-x", "fam-6.5-x"),
        ("p", "other-6-x", None),
        ("p", "gpt-4o", None),
    ],
)
def test_the_nearest_model_of_a_family(provider, model, nearest):
    known = [("p", "5"), ("p", "6.1"), ("p", "7"), ("q", "6.5")]
    catalog = {(p, v): {"model": f"fam-{v}-x"} for p, v in known}
    assert nearest_sibling(provider, model, catalog) == (nearest and {"model": nearest})


@pytest.mark.parametrize(
    "backend_type, base_url, kind",
    [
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
def test_whose_requests_a_provider_takes(backend_type, base_url, kind):
    assert draft_kind(LLMBackend("x", backend_type, base_url)) == kind
    assert draft_kind(None) == ""


def _effort(path, *levels):
    return {level: {path: level} for level in levels}


OR = "extra_body.reasoning.effort"
SWITCHED = {
    "off": {"extra_body.reasoning.enabled": False},
    **_effort(OR, "minimal", "low", "medium", "high"),
}
TOGGLE = {
    "off": {"extra_body.thinking.type": "disabled"},
    "on": {"extra_body.thinking.type": "enabled"},
}
CODEX = _effort("reasoning_effort", "low", "medium", "high")
SPEED = {"normal": {}, "fast": {"service_tier": "priority"}}


def _reasoning(model, options, **fields):
    return {"model": model, "variation_groups": {"reasoning": options}, **fields}


class TestFromItsFamily:
    """What the nearest model of the same provider has, cut to what is reported."""

    @pytest.mark.parametrize(
        "sibling, model, draft",
        [
            (
                _reasoning("m-2", CODEX, reasoning_effort="high", max_context=9),
                DiscoveredModel("m-3", max_context=20),
                {
                    "variation_groups": {"reasoning": CODEX},
                    "reasoning_effort": "high",
                    "max_context": 9,
                    "context_window": 20,
                },
            ),
            # the default falls to the next level below, else to the first reported
            (
                _reasoning("m-2", CODEX, reasoning_effort="high"),
                DiscoveredModel("m-3", reasoning_levels=("low", "medium")),
                {
                    "variation_groups": {
                        "reasoning": _effort("reasoning_effort", "low", "medium")
                    },
                    "reasoning_effort": "medium",
                },
            ),
            (
                _reasoning("m-2", CODEX, reasoning_effort="low"),
                DiscoveredModel("m-3", reasoning_levels=("high", "medium")),
                {
                    "variation_groups": {
                        "reasoning": _effort("reasoning_effort", "medium", "high")
                    },
                    "reasoning_effort": "high",
                },
            ),
            # a level the family lacks is added in its place, an unknown one last
            (
                _reasoning("m-2", CODEX, reasoning_effort="medium"),
                DiscoveredModel(
                    "m-3",
                    reasoning_levels=("extreme", "max", "high", "low"),
                    default_reasoning_level="max",
                ),
                {
                    "variation_groups": {
                        "reasoning": _effort(
                            "reasoning_effort", "low", "high", "max", "extreme"
                        )
                    },
                    "reasoning_effort": "max",
                },
            ),
            # a default that is not among the levels does not count
            (
                _reasoning("m-2", CODEX, reasoning_effort="high"),
                DiscoveredModel(
                    "m-3",
                    reasoning_levels=("high",),
                    default_reasoning_level="medium",
                ),
                {
                    "variation_groups": {
                        "reasoning": _effort("reasoning_effort", "high")
                    },
                    "reasoning_effort": "high",
                },
            ),
            # "none" is the switch the family already has
            (
                _reasoning("m-2", SWITCHED),
                DiscoveredModel("m-3", reasoning_levels=("none", "minimal", "high")),
                {
                    "variation_groups": {
                        "reasoning": {
                            "off": SWITCHED["off"],
                            **_effort(OR, "minimal", "high"),
                        }
                    }
                },
            ),
            (
                _reasoning("m-2", TOGGLE),
                DiscoveredModel("m-3", reasoning_levels=("low", "high")),
                {"variation_groups": {"reasoning": TOGGLE}},
            ),
            # models.dev knows less than what KT ships
            (
                _reasoning("m-2", CODEX, max_context=1000, max_output=100),
                DiscoveredModel(
                    "m-3",
                    max_context=50,
                    max_output=5,
                    reasoning_levels=("low",),
                    default_reasoning_level="low",
                    registry_fields=FROM_REGISTRY,
                ),
                {
                    "variation_groups": {"reasoning": CODEX},
                    "max_context": 1000,
                    "max_output": 100,
                    "context_window": 1000,
                },
            ),
            # a dated name is the same model: what it reports is its own
            (
                _reasoning("m", CODEX, max_context=1000, max_output=100),
                DiscoveredModel(
                    "m-2026-11-01", max_context=50, reasoning_levels=("low",)
                ),
                {
                    "variation_groups": {
                        "reasoning": _effort("reasoning_effort", "low")
                    },
                    "max_context": 50,
                    "max_output": 100,
                    "context_window": 50,
                },
            ),
            (
                {"model": "other", "max_context": 1000},
                DiscoveredModel("m-20261101", max_output=7),
                {"max_output": 7},
            ),
        ],
    )
    def test_the_levels_and_sizes(self, sibling, model, draft):
        made = draft_preset("p", model, "codex", {("p", "known"): sibling})
        names = {"provider": "p", "name": model.id, "model": model.id}
        assert made == {**names, **draft}
        for group, options in draft.get("variation_groups", {}).items():
            assert list(made["variation_groups"][group]) == list(options)

    def test_the_rest_of_the_request(self):
        sibling = _reasoning(
            "vendor/model-2",
            SWITCHED,
            extra_body={"reasoning": {"enabled": True, "effort": "high"}},
            provider_native_tools=[],
        )
        model = DiscoveredModel("vendor/model-3", reasoning_levels=("low", "medium"))
        catalog = {("openrouter", "vendor-2"): sibling}
        draft = draft_preset("openrouter", model, "openrouter", catalog)
        assert draft["name"] == "vendor-model-3"
        body = {"reasoning": {"enabled": True, "effort": "medium"}}
        assert draft["extra_body"] == body
        assert draft["provider_native_tools"] == []

    def test_a_new_codex_model_works_like_the_last_one(self):
        (draft,) = suggest_drafts("codex", [DiscoveredModel("gpt-6.3-sol")])
        last = get_all_presets()["codex", "gpt-6.2-sol"]
        for field in ("max_context", "extra_body", "variation_groups"):
            assert draft[field] == last[field]


class TestWithoutAFamily:
    @pytest.mark.parametrize(
        "kind, group, option",
        [
            ("codex", "reasoning", {"reasoning_effort": "high"}),
            ("openai", "reasoning", {OR: "high"}),
            ("openrouter", "reasoning", {OR: "high"}),
            ("anthropic", "reasoning", {"extra_body.output_config.effort": "high"}),
            ("grok", "reasoning", {"extra_body.reasoning_effort": "high"}),
            ("deepseek", "reasoning", {"extra_body.reasoning_effort": "high"}),
            ("opencode-go", "reasoning", {"extra_body.reasoning_effort": "high"}),
            (
                "gemini",
                "thinking",
                {"extra_body.extra_body.google.thinking_config.thinking_level": "HIGH"},
            ),
            ("qwen", "reasoning", {"extra_body.reasoning_effort": "high"}),
            ("", None, None),
        ],
    )
    def test_the_levels_are_written_the_way_the_provider_reads_them(
        self, kind, group, option
    ):
        model = DiscoveredModel(
            "solo", max_context=64000, max_output=8000, reasoning_levels=("low", "high")
        )
        draft = draft_preset("x", model, kind, {})
        sizes = {"max_context": 64000, "max_output": 8000, "context_window": 64000}
        assert {name: draft[name] for name in sizes} == sizes
        if group is None:
            assert "variation_groups" not in draft
            return
        assert list(draft["variation_groups"][group]) == ["low", "high"]
        assert draft["variation_groups"][group]["high"] == option

    @pytest.mark.parametrize(
        "levels, effort",
        [(("low", "medium"), "medium"), (("high", "xhigh"), "high"), ((), None)],
    )
    def test_the_first_level_of_codex(self, levels, effort):
        model = DiscoveredModel("solo", reasoning_levels=levels)
        draft = draft_preset("codex", model, "codex", {})
        assert draft.get("reasoning_effort") == effort

    @pytest.mark.parametrize(
        "backend_type, levels, options",
        [
            ("openai", ("low", "high"), _effort(OR, "low", "high")),
            ("codex", ("low", "high"), _effort("reasoning_effort", "low", "high")),
            ("anthropic", ("low", "high"), None),
        ],
    )
    def test_a_relay(self, backend_type, levels, options):
        save_backend(LLMBackend("relay", backend_type, "https://relay.example/v1"))
        model = DiscoveredModel("solo", reasoning_levels=levels)
        (draft,) = suggest_drafts("relay", [model])
        assert draft.get("variation_groups", {}).get("reasoning") == options


class TestAModelOfKtBehindARelay:
    """A relay sends on: what KT knows of the model counts, written its way."""

    KNOWN = {
        ("openrouter", "m42"): _reasoning(
            "m42",
            _effort(OR, "low", "high", "max"),
            extra_body={
                "reasoning": {"effort": "high"},
                "provider": {"order": ["x"]},
                "transforms": ["middle-out"],
            },
        )
    }

    @pytest.mark.parametrize(
        "backend_type, default, option",
        [
            ("openai", {"extra_body": {"reasoning": {"effort": "high"}}}, OR),
            ("codex", {"reasoning_effort": "high"}, "reasoning_effort"),
            (
                "anthropic",
                {"extra_body": {"output_config": {"effort": "high"}}},
                "extra_body.output_config.effort",
            ),
        ],
    )
    def test_only_its_reasoning_is_taken_over(self, backend_type, default, option):
        relay = LLMBackend("mp", backend_type, "https://relay.example/v1")
        draft = draft_preset("mp", DiscoveredModel("m42"), "", self.KNOWN, None, relay)
        groups = {"reasoning": _effort(option, "low", "high", "max")}
        names = {"provider": "mp", "name": "m42", "model": "m42"}
        assert draft == {**names, **default, "variation_groups": groups}

    @pytest.mark.parametrize(
        "backend_type, model, on_a_socket",
        [
            ("codex", "gpt-6.1-sol", True),
            ("codex", "openai/GPT-6.1-Sol", True),
            ("codex", "gpt-daybreak-blue-latest", False),
            ("codex", "my-own-model", False),
            ("openai", "gpt-6.1-sol", False),
        ],
    )
    @pytest.mark.parametrize("levels", [(), ("low", "high")])
    def test_a_relay_of_codex_is_asked_like_codex(
        self, backend_type, model, on_a_socket, levels
    ):
        save_backend(LLMBackend("relay", backend_type, "https://relay.example/v1"))
        found = DiscoveredModel(model, reasoning_levels=levels)
        (draft,) = suggest_drafts("relay", [found])
        body = draft.get("extra_body") or {}
        assert body.get("websocket_mode", False) is on_a_socket

    def test_a_provider_of_a_package_gets_nothing_from_others(self):
        package = LLMBackend("ext", "ext")
        draft = draft_preset(
            "ext", DiscoveredModel("m42"), "", self.KNOWN, None, package
        )
        assert "variation_groups" not in draft and "extra_body" not in draft

    @pytest.mark.parametrize(
        "model, group, option",
        [
            ("GOOGLE/GEMINI-4-CARBON", "reasoning", "low"),
            ("qwen3.8-max-2026-11-01", "reasoning", "high"),
            ("mimo-v2.6-flash", "thinking", "off"),
        ],
    )
    def test_it_is_found_however_the_relay_writes_it(self, model, group, option):
        draft = draft_preset("own", DiscoveredModel(model), "", get_all_presets())
        assert option in draft["variation_groups"][group]


class TestSpeed:
    @pytest.mark.parametrize(
        "backend_type, known, tiers, offered",
        [
            ("openai", None, (FAST, ULTRAFAST), ["normal", "fast", "ultrafast"]),
            ("openai", SPEED, (FAST, ULTRAFAST), ["normal", "fast"]),
            ("codex", SPEED, (FAST, ULTRAFAST), ["normal", "fast", "ultrafast"]),
            (
                "codex",
                {**SPEED, "ultrafast": {"service_tier": "ultrafast"}},
                (FAST,),
                ["normal", "fast"],
            ),
            ("codex", SPEED, (), ["normal", "fast"]),
            ("anthropic", None, (FAST,), None),
        ],
    )
    def test_the_reported_speeds(self, backend_type, known, tiers, offered):
        groups = {"speed": known} if known else {}
        catalog = {("p", "m-1"): {"model": "m-1", "variation_groups": groups}}
        backend = LLMBackend("p", backend_type, "https://relay.example/v1")
        model = DiscoveredModel("m-2", speed_tiers=tiers)
        kind = "codex" if backend_type == "codex" else ""
        draft = draft_preset("p", model, kind, catalog, None, backend)
        speed = draft.get("variation_groups", {}).get("speed")
        assert (speed and list(speed)) == offered
        assert "service_tier" not in draft
        if offered and "ultrafast" in offered:
            assert speed["ultrafast"] == {"service_tier": "ultrafast"}


class TestWhatAPackageSuggests:
    KNOWN = {("echo", "m-1"): _reasoning("m-1", CODEX, reasoning_effort="high")}

    def _draft(self, preset, known=None, **reported):
        model = DiscoveredModel("m-2", preset=preset, **reported)
        return draft_preset("echo", model, "package", known or self.KNOWN)

    def test_it_goes_before_what_kt_infers(self):
        groups = {"mode": {"pro": {"extra_body.mode": "pro"}}}
        suggested = {
            "max_context": 70000,
            "reasoning_effort": "low",
            "variation_groups": groups,
        }
        draft = self._draft({**suggested, "unknown_field": 1}, max_context=90000)
        names = {"provider": "echo", "name": "m-2", "model": "m-2"}
        assert draft == {**names, **suggested, "context_window": 90000}

    def test_sizes_in_an_old_group(self):
        sizes = {"200k": {"max_context": 200000}, "long": {"max_context": 1000000}}
        mode = {"pro": {"extra_body.mode": "pro"}}
        groups = {"variation_groups": {"context": sizes, "mode": mode}}
        draft = self._draft(groups, max_context=90000)
        assert draft["variation_groups"] == {"mode": mode}
        assert draft["context_window"] == 90000
        assert draft["context_aliases"] == {"long": 1000000}
        known = {("echo", "cc"): {"model": "m-2", **groups}}
        for draft in (self._draft(groups), self._draft(None, known)):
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
    def test_a_broken_one_is_left_out(self, preset):
        assert self._draft(preset) == self._draft(None)


class TestTheRowsOfTheList:
    def test_what_is_there_and_what_is_new(self):
        own = {"name": "mine", "model": "gpt-9-mine", "provider": "codex"}
        save_profile(LLMPreset(**own, max_context=1234))
        models = [
            DiscoveredModel(
                "gpt-6.1-sol", max_context=500000, reasoning_levels=("low",)
            ),
            DiscoveredModel("gpt-9-mine"),
            DiscoveredModel("brand-new"),
        ]
        shipped, saved, new = catalog_rows("codex", models)
        assert [row["has_preset"] for row in (shipped, saved, new)] == [1, 1, 0]
        assert shipped["id"] == shipped["preset"]["name"] == "gpt-6.1-sol"
        assert shipped["reasoning_levels"] == ["low"]
        assert shipped["context_window"] == 500000
        assert shipped["preset"]["context_window"] == 1000000
        assert saved["preset"]["max_context"] == 1234
        assert new["context_window"] is None and new["reasoning_levels"] == []
        names = {"provider": "codex", "name": "brand-new", "model": "brand-new"}
        assert new["preset"] == names

    def test_the_creature_class_a_model_belongs_to(self, kt_home):  # noqa: F811
        bound = {"exclusive_models": True, "model_discovery": True}
        install_harness_package(kt_home, with_provider=True, **bound)
        (row,) = catalog_rows("fakeh", [DiscoveredModel("m7")])
        assert row["exclusive_to"] == package_backend("fakeh").creature_class
        (plain,) = catalog_rows("codex", [DiscoveredModel("gpt-6.1-sol")])
        assert plain["exclusive_to"] is None

    def test_the_levels_of_models_dev_are_shown_as_kt_would_use_them(self):
        save_backend(LLMBackend("relay", "openai", "https://relay.example/v1"))
        model = DiscoveredModel(
            "gemini-4-carbon",
            max_context=1048576,
            reasoning_levels=("weird",),
            registry_fields=frozenset({"max_context", "reasoning_levels"}),
        )
        (row,) = catalog_rows("relay", [model])
        groups = row["preset"]["variation_groups"]
        assert row["reasoning_levels"] == list(groups["thinking"])
        assert "weird" not in row["reasoning_levels"]
        assert row["registry_fields"] == ["max_context", "reasoning_levels"]
        json.dumps(row)


class TestAModelTheUserSaved:
    MODEL = DiscoveredModel(
        "fresh",
        max_context=1_048_576,
        max_output=65_536,
        reasoning_levels=("low", "high", "max"),
        registry_fields=FROM_REGISTRY,
    )

    @pytest.fixture(autouse=True)
    def relay(self):
        save_backend(LLMBackend("relay", "openai", "https://relay.example/v1"))

    def _save(self, name="old", **fields):
        preset = {"name": name, "model": "fresh", "provider": "relay"}
        save_profile(LLMPreset(**preset, max_context=128000, **fields))

    def test_newer_facts_are_offered_and_keep_what_the_user_chose(self):
        groups = {
            "reasoning": {"low": {OR: "low"}},
            "mine": {"a": {"temperature": 0.1}},
        }
        aliases = {"half": 65536}
        self._save(temperature=0.3, variation_groups=groups, context_aliases=aliases)
        (row,) = catalog_rows("relay", [self.MODEL])
        assert row["preset"]["max_context"] == 128000
        assert row["reasoning_levels"] == ["low", "high", "max"]
        latest = row["latest_preset"]
        assert (latest["provider"], latest["name"]) == ("relay", "old")
        assert latest["max_context"] == latest["context_window"] == 1_048_576
        assert (latest["max_output"], latest["temperature"]) == (65_536, 0.3)
        assert list(latest["variation_groups"]["reasoning"]) == ["low", "high", "max"]
        assert latest["variation_groups"]["mine"] == groups["mine"]
        assert latest["context_aliases"] == aliases
        save_profile(LLMPreset.from_dict("old", latest))
        (row,) = catalog_rows("relay", [self.MODEL])
        assert "latest_preset" not in row

    def test_of_two_with_one_model_the_user_chooses(self):
        self._save("a")
        self._save("b")
        (row,) = catalog_rows("relay", [self.MODEL])
        assert row["preset_choices"] == ["a", "b"]
        assert "latest_preset" not in row

    def test_one_without_levels_gets_those_kt_knows(self):
        save_backend(LLMBackend("pot", "codex", "https://relay.example/v1"))
        own = {"name": "own", "model": "gpt-6-astra", "provider": "pot"}
        save_profile(LLMPreset(**own, reasoning_effort="max"))
        (row,) = catalog_rows("pot", [DiscoveredModel("gpt-6-astra")])
        assert "xhigh" in row["reasoning_levels"]
        assert row["preset"]["reasoning_effort"] == "max"
        listed = next(entry for entry in list_all() if entry["name"] == "own")
        assert "xhigh" in listed["variation_groups"]["reasoning"]
        for chosen, effort in (("", "max"), ("@reasoning=high", "high")):
            profile = resolve_controller_llm({}, f"pot/own{chosen}")
            assert profile.reasoning_effort == effort

    def test_one_whose_provider_is_gone_is_still_listed(self):
        store = load_yaml_store()
        store["presets"] = {"gone": {"orphan": {"model": "gpt-6-astra"}}}
        save_yaml_store(store)
        orphan = next(entry for entry in list_all() if entry["name"] == "orphan")
        assert orphan["provider_missing"]


@pytest.mark.parametrize("model", ["grok-4.7-build-fast", "grok-4.8-build-fast"])
def test_levels_that_only_the_provider_knows_can_be_chosen(model):
    """Of a model KT brings without any, and of one after it."""
    told = DiscoveredModel(model, reasoning_levels=("low", "high"))
    draft = draft_preset("grok-subscription", told, "grok", get_all_presets())
    levels = draft["variation_groups"]["reasoning"]
    assert levels["low"] == {"extra_body.reasoning_effort": "low"}
    assert {"low", "high"} <= set(levels)
