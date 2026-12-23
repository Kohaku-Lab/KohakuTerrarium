"""Unit tests for ``llm/profiles/backend_registry.py`` — package-declared backend types."""

import pytest

from kohakuterrarium.errors import ConfigError, ExternalBackendBindingError
from kohakuterrarium.llm.profiles.backend_registry import (
    PackageBackendDescriptor,
    PackageBackendError,
    any_bound_backend,
    backend_doctor,
    bound_backend,
    ensure_unbound,
    exclusive_to,
    load_backend_class,
    load_creature_class,
    locked_backends,
    package_backend,
    package_backends,
)
from kohakuterrarium.llm.profiles.types import LLMBackend

from tests.unit._fakes.package_backend import (
    HARNESS_SOURCE,
    echo_backend,
    install_backend_package,
    install_harness_package,
    kt_home,  # noqa: F401
)


class TestDescriptorFromManifest:
    def test_valid_entry_keeps_every_field(self):
        d = PackageBackendDescriptor.from_manifest(
            "pkg",
            {
                "name": "echo",
                "module": "m",
                "class": "C",
                "display_name": "Echo",
                "description": "d",
                "credentials": "external",
                "provider_native_tools": ["img"],
            },
        )
        assert (d.name, d.module, d.class_name, d.package) == ("echo", "m", "C", "pkg")
        assert d.display_name == "Echo" and d.credentials == "external"
        assert d.provider_native_tools == ("img",)
        assert d.manages_own_credentials is True

    def test_class_name_alias_and_default_credentials(self):
        d = PackageBackendDescriptor.from_manifest(
            "pkg", {"name": "echo", "module": "m", "class_name": "C"}
        )
        assert d.class_name == "C"
        assert d.credentials == "api_key"
        assert d.manages_own_credentials is False

    @pytest.mark.parametrize(
        "entry, needle",
        [
            ({"module": "m", "class": "C"}, "'name'"),
            ({"name": "e", "class": "C"}, "'module'"),
            ({"name": "e", "module": "m"}, "'class'"),
            ({"name": "e", "module": "m", "class": "C", "credentials": "x"}, "x"),
            (
                {"name": "e", "module": "m", "class": "C", "subscription": "yes"},
                "subscription",
            ),
            (
                {
                    "name": "e",
                    "module": "m",
                    "class": "C",
                    "provider_native_tools": "t",
                },
                "provider_native_tools",
            ),
        ],
    )
    def test_bad_entry_raises_config_error_naming_package(self, entry, needle):
        with pytest.raises(ConfigError) as exc:
            PackageBackendDescriptor.from_manifest("bad-pkg", entry)
        assert "bad-pkg" in str(exc.value) and needle in str(exc.value)

    @pytest.mark.parametrize(
        ("said", "covered"),
        [
            ({}, False),
            ({"credentials": "external"}, True),
            ({"credentials": "external", "subscription": False}, False),
            ({"subscription": True}, True),
        ],
    )
    def test_a_login_of_its_own_is_a_subscription_unless_it_says_so(
        self, said, covered
    ):
        entry = {"name": "e", "module": "m", "class": "C", **said}
        descriptor = PackageBackendDescriptor.from_manifest("pkg", entry)
        assert descriptor.by_subscription is covered

    def test_to_backend_is_a_self_named_provider_record(self):
        d = PackageBackendDescriptor.from_manifest(
            "pkg",
            {
                "name": "echo",
                "module": "m",
                "class": "C",
                "provider_native_tools": ["t"],
            },
        )
        assert d.to_backend() == LLMBackend(
            name="echo",
            backend_type="echo",
            provider_name="echo",
            provider_native_tools=["t"],
        )


