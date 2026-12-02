"""Unit tests for the studio.identity.* helpers.

Focuses on the wrapper logic + validation; the underlying
``kohakuterrarium.llm.profiles.resolve`` operations are mocked.
"""

from pathlib import Path

import pytest
import yaml

from kohakuterrarium.studio.identity import settings as settings_mod
from kohakuterrarium.studio.identity.llm import backends as backends_mod
from kohakuterrarium.studio.identity.llm import default as default_mod
from kohakuterrarium.studio.identity.llm import native_tools as native_mod
from kohakuterrarium.studio.identity.llm import profiles as profiles_mod

from kohakuterrarium.llm.profiles.resolve import LLMPreset, save_profile

from tests.unit._fakes.package_backend import (
    echo_backend,
    install_backend_package,
    install_harness_package,
    kt_home,  # noqa: F401
)

# ── llm_backends ────────────────────────────────────────────


class TestLlmBackends:
    def test_list_backends(self, monkeypatch):
        from kohakuterrarium.llm.profiles.resolve import LLMBackend

        backend = LLMBackend(
            name="openai",
            backend_type="openai",
            base_url="https://api.openai.com",
            api_key_env="OPENAI_API_KEY",
            provider_name="",
            provider_native_tools=("web_search",),
        )
        monkeypatch.setattr(backends_mod, "load_backends", lambda: {"openai": backend})
        monkeypatch.setenv("OPENAI_API_KEY", "test-credential")
        out = backends_mod.list_backends()
        assert out[0]["name"] == "openai"
        assert out[0]["built_in"] is True
        assert out[0]["has_token"] is True

    def test_get_backend(self, monkeypatch):
        monkeypatch.setattr(backends_mod, "load_backends", lambda: {"x": "BACKEND"})
        assert backends_mod.get_backend("x") == "BACKEND"
        assert backends_mod.get_backend("ghost") is None

    def test_save_backend_record_missing_fields(self):
        with pytest.raises(ValueError, match="required"):
            backends_mod.save_backend_record("", "openai")

    def test_save_backend_record_unsupported_type(self):
        with pytest.raises(ValueError, match="Unsupported"):
            backends_mod.save_backend_record("x", "garbage")

    def test_save_backend_record_success(self, monkeypatch):
        captured = []
        monkeypatch.setattr(backends_mod, "save_backend", lambda b: captured.append(b))
        out = backends_mod.save_backend_record(
            "mine", "openai", base_url="https://x", api_key_env="K"
        )
        assert out.name == "mine"
        assert captured

    def test_remove_backend(self, monkeypatch):
        monkeypatch.setattr(backends_mod, "delete_backend", lambda n: True)
        assert backends_mod.remove_backend("x") is True

    def test_is_provider_known_via_backend(self, monkeypatch):
        monkeypatch.setattr(backends_mod, "load_backends", lambda: {"openai": object()})
        assert backends_mod.is_provider_known("openai") is True

    def test_is_provider_known_via_keymap(self, monkeypatch):
        monkeypatch.setattr(backends_mod, "load_backends", lambda: {})
        monkeypatch.setattr(
            backends_mod, "PROVIDER_KEY_MAP", {"openai": "OPENAI_API_KEY"}
        )
        assert backends_mod.is_provider_known("openai") is True

    def test_is_provider_known_no(self, monkeypatch):
        monkeypatch.setattr(backends_mod, "load_backends", lambda: {})
        monkeypatch.setattr(backends_mod, "PROVIDER_KEY_MAP", {})
        assert backends_mod.is_provider_known("ghost") is False


