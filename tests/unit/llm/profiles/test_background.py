"""Which model works beside a creature."""

from dataclasses import replace

import pytest

from kohakuterrarium.llm.presets import catalog
from kohakuterrarium.llm.presets.store import load_presets, shipped_preset
from kohakuterrarium.llm.profiles.background import (
    least_reasoning,
    runs_in_parallel,
    small_model,
    small_preset,
)
from kohakuterrarium.llm.profiles.backends import load_yaml_store, save_yaml_store
from kohakuterrarium.llm.profiles.resolve import (
    LLMBackend,
    LLMPreset,
    list_all,
    load_backends,
    save_backend,
    save_profile,
)
from kohakuterrarium.llm.profiles.types import ModelIdentity
from kohakuterrarium.studio.identity.llm.backends import save_backend_record
from kohakuterrarium.studio.identity.llm.profiles import save_profile_record


@pytest.fixture(autouse=True)
def own_config(tmp_path, monkeypatch):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
    monkeypatch.setattr(catalog, "list_packages", lambda: [])
    monkeypatch.setattr(catalog, "_all_presets_cache", None)


def _own(provider, model="big", preset="big"):
    return ModelIdentity(provider=provider, preset=preset, model=model)


class TestSmallPreset:
    @pytest.mark.parametrize(
        ("own", "small"),
        [
            (_own("codex", "gpt-6-sol"), "codex/gpt-6-luna"),
            (_own("anthropic", "claude-opus-5-6"), "anthropic/claude-haiku-5.5"),
            (
                _own("openrouter", "anthropic/claude-opus-5.6"),
                "openrouter/claude-haiku-5.5",
            ),
            (_own("openrouter", "nobody/knows-it"), ""),
            (_own("my-server"), ""),
            (ModelIdentity(model="scripted"), ""),
        ],
    )
    def test_the_catalog_stays_with_provider_and_vendor(self, own, small):
        assert small_preset(own) == small

    def test_a_model_the_user_marked_comes_first(self):
        save_profile(
            LLMPreset(name="mine", model="gpt-x", provider="codex", background=True)
        )
        assert small_preset(_own("codex")) == "codex/mine"
        assert small_preset(_own("anthropic")) == "anthropic/claude-haiku-5.5"

    def test_behind_a_router_the_same_vendor_is_preferred_among_the_users(self):
        for name, model in (("other", "acme/tiny"), ("same", "meta/tiny")):
            save_profile(
                LLMPreset(
                    name=name, model=model, provider="openrouter", background=True
                )
            )
        assert small_preset(_own("openrouter", "meta/huge")) == "openrouter/same"
        assert small_preset(_own("openrouter", "x/huge")) == "openrouter/other"

    def test_a_catalog_model_can_be_ruled_out(self):
        save_profile(
            LLMPreset(
                name="claude-haiku-5.5",
                model="claude-haiku-5-5",
                provider="anthropic",
                background=False,
            )
        )
        assert small_preset(_own("anthropic")) == ""

    def test_a_saved_copy_that_says_nothing_leaves_the_catalog_mark(self):
        save_profile(
            LLMPreset(
                name="claude-haiku-5.5", model="claude-haiku-5-5", provider="anthropic"
            )
        )
        assert small_preset(_own("anthropic")) == "anthropic/claude-haiku-5.5"

    @pytest.mark.parametrize(
        ("changed", "asked"),
        [
            (None, "claude-haiku-5.5@reasoning=low"),
            ({"max_context": 100_000}, "claude-haiku-5.5@reasoning=low"),
            ({"extra_body": {"output_config": {"effort": "high"}}}, "claude-haiku-5.5"),
        ],
        ids=["as shipped", "another change", "an effort of the user"],
    )
    def test_it_thinks_little_unless_the_user_set_that(self, changed, asked):
        """At its usual effort an answer comes after the creature's own."""
        if changed:
            shipped = shipped_preset("anthropic", "claude-haiku-5.5")
            save_profile(replace(shipped, **changed))
        assert small_model(_own("anthropic")) == f"anthropic/{asked}"

    def test_a_model_the_user_marked_thinks_as_they_set_it(self):
        groups = {"reasoning": {"low": {"reasoning_effort": "low"}}}
        mine = LLMPreset(
            name="mine",
            model="gpt-x",
            provider="codex",
            reasoning_effort="high",
            variation_groups=groups,
            background=True,
        )
        save_profile(mine)
        assert small_model(_own("codex")) == "codex/mine"

    def test_every_mark_of_the_catalog_names_one_model_per_vendor(self):
        marked = [
            (provider, data["model"].partition("/")[0] if "/" in data["model"] else "")
            for provider, _, data in catalog.iter_all_presets()
            if data.get("background")
        ]
        assert marked and len(marked) == len(set(marked))


