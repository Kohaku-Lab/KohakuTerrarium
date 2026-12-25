"""Saving, changing and deleting models and providers, and the list of all models."""

from collections import Counter

import pytest

from kohakuterrarium.errors import ConfigError
from kohakuterrarium.llm.presets import catalog
from kohakuterrarium.llm.presets.store import load_presets
from kohakuterrarium.llm.profiles import resolve
from kohakuterrarium.llm.profiles.backends import load_yaml_store, save_yaml_store
from kohakuterrarium.llm.profiles.removal import DeletedProvider, delete_backend
from kohakuterrarium.llm.profiles.resolve import (
    delete_profile,
    get_profile,
    list_all,
    load_backends,
    load_profiles,
    profile_to_identifier,
    save_backend,
    save_profile,
    set_default_model,
)
from kohakuterrarium.llm.profiles.types import LLMBackend, LLMPreset, LLMProfile
from kohakuterrarium.studio.identity.llm.profiles import list_profiles_payload


@pytest.fixture(autouse=True)
def store(tmp_path, monkeypatch):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
    return tmp_path / "llm_profiles.yaml"


def _listed(provider=""):
    rows = [e for e in list_all() if provider in ("", e["provider"])]
    return {(e["provider"], e["name"]): e for e in rows}


def test_no_edit_loses_what_else_is_in_the_file():
    kept = {
        "subagent_models": {"explore": "anthropic/worker@reasoning=high"},
        "child_models": {"default": "openrouter/cheap", "@biome/x": "codex/gpt"},
    }
    save_yaml_store({"version": 3, **kept})
    save_backend(LLMBackend("proxy", "openai", "http://proxy/v1", "PROXY_KEY"))
    save_profile(LLMPreset(name="worker", model="m1", provider="proxy"))
    set_default_model("proxy/worker")
    save_backend(LLMBackend(name="spare", backend_type="codex-oauth"))
    assert load_backends()["spare"].backend_type == "codex"
    assert delete_backend("spare") == DeletedProvider("spare")
    save_profile(LLMPreset(name="temporary", model="m2", provider="proxy"))
    assert delete_profile("temporary", provider="proxy")
    stored = load_yaml_store()
    assert {name: stored[name] for name in kept} == kept
    assert stored["default_model"] == "proxy/worker"
    assert list(stored["presets"]["proxy"]) == ["worker"]
    profile = get_profile("proxy/worker")
    assert (profile.model, profile.base_url, profile.api_key_env) == (
        *("m1", "http://proxy/v1"),
        "PROXY_KEY",
    )
    assert load_profiles().keys() == {("proxy", "worker")}


def test_thinking_levels_are_listed_from_least_to_most():
    written = ("high", "odd", "low", "max", "none")
    save_backend(LLMBackend("proxy", "openai", "http://proxy/v1", "PROXY_KEY"))
    groups = {
        "reasoning": {name: {"extra_body.effort": name} for name in written},
        "speed": {"quick": {"temperature": 1}, "calm": {"temperature": 0}},
    }
    save_profile(
        LLMPreset(name="p", model="m", provider="proxy", variation_groups=groups)
    )
    for rows in (list_all(), list_profiles_payload()):
        [row] = [one for one in rows if one["name"] == "p"]
        shown = {name: list(made) for name, made in row["variation_groups"].items()}
        assert shown["reasoning"] == ["none", "low", "high", "max", "odd"]
        assert shown["speed"] == ["quick", "calm"]


def test_what_cannot_be_saved_or_deleted():
    for provider, words in (
        ("", "provider is required"),
        ("ghost", "not found: ghost"),
    ):
        with pytest.raises(ValueError, match=words):
            save_profile(LLMPreset(name="p", model="m", provider=provider))
    with pytest.raises(ValueError, match="Unsupported backend_type"):
        save_backend(LLMBackend(name="bad", backend_type="grpc"))
    with pytest.raises(ValueError, match="Cannot delete built-in provider"):
        delete_backend("codex")
    assert delete_backend("never-existed") is None
    assert delete_profile("nope", provider="openai") is False


