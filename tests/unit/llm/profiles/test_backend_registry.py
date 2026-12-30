"""Model providers that a package brings: their entry, their class, their creature."""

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

PLAIN = {"name": "e", "module": "m", "class": "C"}


def _read(entry):
    return PackageBackendDescriptor.from_manifest("bad-pkg", entry)


@pytest.mark.parametrize(
    "entry, read",
    [
        (
            PLAIN,
            {
                "class_name": "C",
                "credentials": "api_key",
                "manages_own_credentials": False,
                "by_subscription": False,
                "is_bound": False,
                "exclusive_to": None,
            },
        ),
        ({"name": "e", "module": "m", "class_name": "C"}, {"class_name": "C"}),
        (
            {**PLAIN, "credentials": "external", "provider_native_tools": ["img"]},
            {
                "manages_own_credentials": True,
                "by_subscription": True,
                "provider_native_tools": ("img",),
            },
        ),
        (
            {**PLAIN, "credentials": "external", "subscription": False},
            {"by_subscription": False},
        ),
        ({**PLAIN, "subscription": True}, {"by_subscription": True}),
        ({**PLAIN, "creature_class": "H"}, {"creature_class": "m:H", "is_bound": True}),
        (
            {"name": "h", "creature_class": "other.mod:H"},
            {"creature_class": "other.mod:H", "module": "", "class_name": ""},
        ),
        (
            {**PLAIN, "exclusive_models": False, "locked_creature": False},
            {"is_bound": False, "exclusive_to": None},
        ),
        (
            {"name": "h", "creature_class": "m:H", "exclusive_models": True},
            {"exclusive_to": "m:H", "locked_creature": False},
        ),
    ],
)
def test_an_entry_of_a_manifest(entry, read):
    found = _read(entry)
    assert {name: getattr(found, name) for name in read} == read
    assert found.to_backend() == LLMBackend(
        name=entry["name"],
        backend_type=entry["name"],
        provider_name=entry["name"],
        provider_native_tools=entry.get("provider_native_tools", []),
    )


@pytest.mark.parametrize(
    "entry, words",
    [
        ({"module": "m", "class": "C"}, "'name'"),
        ({"name": "e", "class": "C"}, "'module'"),
        ({"name": "e", "module": "m"}, "'class'"),
        ({**PLAIN, "credentials": "odd"}, "odd"),
        ({**PLAIN, "subscription": "yes"}, "subscription"),
        ({**PLAIN, "provider_native_tools": "t"}, "provider_native_tools"),
        ({"name": "h", "creature_class": "H"}, "creature_class"),
        ({"name": "h", "creature_class": "a:b:c"}, "creature_class"),
        ({"name": "h", "creature_class": "m:H", "class": "C"}, "'module'"),
        (
            {"name": "h", "creature_class": "m:H", "model_discovery": True},
            "model_discovery",
        ),
        ({"name": "h", "creature_class": "m:H", "plan_windows": True}, "plan_windows"),
        ({**PLAIN, "exclusive_models": True}, "exclusive_models.*creature_class"),
        ({**PLAIN, "locked_creature": True}, "locked_creature.*creature_class"),
        (
            {"name": "h", "creature_class": "m:H", "locked_creature": "yes"},
            "locked_creature must be true or false",
        ),
    ],
)
def test_a_bad_entry_names_its_package(entry, words):
    with pytest.raises(ConfigError, match=words) as refused:
        _read(entry)
    assert "bad-pkg" in str(refused.value)


def test_bad_entries_and_shared_names_cost_only_themselves(kt_home):  # noqa: F811
    assert package_backends() == {} and package_backend("echo") is None
    broken = {"name": "broken", "module": "m"}
    own = [echo_backend("openai"), broken, echo_backend()]
    install_backend_package(kt_home, "a", own)
    assert set(package_backends()) == {"echo"}, "no package replaces a type of KT"
    install_backend_package(kt_home, "b", [echo_backend(), echo_backend("other")])
    assert set(package_backends()) == {"other"}
    with pytest.raises(ConfigError, match="'a'.*'b'|a.*b"):
        package_backend("echo")


def test_the_code_of_a_package_runs_when_its_class_is_needed(kt_home):  # noqa: F811
    broken = "raise RuntimeError('imported')\n"
    install_backend_package(kt_home, "boom", [echo_backend()], source=broken)
    assert package_backend("echo").package == "boom"
    with pytest.raises(PackageBackendError, match="boom.*imported"):
        load_backend_class("echo")


DOCTORS = """
class Plain:
    @classmethod
    def from_profile(cls, profile): return cls()

class Bad(Plain):
    @classmethod
    def doctor(cls): raise RuntimeError("not logged in")

class NoFactory: pass
"""


def test_the_class_of_a_provider_and_its_own_check(kt_home):  # noqa: F811
    install_backend_package(kt_home, "p", [echo_backend()])
    names = ("Plain", "Bad", "NoFactory", "Nope")
    entries = [{"name": n, "module": "{module}", "class": n} for n in names]
    install_backend_package(kt_home, "q", entries, source=DOCTORS)
    assert load_backend_class("echo").__name__ == "EchoProvider"
    assert backend_doctor("echo") == "echo ready"
    assert backend_doctor("Plain") is None
    with pytest.raises(RuntimeError, match="not logged in"):
        backend_doctor("Bad")
    for name, words in (
        ("ghost", "none that is"),
        ("Nope", "Class not found"),
        ("NoFactory", "from_profile"),
    ):
        with pytest.raises(PackageBackendError, match=words):
            load_backend_class(name)


def test_a_provider_bound_to_a_creature_class(kt_home):  # noqa: F811
    install_backend_package(kt_home, "p", [echo_backend()])
    assert not any_bound_backend()
    ensure_unbound("echo")
    with pytest.raises(PackageBackendError, match="binds"):
        load_creature_class("echo")
    # such a provider is made by its creature: it needs no from_profile
    source = HARNESS_SOURCE.replace("def from_profile", "def _no_factory")
    module = install_harness_package(kt_home, source=source)
    assert any_bound_backend() and bound_backend("ghost") is None
    assert bound_backend("fakeh").package == "harness-pkg"
    assert load_creature_class("fakeh").__module__ == module
    assert load_backend_class("fakeh").__name__ == "HarnessProvider"
    with pytest.raises(ExternalBackendBindingError, match="a summary model") as error:
        ensure_unbound("fakeh", "a summary model")
    assert isinstance(error.value, ValueError)
    assert exclusive_to("fakeh") is None and locked_backends() == {}


def test_what_a_package_keeps_for_its_own_creature(kt_home):  # noqa: F811
    install_backend_package(kt_home, "p", [echo_backend()])
    install_harness_package(kt_home, exclusive_models=True, locked_creature=True)
    assert exclusive_to("fakeh") == package_backend("fakeh").creature_class
    assert [exclusive_to(name) for name in ("echo", "openai", "")] == [None] * 3
    assert list(locked_backends()) == ["fakeh"]


def test_a_creature_class_can_check_itself(kt_home):  # noqa: F811
    head = "class FakeHarness(ScriptedExternalCreature):"
    check = "\n    @classmethod\n    def doctor(cls):\n        return 'ready'\n"
    source = HARNESS_SOURCE.replace(head, head + check)
    install_harness_package(kt_home, source=source, with_provider=False)
    with pytest.raises(PackageBackendError, match="no provider class"):
        load_backend_class("fakeh")
    assert backend_doctor("fakeh") == "ready"