class TestSavedMarks:
    def test_files_without_the_marks_load_and_stay_without_them(self):
        save_yaml_store(
            {
                "backends": {
                    "mine": {"backend_type": "openai", "base_url": "http://h/v1"}
                },
                "presets": {"mine": {"old": {"model": "m", "temperature": 0.2}}},
            }
        )
        preset = load_presets()[("mine", "old")]
        assert (preset.model, preset.temperature) == ("m", 0.2)
        assert preset.background is None
        assert load_backends()["mine"].parallel is None

        save_profile(LLMPreset(name="new", model="n", provider="mine"))
        stored = load_yaml_store()
        assert "background" not in str(stored) and "parallel" not in str(stored)

    def test_saving_without_a_mark_keeps_the_saved_one(self):
        save_backend(
            LLMBackend(name="mine", backend_type="openai", base_url="u", parallel=False)
        )
        save_profile_record("p", "m", provider="mine", background=True)

        save_backend_record("mine", "openai", base_url="u2")
        save_profile_record("p", "m2", provider="mine")

        saved = load_presets()[("mine", "p")]
        assert (saved.model, saved.background) == ("m2", True)
        backend = load_backends()["mine"]
        assert (backend.base_url, backend.parallel) == ("u2", False)

        save_profile_record("p", "m2", provider="mine", background=False)
        assert load_presets()[("mine", "p")].background is False

    def test_the_model_list_says_which_ones_are_small(self):
        small = {f"{e['provider']}/{e['name']}" for e in list_all() if e["background"]}
        assert "anthropic/claude-haiku-5.5" in small
        assert "anthropic/claude-opus-5.6" not in small


@pytest.mark.parametrize(
    ("url", "parallel"),
    [
        ("https://api.example.com/v1", True),
        ("", True),
        ("http://localhost:8000/v1", False),
        ("http://127.0.0.1:11434", False),
        ("http://[::1]:80/v1", False),
        ("http://192.168.1.4/v1", False),
        ("http://gpu-box:8000/v1", False),
        ("http://box.lan/v1", False),
        ("${LOCAL_URL}", False),
        ("8.8.8.8:80/v1", True),
    ],
)
def test_a_server_nearby_takes_one_request_at_a_time(url, parallel, monkeypatch):
    monkeypatch.setenv("LOCAL_URL", "http://10.0.0.3/v1")
    save_backend(LLMBackend(name="mine", backend_type="openai", base_url=url))
    assert runs_in_parallel("mine") is parallel
    for said in (True, False):
        save_backend(
            LLMBackend(name="mine", backend_type="openai", base_url=url, parallel=said)
        )
        assert runs_in_parallel("mine") is said


def test_an_unknown_provider_is_not_asked_beside_the_creature():
    assert runs_in_parallel("nobody") is False
    assert runs_in_parallel(None) is False


def test_least_reasoning_changes_only_the_groups_it_knows():
    groups = {
        "reasoning": {"high": {}, "low": {}, "weird": {}},
        "speed": {"fast": {}, "none": {}},
    }
    preset = LLMPreset(name="p", model="m", provider="x", variation_groups=groups)
    chosen = least_reasoning(preset, {"speed": "fast", "reasoning": "high"})
    assert chosen == {"speed": "fast", "reasoning": "low"}
    odd = LLMPreset(
        name="p", model="m", provider="x", variation_groups={"thinking": {"weird": {}}}
    )
    assert least_reasoning(odd, {}) == {}
