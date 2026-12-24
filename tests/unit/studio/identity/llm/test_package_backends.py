"""Unit tests for the studio.identity.* helpers.

Focuses on the wrapper logic + validation; the underlying
``kohakuterrarium.llm.profiles.resolve`` operations are mocked.
"""

import yaml

from kohakuterrarium.studio.identity.llm import backends as backends_mod
from kohakuterrarium.studio.identity.llm import default as default_mod
from kohakuterrarium.studio.identity.llm import profiles as profiles_mod

from kohakuterrarium.llm.profiles.resolve import (
    LLMPreset,
    save_profile,
)

from tests.unit._fakes.package_backend import (
    echo_backend,
    install_backend_package,
    install_harness_package,
    kt_home,  # noqa: F401
)

# ── llm_backends ────────────────────────────────────────────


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
            ["openai", "anthropic", "codex", "grok-subscription"]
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

    def test_saving_a_record_never_persists_the_package_record(self, kt_home):
        install_backend_package(kt_home, "pkg-x", [echo_backend()])
        backends_mod.save_backend_record("mine", "openai", base_url="https://x")
        saved = yaml.safe_load((kt_home / "llm_profiles.yaml").read_text())
        assert set(saved["backends"]) == {"mine"}


# ── llm_default ─────────────────────────────────────────────


class TestLlmDefault:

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