class TestPackageBackends:
    def test_no_packages_means_no_backends(self, kt_home):
        assert package_backends() == {}
        assert package_backend("echo") is None

    def test_scan_does_not_import_the_module(self, kt_home):
        install_backend_package(
            kt_home, "boom", [echo_backend()], source="raise RuntimeError('imported')\n"
        )
        assert package_backend("echo").package == "boom"
        with pytest.raises(PackageBackendError) as exc:
            load_backend_class("echo")
        assert "boom" in str(exc.value) and "imported" in str(exc.value)

    def test_builtin_type_name_is_skipped(self, kt_home):
        install_backend_package(kt_home, "p", [echo_backend("openai"), echo_backend()])
        assert set(package_backends()) == {"echo"}
        assert package_backend("openai") is None

    def test_malformed_entry_skipped_others_kept(self, kt_home):
        install_backend_package(
            kt_home, "p", [{"name": "broken", "module": "m"}, echo_backend()]
        )
        assert set(package_backends()) == {"echo"}

    def test_collision_blocks_only_the_clashing_name(self, kt_home):
        install_backend_package(kt_home, "a", [echo_backend()])
        install_backend_package(kt_home, "b", [echo_backend(), echo_backend("other")])
        assert set(package_backends()) == {"other"}
        assert package_backend("other").package == "b"
        with pytest.raises(ConfigError) as exc:
            package_backend("echo")
        assert "a" in str(exc.value) and "b" in str(exc.value)


class TestLoadBackendClass:
    def test_returns_the_provider_class(self, kt_home):
        install_backend_package(kt_home, "p", [echo_backend()])
        cls = load_backend_class("echo")
        assert cls.__name__ == "EchoProvider"
        assert callable(cls.from_profile)

    def test_unknown_backend(self, kt_home):
        with pytest.raises(PackageBackendError, match="No installed package"):
            load_backend_class("ghost")

    def test_missing_class(self, kt_home):
        install_backend_package(
            kt_home, "p", [{"name": "x", "module": "{module}", "class": "Nope"}]
        )
        with pytest.raises(PackageBackendError, match="Class not found"):
            load_backend_class("x")

    def test_class_without_from_profile(self, kt_home):
        install_backend_package(
            kt_home, "p", [{"name": "x", "module": "{module}", "class": "NoFactory"}]
        )
        with pytest.raises(PackageBackendError, match="from_profile"):
            load_backend_class("x")


class TestBackendDoctor:
    def test_returns_the_status_line(self, kt_home):
        install_backend_package(kt_home, "p", [echo_backend()])
        assert backend_doctor("echo") == "echo ready"

    def test_class_without_doctor_returns_none(self, kt_home):
        source = (
            "class Plain:\n"
            "    @classmethod\n"
            "    def from_profile(cls, profile):\n"
            "        return cls()\n"
        )
        install_backend_package(
            kt_home,
            "p",
            [{"name": "x", "module": "{module}", "class": "Plain"}],
            source=source,
        )
        assert backend_doctor("x") is None

    def test_failing_check_propagates(self, kt_home):
        source = (
            "class Bad:\n"
            "    @classmethod\n"
            "    def from_profile(cls, profile):\n"
            "        return cls()\n"
            "    @classmethod\n"
            "    def doctor(cls):\n"
            "        raise RuntimeError('not logged in')\n"
        )
        install_backend_package(
            kt_home,
            "p",
            [{"name": "x", "module": "{module}", "class": "Bad"}],
            source=source,
        )
        with pytest.raises(RuntimeError, match="not logged in"):
            backend_doctor("x")


