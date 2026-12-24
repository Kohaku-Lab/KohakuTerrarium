"""Unit tests for ``llm/presets/store.py`` — preset YAML I/O + migration.

Behavior-first: assert the exact ``(provider, name)``-keyed presets read
from both the nested and legacy-flat YAML layouts, migration, provider-priority resolution, and the serialised payload
shape. ``KT_CONFIG_DIR`` is a per-test tmp folder.
"""

import sys

import pytest

from kohakuterrarium.errors import ConfigError
from kohakuterrarium.llm.presets import catalog
from kohakuterrarium.llm.presets.changes import changes_of, with_changes
from kohakuterrarium.llm.presets.store import (
    load_presets,
    serialize_user_data,
    shipped_preset,
)
from kohakuterrarium.llm.profiles.backends import (
    load_backends,
    load_yaml_store,
    profiles_path,
    save_yaml_store,
)
from kohakuterrarium.llm.profiles.removal import delete_backend
from kohakuterrarium.llm.profiles.resolve import (
    create_preset,
    delete_profile,
    get_profile,
    list_all,
    save_profile,
    set_default_model,
)
from kohakuterrarium.llm.profiles.types import LLMBackend, LLMPreset
from tests.unit._fakes.package_backend import echo_backend, install_backend_package

OPENAI_URL = "https://api.openai.com/v1"


@pytest.fixture(autouse=True)
def isolated_store(tmp_path, monkeypatch):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))