def test_a_name_that_two_providers_have_is_deleted_only_with_its_provider():
    for provider in ("openai", "openrouter"):
        save_profile(LLMPreset(name="dup", model="m", provider=provider))
    assert delete_profile("dup") is False
    assert get_profile("openai/dup") and get_profile("openrouter/dup")
    assert delete_profile("dup", provider="openai") is True
    assert get_profile("openai/dup") is None
    assert delete_profile("dup") is True


def test_the_name_a_package_took_from_codex_keeps_its_tools():
    codex = {"backend_type": "codex", "provider_name": "codex"}
    backends = {
        "inherit": codex,
        "optout": {**codex, "provider_native_tools": []},
        "other": {"backend_type": "codex", "provider_name": "other"},
    }
    presets = {name: {"m": {"model": "gpt-5.4"}} for name in backends}
    save_yaml_store({"version": 3, "backends": backends, "presets": presets})
    save_backend(LLMBackend(name="spare", backend_type="openai"))
    assert load_yaml_store()["backends"]["inherit"] == codex
    tools = {n: get_profile(f"{n}/m").backend_native_tools for n in backends}
    assert tools == {"inherit": ["image_gen"], "optout": [], "other": []}


@pytest.mark.parametrize(
    "field, value",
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
def test_a_bad_value_is_not_saved(field, value):
    preset = LLMPreset(name="bad", model="m", provider="openai")
    setattr(preset, field, value)
    with pytest.raises(ValueError):
        save_profile(preset)
    assert get_profile("openai/bad") is None


class TestTheList:
    def test_models_of_kt_and_of_the_user(self, monkeypatch):
        monkeypatch.setenv("OPENAI_API_KEY", "k")
        for name, provider in (("gpt-6-sol", "codex"), ("mine", "openai")):
            save_profile(LLMPreset(name=name, model="own", provider=provider))
        listed = _listed()
        assert len(listed) == len(list_all())
        for pair, source, model, available in (
            (("codex", "gpt-6-sol"), "user", "own", False),
            (("openai", "mine"), "user", "own", True),
            (("openai", "gpt-5.4"), "preset", "gpt-5.4", True),
        ):
            row = listed[pair]
            assert (row["source"], row["model"]) == (source, model)
            assert row["available"] is available
        assert ("codex", "gpt-5.4") not in listed

    def test_each_provider_is_looked_at_once_for_a_list(self, monkeypatch):
        for number in range(12):
            preset = LLMPreset(f"custom-{number}", f"m-{number}", "openai")
            save_profile(preset)
        reads, asked = [], Counter()
        load, available = resolve.load_backends, resolve._is_available

        def loading(**options):
            reads.append(1)
            return load(**options)

        def asking(provider, *rest, **options):
            asked[provider] += 1
            return available(provider, *rest, **options)

        monkeypatch.setattr(resolve, "load_backends", loading)
        monkeypatch.setattr(resolve, "_is_available", asking)
        first = list_all()
        assert len(reads) == 1
        assert asked == Counter({row["provider"]: 1 for row in first})
        # the next list sees what changed since
        save_profile(LLMPreset("custom-0", "changed", "openai"))
        monkeypatch.setenv("OPENAI_API_KEY", "new-key")
        second = _listed("openai")
        assert second["openai", "custom-0"]["model"] == "changed"
        assert all(row["available"] for row in second.values())


class TestTheWindowOfAModel:
    def test_it_is_kept_beside_the_size_that_is_used(self):
        sizes = {"max_context": 300_000, "context_window": 400_000}
        save_profile(LLMPreset(name="wide", model="m", provider="openai", **sizes))
        save_profile(LLMPreset(name="untold", model="m", provider="openai"))
        listed = _listed()
        row = listed["openai", "wide"]
        assert {name: row[name] for name in sizes} == sizes
        assert listed["codex", "gpt-6-astra"]["context_window"] == 1_000_000
        assert listed["openai", "untold"]["context_window"] is None
        profile = get_profile("openai/wide")
        profile.max_context = 5000
        save_profile(profile)
        again = get_profile("openai/wide")
        assert (again.max_context, again.context_window) == (5000, 400_000)


CONTEXT = {"200k": {"max_context": 200000}, "1m": {"max_context": 1000000}}


class TestAContextGroup:
    """Older packages and files list the sizes of a model as options of a group."""

    @pytest.fixture
    def install(self, monkeypatch):
        def install(context):
            groups = {"context": context, "reasoning": {"high": {"temperature": 1}}}
            preset = {"name": "cc-opus", "provider": "openai", "model": "claude-opus"}
            sizes = {"max_context": 200000, "variation_groups": groups}
            package = {"name": "kt-cc", "llm_presets": [{**preset, **sizes}]}
            monkeypatch.setattr(catalog, "list_packages", lambda: [package])
            monkeypatch.setattr(catalog, "_all_presets_cache", None)

        yield install
        catalog._all_presets_cache = None

    def test_every_size_can_be_chosen(self, install):
        install({**CONTEXT, "long": {"max_context": 900000}})
        for chosen, size in (
            *(("@context=1m", 1000000), ("@200k", 200000), ("@context=300k", 300000)),
            *(("@context=long", 900000), ("", 200000)),
        ):
            profile = get_profile(f"openai/cc-opus{chosen}")
            assert (profile.max_context, profile.context_window) == (size, 1000000)
        row = _listed()["openai", "cc-opus"]
        assert list(row["variation_groups"]) == ["reasoning"]
        assert row["context_window"] == 1000000

    def test_the_number_of_the_group_counts_not_its_name(self, install):
        install({"1m": {"max_context": 1048576}})
        profile = get_profile("openai/cc-opus@1m")
        assert profile.max_context == 1048576
        assert get_profile(profile_to_identifier(profile)).max_context == 1048576

    def test_a_group_that_changes_more_is_left_as_it_is(self, install):
        mixed = {"1m": {"max_context": 1000000, "extra_body.beta": "1m"}}
        install(mixed)
        profile = get_profile("openai/cc-opus@context=1m")
        assert (profile.extra_body, profile.context_window) == ({"beta": "1m"}, None)
        row = _listed()["openai", "cc-opus"]
        assert row["variation_groups"]["context"] == mixed

    def test_one_in_the_users_file_stays_there(self):
        groups = {"context": {"long": {"max_context": 900000}, **CONTEXT}}
        sizes = {"max_context": 200000, "max_output": 65536}
        old = {"model": "m", **sizes, "variation_groups": groups}
        save_yaml_store({"version": 3, "presets": {"openai": {"leg": old}}})
        assert get_profile("openai/leg@context=long").max_context == 900000
        save_profile(LLMPreset(name="other", model="o", provider="openai"))
        assert load_yaml_store()["presets"]["openai"]["leg"] == old
        edited = get_profile("openai/leg")
        edited.max_output = 4096
        save_profile(edited)
        stored = load_yaml_store()["presets"]["openai"]["leg"]
        assert stored == {**old, "max_output": 4096}
        assert get_profile("openai/leg@context=long").max_context == 900000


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
        stored = load_yaml_store()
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

    def test_invalid_backend_change_cannot_rewrite_compatible_preset(self, store):
        backend = LLMBackend("team", "openai")
        save_backend(backend)
        save_profile(LLMPreset("override", "m", "team", api_dialect="generic"))
        path = store
        original = path.read_bytes()
        backend.backend_type = "anthropic"
        with pytest.raises(ConfigError, match="api_dialect"):
            save_backend(backend, preserve_api_dialect=True)
        with pytest.raises(ConfigError, match="api_dialect"):
            save_profile(LLMPreset("override", "m", "anthropic", api_dialect="generic"))
        assert path.read_bytes() == original

    @pytest.mark.parametrize("value", [True, "", "unknown", "generic"])
    def test_bad_yaml_dialect_rejected_without_rewriting(self, value, store):
        save_yaml_store(
            {"presets": {"anthropic": {"bad": {"model": "m", "api_dialect": value}}}}
        )
        path = store
        original = path.read_bytes()
        with pytest.raises(ConfigError, match="api_dialect"):
            load_presets()
        with pytest.raises(ConfigError, match="api_dialect"):
            set_default_model("openai/unchanged")
        assert path.read_bytes() == original