class TestCreatureBinding:
    """``creature_class`` binds a backend to an external creature class."""

    def test_forms_of_creature_class(self):
        bare = PackageBackendDescriptor.from_manifest(
            "pkg", {"name": "h", "module": "m", "class": "C", "creature_class": "H"}
        )
        assert bare.creature_class == "m:H" and bare.is_bound
        full = PackageBackendDescriptor.from_manifest(
            "pkg", {"name": "h", "creature_class": "other.mod:H"}
        )
        assert full.creature_class == "other.mod:H"
        assert (full.module, full.class_name) == ("", "")
        plain = PackageBackendDescriptor.from_manifest(
            "pkg", {"name": "h", "module": "m", "class": "C"}
        )
        assert not plain.is_bound

    @pytest.mark.parametrize(
        "entry, needle",
        [
            ({"name": "h", "creature_class": "H"}, "creature_class"),
            ({"name": "h", "creature_class": "a:b:c"}, "creature_class"),
            ({"name": "h", "creature_class": "m:H", "class": "C"}, "'module'"),
            (
                {"name": "h", "creature_class": "m:H", "model_discovery": True},
                "model_discovery",
            ),
        ],
    )
    def test_bad_binding_entries(self, entry, needle):
        with pytest.raises(ConfigError, match=needle):
            PackageBackendDescriptor.from_manifest("pkg", entry)

    def test_load_creature_class_and_bound_lookup(self, kt_home):
        module = install_harness_package(kt_home)
        assert any_bound_backend()
        assert bound_backend("fakeh").package == "harness-pkg"
        cls = load_creature_class("fakeh")
        assert cls.__module__ == module and cls.__name__ == "FakeHarness"
        assert bound_backend("ghost") is None

    def test_unbound_backend_has_no_creature_class(self, kt_home):
        install_backend_package(kt_home, "p", [echo_backend()])
        assert not any_bound_backend()
        with pytest.raises(PackageBackendError, match="binds"):
            load_creature_class("echo")
        ensure_unbound("echo")

    def test_ensure_unbound_refuses_a_bound_backend(self, kt_home):
        install_harness_package(kt_home)
        with pytest.raises(ExternalBackendBindingError) as info:
            ensure_unbound("fakeh", "a summary model")
        assert "a summary model" in str(info.value)
        assert isinstance(info.value, ValueError)

    def test_bound_provider_class_needs_no_from_profile(self, kt_home):
        source = HARNESS_SOURCE.replace("def from_profile", "def _no_factory")
        install_harness_package(kt_home, source=source)
        assert load_backend_class("fakeh").__name__ == "HarnessProvider"

    def test_doctor_uses_the_creature_class_without_a_provider(self, kt_home):
        source = HARNESS_SOURCE.replace(
            "class FakeHarness(ScriptedExternalCreature):",
            "class FakeHarness(ScriptedExternalCreature):\n"
            "    @classmethod\n    def doctor(cls):\n        return 'creature ready'\n",
        )
        install_harness_package(kt_home, source=source, with_provider=False)
        with pytest.raises(PackageBackendError, match="no provider class"):
            load_backend_class("fakeh")
        assert backend_doctor("fakeh") == "creature ready"


class TestSelectionFlags:
    """``exclusive_models`` / ``locked_creature`` restrict model selection."""

    def test_flags_default_to_false(self):
        d = PackageBackendDescriptor.from_manifest(
            "pkg", {"name": "h", "creature_class": "m:H"}
        )
        assert (d.exclusive_models, d.locked_creature) == (False, False)
        assert d.exclusive_to is None

    def test_flags_are_read_and_exclusive_to_names_the_class(self):
        d = PackageBackendDescriptor.from_manifest(
            "pkg",
            {
                "name": "h",
                "creature_class": "m:H",
                "exclusive_models": True,
                "locked_creature": True,
            },
        )
        assert (d.exclusive_models, d.locked_creature) == (True, True)
        assert d.exclusive_to == "m:H"

    @pytest.mark.parametrize("flag", ["exclusive_models", "locked_creature"])
    def test_a_flag_needs_a_creature_class(self, flag):
        entry = {"name": "h", "module": "m", "class": "C", flag: True}
        with pytest.raises(ConfigError, match=f"{flag}.*creature_class"):
            PackageBackendDescriptor.from_manifest("pkg", entry)

    @pytest.mark.parametrize("flag", ["exclusive_models", "locked_creature"])
    def test_a_flag_must_be_a_boolean(self, flag):
        entry = {"name": "h", "creature_class": "m:H", flag: "yes"}
        with pytest.raises(ConfigError, match=f"{flag} must be true or false"):
            PackageBackendDescriptor.from_manifest("pkg", entry)

    def test_false_flags_need_no_creature_class(self):
        d = PackageBackendDescriptor.from_manifest(
            "pkg",
            {
                "name": "e",
                "module": "m",
                "class": "C",
                "exclusive_models": False,
                "locked_creature": False,
            },
        )
        assert not d.is_bound and d.exclusive_to is None

    def test_installed_flags_reach_the_lookups(self, kt_home):
        install_harness_package(kt_home, exclusive_models=True, locked_creature=True)
        install_backend_package(kt_home, "p", [echo_backend()])
        assert exclusive_to("fakeh") == package_backend("fakeh").creature_class
        assert exclusive_to("echo") is None
        assert exclusive_to("openai") is None
        assert exclusive_to("") is None
        assert list(locked_backends()) == ["fakeh"]

    def test_unflagged_bound_backend_restricts_nothing(self, kt_home):
        install_harness_package(kt_home)
        assert exclusive_to("fakeh") is None
        assert locked_backends() == {}