class TestLoadPresets:
    def test_valid_name_model_and_its_sibling_survive_later_creations(self):
        for name in ("custom", "model", "added-later"):
            create_preset(LLMPreset(name=name, provider="openai", model="remote-id"))
        assert set(load_presets()) == {
            ("openai", "custom"),
            ("openai", "model"),
            ("openai", "added-later"),
        }

    def test_current_and_legacy_presets_survive_rewrite_with_current_keys_winning(self):
        save_yaml_store(
            {
                "version": 3,
                "profiles": {
                    "older": {"provider": "openai", "model": "legacy-only"},
                    "both": {"provider": "openai", "model": "legacy-value"},
                },
                "presets": {
                    "openai": {"both": {"model": "current-value", "temperature": 0.25}},
                    "other": {"provider": "openai", "model": "flat-in-presets"},
                },
            }
        )
        set_default_model("openai/both")
        loaded = load_presets()
        assert {key: p.model for key, p in loaded.items()} == {
            ("openai", "both"): "current-value",
            ("openai", "older"): "legacy-only",
            ("openai", "other"): "flat-in-presets",
        }
        assert loaded[("openai", "both")].temperature == 0.25

    @pytest.mark.parametrize(
        "unreadable",
        [
            "malformed bucket",
            {"stray": {"model": "no-provider"}},
            {"openai": {"broken": "invalid entry"}},
        ],
    )
    def test_partial_migrations_never_discard_the_unreadable_record(
        self, tmp_path, unreadable
    ):
        save_yaml_store(
            {
                "presets": {"openai": {"visible": {"model": "working"}}},
                "profiles": unreadable,
            }
        )
        path = tmp_path / "llm_profiles.yaml"
        original = path.read_bytes()
        assert ("openai", "visible") in load_presets()
        with pytest.raises(ConfigError, match="llm_profiles.yaml"):
            create_preset(LLMPreset(name="new", model="new", provider="openai"))
        assert path.read_bytes() == original

    def test_failed_file_read_leaves_store_intact_and_is_reported_by_inventory(
        self, tmp_path, monkeypatch
    ):
        save_yaml_store(
            {"presets": {"openai": {"manual": {"model": "private-model-name"}}}}
        )
        path = tmp_path / "llm_profiles.yaml"
        original = path.read_bytes()
        read_text = type(path).read_text

        def deny_profile_read(file, *args, **kwargs):
            if file == path:
                raise PermissionError("private-model-name")
            return read_text(file, *args, **kwargs)

        with monkeypatch.context() as patch:
            patch.setattr(type(path), "read_text", deny_profile_read)
            for action in (list_all, lambda: set_default_model("openai/manual")):
                with pytest.raises(
                    ConfigError, match="Cannot read llm_profiles.yaml"
                ) as caught:
                    action()
                assert "private-model-name" not in str(caught.value)
        assert path.read_bytes() == original
        assert ("openai", "manual") in load_presets()

    @pytest.mark.parametrize(
        "content",
        [
            "presets:\n  openai:\n    hand-a: {model: a}\n  openai:\n    hand-b: {model: b}\n",
            "presets: {openai: {hand-b: {model: a}, hand-b: {model: b}}}",
            "presets: {openai: {hand-b: {model: b, extra_body: {flag: a, flag: b}}}}",
            "presets: {openai: {hand-b: {model: b, extra_body: {true: a, yes: b}}}}",
        ],
    )
    def test_duplicate_keys_refuse_inventory_and_rewrite(self, tmp_path, content):
        path = tmp_path / "llm_profiles.yaml"
        path.write_bytes(content.encode())
        for action in (list_all, lambda: set_default_model("openai/hand-b")):
            with pytest.raises(ConfigError, match="Duplicate mapping key .*line"):
                action()
        assert path.read_bytes() == content.encode()

    def test_invalid_typed_yaml_key_still_reports_a_config_error(self, tmp_path):
        path = tmp_path / "llm_profiles.yaml"
        original = b"presets: {!!seq invalid: value}"
        path.write_bytes(original)
        with pytest.raises(ConfigError, match="Cannot read llm_profiles.yaml"):
            set_default_model("openai/example")
        assert path.read_bytes() == original

    def test_yaml_merges_allow_explicit_overrides_and_multiple_anchors(self, tmp_path):
        path = tmp_path / "llm_profiles.yaml"
        path.write_text(
            "presets:\n  openai:\n"
            "    first: &first {model: a, max_context: 10000}\n"
            "    second: &second {<<: *first, model: b, temperature: 0.25}\n"
            "    shared: {<<: [*second, *first], model: c}\n",
            encoding="utf-8",
        )
        set_default_model("openai/shared")
        presets = load_presets()
        assert {k: p.model for k, p in presets.items()} == {
            ("openai", "first"): "a",
            ("openai", "second"): "b",
            ("openai", "shared"): "c",
        }
        shared = presets[("openai", "shared")]
        assert (shared.max_context, shared.temperature) == (10000, 0.25)

    def test_ambiguous_legacy_entry_does_not_erase_nested_preset(self, tmp_path):
        path = tmp_path / "llm_profiles.yaml"
        data = {
            "presets": {
                "openai": {
                    "model": "legacy",
                    "provider": "openai",
                    "manual": {"model": "mine"},
                }
            }
        }
        save_yaml_store(data)
        original = path.read_bytes()
        with pytest.raises(ConfigError, match="presets.openai.manual"):
            set_default_model("openai/openai")
        assert path.read_bytes() == original

    def test_model_keys_inside_legacy_preset_fields_survive_migration(self):
        extra = {"model": "sent-upstream", "custom": {"model": "another"}}
        variations = {"style": {"chat": {"model": "other-model"}}}
        save_yaml_store(
            {
                "profiles": {
                    "old": {
                        "model": "m",
                        "provider": "openai",
                        "extra_body": extra,
                        "variation_groups": variations,
                    }
                }
            }
        )
        set_default_model("openai/old")
        saved = load_presets()[("openai", "old")]
        assert (saved.extra_body, saved.variation_groups) == (extra, variations)

    @pytest.mark.parametrize(
        "stored, found",
        [
            ({"version": 3}, []),
            ({"presets": {"old": {"model": "m", "provider": "openai"}}}, ["old"]),
            ({"profiles": {"old": {"model": "m", "provider": "openai"}}}, ["old"]),
            (
                {
                    "presets": {"a": {"model": "m", "provider": "openai"}},
                    "profiles": {"b": {"model": "m", "provider": "openai"}},
                },
                ["a", "b"],
            ),
            (
                {"presets": {"a": {"model": "m", "base_url": OPENAI_URL}, "junk": "x"}},
                ["a"],
            ),
            ({"presets": {"orphan": {"model": "x"}}}, []),
            (
                {
                    "presets": {
                        "openai": {"good": {"model": "m"}, "junk": "x"},
                        "broken": "x",
                    }
                },
                ["good"],
            ),
        ],
    )
    def test_the_layouts_of_the_file(self, stored, found):
        save_yaml_store(stored)
        presets = load_presets()
        assert set(presets) == {("openai", name) for name in found}
        assert all(preset.model == "m" for preset in presets.values())