class TestPackageBackendRecords:
    """Studio view of backend types and records contributed by packages."""

    def test_backend_types_list_builtins_then_packages(self, kt_home):
        install_backend_package(
            kt_home,
            "pkg-x",
            [echo_backend(display_name="Echo", credentials="external")],
        )
        rows = backends_mod.list_backend_types()
        assert [r["name"] for r in rows if r["source"] == "builtin"] == sorted(
            ["openai", "anthropic", "codex", "grok-subscription", "google-antigravity"]
        )
        assert rows[-1] == {
            "name": "echo",
            "display_name": "Echo",
            "description": "",
            "source": "package",
            "package": "pkg-x",
            "credentials": "external",
            "creature_class": "",
            "exclusive_models": False,
            "locked_creature": False,
            "exclusive_to": None,
        }

    def test_list_backends_marks_package_and_user_records(self, kt_home):
        install_backend_package(
            kt_home, "pkg-x", [echo_backend(credentials="external")]
        )
        rows = {r["name"]: r for r in backends_mod.list_backends()}
        assert rows["echo"]["source"] == "package"
        assert rows["echo"]["package"] == "pkg-x"
        assert rows["echo"]["credentials"] == "external"
        assert rows["echo"]["available"] is True
        assert rows["openai"]["source"] == "builtin"

        backends_mod.save_backend_record("echo-2", "echo")
        rows = {r["name"]: r for r in backends_mod.list_backends()}
        assert rows["echo-2"]["source"] == "user"
        assert rows["echo-2"]["package"] == "pkg-x"

    def test_selection_flags_reach_every_model_listing(self, kt_home):
        install_harness_package(kt_home, exclusive_models=True, locked_creature=True)
        install_backend_package(kt_home, "pkg-e", [echo_backend()])
        save_profile(LLMPreset(name="mine", model="m9", provider="fakeh"))
        class_id = backends_mod.package_backend("fakeh").creature_class

        types = {r["name"]: r for r in backends_mod.list_backend_types()}
        assert types["fakeh"]["exclusive_to"] == class_id
        assert types["fakeh"]["locked_creature"] is True
        assert types["fakeh"]["creature_class"] == class_id
        assert types["echo"]["exclusive_to"] is None
        assert types["openai"]["exclusive_to"] is None

        records = {r["name"]: r for r in backends_mod.list_backends()}
        assert records["fakeh"]["exclusive_to"] == class_id
        assert records["echo"]["exclusive_to"] is None
        assert records["openai"]["exclusive_to"] is None

        models = {(m["provider"], m["name"]): m for m in profiles_mod.list_all_models()}
        assert models[("fakeh", "h-1")]["exclusive_to"] == class_id
        assert models[("fakeh", "mine")]["exclusive_to"] == class_id
        assert all(
            m["exclusive_to"] is None
            for (provider, _), m in models.items()
            if provider != "fakeh"
        )

        [profile] = profiles_mod.list_profiles_payload()
        assert profile["exclusive_to"] == class_id

    def test_unflagged_backends_list_no_exclusivity(self, kt_home):
        install_harness_package(kt_home)
        types = {r["name"]: r for r in backends_mod.list_backend_types()}
        assert types["fakeh"]["exclusive_to"] is None
        assert types["fakeh"]["creature_class"]
        models = profiles_mod.list_all_models()
        assert {m["exclusive_to"] for m in models} == {None}

    def test_saving_a_record_never_persists_the_package_record(self, kt_home):
        install_backend_package(kt_home, "pkg-x", [echo_backend()])
        backends_mod.save_backend_record("mine", "openai", base_url="https://x")
        saved = yaml.safe_load((kt_home / "llm_profiles.yaml").read_text())
        assert set(saved["backends"]) == {"mine"}

    def test_unknown_type_still_rejected(self, kt_home):
        with pytest.raises(ValueError, match="Unsupported"):
            backends_mod.save_backend_record("x", "echo")


# ── llm_default ─────────────────────────────────────────────