SHIPPED = {
    "model": "gpt-9",
    "max_context": 400_000,
    "max_output": 32_000,
    "temperature": 0.5,
    "extra_body": {"reasoning": {"effort": "high", "summary": "auto"}},
    "variation_groups": {"speed": {"fast": {"service_tier": "priority"}}},
}
KEY = ("openai", "gpt-9")


class TestAChangedBuiltInModel:
    """The file holds what differs; the rest is the model as it is shipped now."""

    @pytest.fixture(autouse=True)
    def ship(self, monkeypatch):
        def ship(**newer):
            data = {**SHIPPED, **newer}
            monkeypatch.setitem(catalog.get_all_presets(), KEY, data)

        ship()
        return ship

    def change(self, **fields):
        save_profile(LLMPreset("gpt-9", provider="openai", **{**SHIPPED, **fields}))
        return load_yaml_store().get("presets", {}).get("openai", {}).get("gpt-9")

    def test_nested_values_and_removed_ones_are_kept_apart_from_an_update(self, ship):
        effort = {"reasoning": {"effort": "low"}}
        stored = self.change(temperature=None, extra_body=effort)
        assert stored == {
            "changes": {"extra_body": effort},
            "removed": [["temperature"], ["extra_body", "reasoning", "summary"]],
        }
        ship(
            model="gpt-9.1",
            temperature=0.7,
            extra_body={"reasoning": {"effort": "max", "tools": True}},
        )
        set_default_model("openai/gpt-9")
        now = load_presets()[KEY]
        assert (now.model, now.temperature) == ("gpt-9.1", None)
        assert now.extra_body == {"reasoning": {"effort": "low", "tools": True}}
        assert load_yaml_store()["presets"]["openai"]["gpt-9"] == stored

    def test_the_value_of_kt_again_leaves_nothing_behind(self):
        assert self.change(max_output=8) == {"changes": {"max_output": 8}}
        assert self.change() is None
        assert not delete_profile("gpt-9", "openai")

    def test_a_whole_copy_of_an_earlier_version_stays_until_it_is_changed(self, ship):
        copy = {**SHIPPED, "max_context": 1_000}
        save_yaml_store({"version": 3, "presets": {"openai": {"gpt-9": copy}}})
        ship(max_output=64_000)
        set_default_model("openai/gpt-9")
        kept = load_presets()[KEY]
        assert (kept.max_context, kept.max_output) == (1_000, 32_000)
        assert load_yaml_store()["presets"]["openai"]["gpt-9"]["model"] == "gpt-9"
        assert self.change(max_context=1_000, max_output=64_000) == {
            "changes": {"max_context": 1_000}
        }

    def test_changes_wait_while_their_model_is_not_shipped(self, monkeypatch):
        stored = self.change(max_context=1_000)
        with monkeypatch.context() as gone:
            gone.delitem(catalog.get_all_presets(), KEY)
            assert KEY not in load_presets()
            set_default_model("openai/gpt-5.6-sol")
            assert load_yaml_store()["presets"]["openai"]["gpt-9"] == stored
        assert load_presets()[KEY].max_context == 1_000

    def test_every_built_in_model_as_the_page_shows_it_has_no_difference(self):
        for row in list_all():
            shipped = shipped_preset(row["provider"], row["name"])
            shown = LLMPreset.from_dict(row["name"], row)
            shown.inherit_context_fold(shipped)
            shown.background = shipped.background
            shown.provider_native_tools = shipped.provider_native_tools
            assert changes_of(shipped, shown) is None, row["name"]
            assert with_changes(shipped, {"changes": {}}) == shipped