class TestLlmDefault:
    def test_get_default(self, monkeypatch):
        monkeypatch.setattr(default_mod, "get_default_model", lambda: "openai/x")
        assert default_mod.get_default() == "openai/x"

    def test_set_default(self, monkeypatch):
        captured = []
        monkeypatch.setattr(
            default_mod, "set_default_model", lambda i: captured.append(i)
        )
        out = default_mod.set_default("openai/x")
        assert out == "openai/x"
        assert captured == ["openai/x"]

    def test_resolve_and_set_default_value_error(self, monkeypatch):
        def boom(n):
            raise ValueError("ambiguous")

        monkeypatch.setattr(default_mod, "get_profile_for_identifier", boom)
        ident, err = default_mod.resolve_and_set_default("name")
        assert ident == ""
        assert err == "ambiguous"

    def test_resolve_and_set_default_not_found(self, monkeypatch):
        monkeypatch.setattr(default_mod, "get_profile_for_identifier", lambda n: None)
        ident, err = default_mod.resolve_and_set_default("ghost")
        assert ident == ""
        assert "not found" in err

    def test_resolve_and_set_default_success(self, monkeypatch):
        from types import SimpleNamespace

        profile = SimpleNamespace(
            provider="openai", name="gpt-4", selected_variations={}
        )
        monkeypatch.setattr(
            default_mod, "get_profile_for_identifier", lambda n: profile
        )
        captured = []
        monkeypatch.setattr(
            default_mod, "set_default_model", lambda i: captured.append(i)
        )
        ident, err = default_mod.resolve_and_set_default("gpt-4")
        assert ident == "openai/gpt-4"
        assert err is None
        assert captured == ["openai/gpt-4"]

    def test_resolve_and_set_default_keeps_variation_selections(self, monkeypatch):
        # Rebuilding "provider/name" by hand dropped them, so
        # `kt model default x@reasoning=ultra` silently stored plain x.
        from types import SimpleNamespace

        profile = SimpleNamespace(
            provider="codex",
            name="gpt-6-astra",
            selected_variations={"reasoning": "ultra", "context": "1m"},
        )
        monkeypatch.setattr(
            default_mod, "get_profile_for_identifier", lambda n: profile
        )
        captured = []
        monkeypatch.setattr(
            default_mod, "set_default_model", lambda i: captured.append(i)
        )
        ident, err = default_mod.resolve_and_set_default(
            "gpt-6-astra@reasoning=ultra,context=1m"
        )
        assert err is None
        assert ident == "codex/gpt-6-astra@context=1m,reasoning=ultra"
        assert captured == [ident]

    def test_list_all_models_combined(self, monkeypatch):
        monkeypatch.setattr(default_mod, "list_all", lambda: [{"n": "x"}])
        assert default_mod.list_all_models_combined() == [{"n": "x"}]


# ── llm_profiles ────────────────────────────────────────────


class TestLlmProfiles:
    def test_split_identifier_qualified(self):
        assert profiles_mod.split_identifier("openai/x") == ("openai", "x")

    def test_split_identifier_bare(self):
        assert profiles_mod.split_identifier("bare") == ("", "bare")

    def test_get_profile_for_identifier_qualified(self, monkeypatch):
        called = []
        monkeypatch.setattr(
            profiles_mod,
            "get_profile",
            lambda bare, prov: called.append((bare, prov)) or "PROF",
        )
        out = profiles_mod.get_profile_for_identifier("openai/gpt")
        assert out == "PROF"
        assert called == [("gpt", "openai")]

    def test_save_profile_record_missing_fields(self):
        with pytest.raises(ValueError, match="required"):
            profiles_mod.save_profile_record("", "model", "openai")

    def test_save_profile_record_unknown_provider(self, monkeypatch):
        monkeypatch.setattr(profiles_mod, "load_backends", lambda: {})
        with pytest.raises(ValueError, match="Provider not found"):
            profiles_mod.save_profile_record("n", "m", "ghost")

    def test_save_profile_record_success(self, monkeypatch):
        monkeypatch.setattr(profiles_mod, "load_backends", lambda: {"openai": object()})
        captured = []
        monkeypatch.setattr(profiles_mod, "save_profile", lambda p: captured.append(p))
        out = profiles_mod.save_profile_record("n", "m", "openai", temperature=0.5)
        assert out.name == "n"
        assert captured

    def test_remove_profile_delegates(self, monkeypatch):
        called = []
        monkeypatch.setattr(
            profiles_mod,
            "delete_profile",
            lambda n, p="": called.append((n, p)) or True,
        )
        assert profiles_mod.remove_profile("n", "openai") is True

    def test_remove_profile_legacy_delegates(self, monkeypatch):
        called = []
        monkeypatch.setattr(
            profiles_mod,
            "delete_profile",
            lambda n, p="": called.append((n, p)) or False,
        )
        assert profiles_mod.remove_profile_legacy("n") is False

    def test_get_preset_definition_delegates(self, monkeypatch):
        captured = []
        monkeypatch.setattr(
            profiles_mod,
            "_get_preset_definition",
            lambda n, p="": captured.append((n, p)) or "DEF",
        )
        assert profiles_mod.get_preset_definition("n") == "DEF"

    def test_get_default_model_identifier(self, monkeypatch):
        monkeypatch.setattr(profiles_mod, "get_default_model", lambda: "openai/x")
        assert profiles_mod.get_default_model_identifier() == "openai/x"

    def test_set_default_model_identifier(self, monkeypatch):
        captured = []
        monkeypatch.setattr(
            profiles_mod, "set_default_model", lambda i: captured.append(i)
        )
        profiles_mod.set_default_model_identifier("openai/x")
        assert captured == ["openai/x"]

    def test_list_user_profile_keys(self, monkeypatch):
        monkeypatch.setattr(
            profiles_mod,
            "load_profiles",
            lambda: {("openai", "gpt"): "PROF"},
        )
        out = profiles_mod.list_user_profile_keys()
        assert ("openai", "gpt") in out

    def test_list_profiles_payload(self, monkeypatch):
        from types import SimpleNamespace

        # SimpleNamespace is a real collaborator — MagicMock(name=...)
        # would silently NOT set ``.name`` (reserved kwarg).
        profile = SimpleNamespace(
            name="gpt-4",
            model="gpt-4o",
            provider="openai",
            backend_type="openai",
            base_url="https://x",
            api_key_env="K",
            max_context=128000,
            context_window=200000,
            max_output=4096,
            temperature=0.5,
            reasoning_effort="medium",
            service_tier="",
            extra_body={},
            selected_variations={"a": "b"},
        )
        monkeypatch.setattr(
            profiles_mod,
            "load_profiles",
            lambda: {("openai", "gpt-4"): profile},
        )
        monkeypatch.setattr(profiles_mod, "load_presets", lambda: {})
        out = profiles_mod.list_profiles_payload()
        # Every profile field is projected into the payload dict.
        assert out == [
            {
                "name": "gpt-4",
                "model": "gpt-4o",
                "provider": "openai",
                "backend_type": "openai",
                "exclusive_to": None,
                "base_url": "https://x",
                "api_key_env": "K",
                "max_context": 128000,
                "context_window": 200000,
                "max_output": 4096,
                "temperature": 0.5,
                "reasoning_effort": "medium",
                "service_tier": "",
                "extra_body": {},
                "variation_groups": {},
                "selected_variations": {"a": "b"},
            }
        ]

    def test_list_all_models_passthrough(self, monkeypatch):
        monkeypatch.setattr(profiles_mod, "list_all", lambda: [{"x": 1}])
        assert profiles_mod.list_all_models() == [{"x": 1}]