class TestWhatIsWritten:
    def test_only_what_the_user_set(self, tmp_path, monkeypatch):
        assert serialize_user_data({}, {}) == {"version": 3}
        monkeypatch.setattr(sys, "path", list(sys.path))
        install_backend_package(tmp_path, "p", [echo_backend()])
        shipped = {"openai": load_backends()["openai"], "echo": load_backends()["echo"]}
        assert "backends" not in serialize_user_data({}, shipped)
        own = {
            "echo": LLMBackend("echo", "echo", "u", provider_name="echo"),
            "mine": LLMBackend("mine", "openai", "u"),
        }
        assert set(serialize_user_data({}, own)["backends"]) == {"echo", "mine"}

    def test_a_preset_stands_below_its_provider(self):
        preset = LLMPreset(name="rt", model="m", provider="openai", max_output=999)
        data = serialize_user_data({("openai", "rt"): preset}, {}, default_model="x")
        assert data["default_model"] == "x"
        assert "provider" not in data["presets"]["openai"]["rt"]
        save_yaml_store(data)
        assert load_presets() == {("openai", "rt"): preset}

    def test_the_sizes_in_an_old_group_stay_as_they_were(self):
        sizes = {"200k": {"max_context": 200000}, "long": {"max_context": 1000000}}
        legacy = {
            "model": "claude-x",
            "max_context": 200000,
            "max_output": 65536,
            "variation_groups": {"context": sizes},
        }
        save_yaml_store({"version": 3, "presets": {"anthropic": {"cc": legacy}}})
        loaded = load_presets()
        assert loaded["anthropic", "cc"].context_window == 1000000
        data = serialize_user_data(loaded, {})
        assert data["presets"]["anthropic"]["cc"] == legacy

    def test_the_models_of_sub_agents_and_children_keep_their_names(self):
        named = {"researcher": "anthropic/claude-sonnet", "Reviewer": "raw-model"}
        children = {"default": "openrouter/cheap", "@biome/creatures/swe": "codex/gpt"}
        blank = {"blank": "  ", "": "openai/missing"}
        data = serialize_user_data(
            {}, {}, subagent_models=named, child_models={**children, **blank}
        )
        assert data["subagent_models"] == named
        assert data["child_models"] == children


HAND_WRITTEN = """\
# My models. Do not touch the relay.
version: 3
default_model: relay/big   # the good one
notes: written by hand

backends:
  # everything of OpenRouter goes through the office
  openrouter:
    backend_type: openai
    base_url: https://office.example/v1
    api_key_env: OPENROUTER_API_KEY
    owner: Bea
  relay:
    backend_type: openai
    base_url: "https://relay.example/v1"
  openai: {backend_type: openai, base_url: https://api.openai.com/v1, api_key_env: OPENAI_API_KEY, parallel: false}
presets:
  relay:
    big:
      model: big-1  # 1 of 2
      max_context: 1000
      max_output: 100
      price_note: cheap at night
    small: {model: small-1}
"""


class TestAFileWrittenByHand:
    """Saving one setting leaves everything else of the user's file as it is."""

    @pytest.fixture(autouse=True)
    def file(self):
        profiles_path().parent.mkdir(parents=True, exist_ok=True)
        profiles_path().write_text(HAND_WRITTEN, encoding="utf-8")

    def text(self):
        return profiles_path().read_text(encoding="utf-8")

    def test_one_setting_changes_one_line(self):
        set_default_model("relay/small")
        changed = HAND_WRITTEN.replace("relay/big ", "relay/small ")
        assert self.text().split() == changed.split()
        assert load_backends()["openrouter"].base_url == "https://office.example/v1"
        assert load_backends()["openai"].parallel is False

    def test_what_is_added_and_deleted_leaves_the_rest(self):
        create_preset(LLMPreset(name="new", model="new-1", provider="openrouter"))
        assert get_profile("openrouter/new").base_url == "https://office.example/v1"
        delete_backend("relay", presets=True)
        text = self.text()
        assert "relay.example" not in text and "price_note" not in text
        for kept in ("# My models.", "notes: written", "# everything of", "owner: Bea"):
            assert kept in text

    def test_a_preset_written_without_its_provider_above_it_keeps_its_note(self):
        profiles_path().write_text(
            "presets:\n  one: {provider: openai, model: m, note: mine}\n",
            encoding="utf-8",
        )
        set_default_model("openai/one")
        assert load_yaml_store()["presets"] == {
            "openai": {"one": {"model": "m", "note": "mine"}}
        }

    @pytest.mark.parametrize(
        "written",
        [
            "x: &a {model: m}\npresets: {openai: {one: {<<: *a, max_output: 9}}}\n",
            "\ufeff# marked\r\npresets:\r\n  openai:\r\n    one: {model: m, max_output: 9}\r\n",
        ],
        ids=["anchors", "windows"],
    )
    def test_other_ways_to_write_yaml_are_saved_right(self, written):
        profiles_path().write_bytes(written.encode("utf-8"))
        set_default_model("openai/one")
        preset = load_presets()[("openai", "one")]
        assert (preset.model, preset.max_output) == ("m", 9)
        assert get_profile("openai/one").model == "m"