# ── llm_native_tools ───────────────────────────────────────


class TestLlmNativeTools:
    def test_list_native_tools_passthrough(self, monkeypatch):
        sentinel = [{"name": "web_search", "provider": "openai"}]
        monkeypatch.setattr(native_mod, "list_provider_native_tools", lambda: sentinel)
        # Pure read-side wrapper — returns the catalog result unchanged.
        assert native_mod.list_native_tools() == sentinel


# ── settings ───────────────────────────────────────────────


class TestSettings:
    def test_config_paths(self):
        out = settings_mod.config_paths()
        assert "home" in out
        assert isinstance(out["home"], Path)

    def test_show_paths(self, capsys):
        rc = settings_mod.show_paths()
        assert rc == 0
        cap = capsys.readouterr()
        assert "home" in cap.out

    def test_show_path_none(self, capsys):
        rc = settings_mod.show_path(None)
        assert rc == 0

    def test_show_path_unknown(self, capsys):
        rc = settings_mod.show_path("ghost")
        assert rc == 1

    def test_show_path_known(self, capsys):
        rc = settings_mod.show_path("home")
        assert rc == 0

    def test_edit_config_unknown(self, capsys):
        rc = settings_mod.edit_config("ghost")
        assert rc == 1

    def test_edit_config_no_editor(self, monkeypatch, capsys):
        monkeypatch.delenv("EDITOR", raising=False)
        rc = settings_mod.edit_config("llm_profiles")
        assert rc == 1

    def test_edit_config_with_editor(self, monkeypatch, tmp_path):
        monkeypatch.setenv("EDITOR", "echo")
        # Override the config path to a temp location.
        target = tmp_path / "x.yaml"
        monkeypatch.setattr(
            settings_mod,
            "config_paths",
            lambda: {"llm_profiles": target},
        )
        rc = settings_mod.edit_config("llm_profiles")
        # The editor exits 0, so edit_config returns that exit code,
        # and the config file is created if it was missing.
        assert rc == 0
        assert target.exists()
