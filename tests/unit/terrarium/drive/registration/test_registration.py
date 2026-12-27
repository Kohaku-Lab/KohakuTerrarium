"""Unit tests for :mod:`kohakuterrarium.terrarium.drive.registration.registration`.

Behavior asserts on the registration contract: descriptor validation, the
builtin generic registration's policy, manifest-descriptor construction (no
import), and lazy :func:`resolve_registration` (import only on enable, with
provenance-carrying typed errors).
"""

from dataclasses import replace

import pytest

from kohakuterrarium.terrarium.drive.errors import (
    DriveRegistrationIncompatibleError,
    DriveRegistrationNotFoundError,
    DriveValidationError,
)
from kohakuterrarium.terrarium.drive.registration.registration import (
    DriveRegistrationDescriptor,
    resolve_registration,
)

_THIS_MODULE = "kohakuterrarium.terrarium.drive.registration.registration"
_TEST_MODULE = __name__


class _CompatImpl:
    """A resolvable registration whose descriptor advertises schema [1,2],
    an ``actor`` verifier, a ``spec``/``verifier`` role split, and an
    ``api=1`` compatibility marker."""

    name = "custom"
    kind = "custom"
    schema_version = 2

    def descriptor(self) -> DriveRegistrationDescriptor:
        return DriveRegistrationDescriptor(
            name="custom",
            kind="custom",
            schema_version=2,
            min_schema_version=1,
            required_roles=frozenset({"spec"}),
            optional_roles=frozenset({"verifier"}),
            verifier_mode="actor",
            compatibility={"api": 1, "caps": {"api": 1}},
        )


class TestDescriptorValidation:
    @pytest.mark.parametrize(
        "wrong, named",
        [
            ({"name": " "}, "name"),
            ({"kind": ""}, "kind"),
            ({"schema_version": 0}, "schema_version"),
            ({"schema_version": True}, "schema_version"),
            ({"schema_version": 2, "min_schema_version": 3}, "min_schema_version"),
            ({"required_roles": frozenset({"bogus"})}, "bogus"),
            ({"module": "m.n"}, "class_name"),
            ({"verifier_mode": "whenever"}, "verifier_mode"),
        ],
    )
    def test_a_wrong_field_is_refused_by_name(self, wrong, named):
        fields = {"name": "n", "kind": "k", "schema_version": 1, **wrong}
        with pytest.raises(DriveValidationError, match=named):
            DriveRegistrationDescriptor(**fields)

    @pytest.mark.parametrize(
        ("options", "wrong"),
        [
            ({"a": 5, "mode": "x"}, None),
            ({"b": 2}, "unknown option 'b'"),
            ({"a": "five"}, "type 'int'"),
            ({"a": True}, "type 'int'"),
            ({"mode": "z"}, "one of"),
        ],
    )
    def test_options_are_checked_against_what_is_declared(self, options, wrong):
        descriptor = DriveRegistrationDescriptor(
            name="n",
            kind="k",
            schema_version=1,
            option_schema={
                "a": {"type": "int"},
                "mode": {"type": "str", "choices": ["x", "y"]},
            },
        )
        if wrong is None:
            descriptor.validate_options(options)
            assert descriptor.normalized_options(options) == options
            with pytest.raises(DriveValidationError, match="JSON"):
                descriptor.normalized_options({"a": object()})
            # It reads Drives of its own version only, when it names no older one.
            assert [descriptor.supports_schema(n) for n in (0, 1, 2)] == [0, 1, 0]
            newer = replace(descriptor, schema_version=3, min_schema_version=2)
            assert [newer.supports_schema(n) for n in (1, 2, 3, 4)] == [0, 1, 1, 0]
            return
        with pytest.raises(DriveValidationError, match=wrong):
            descriptor.validate_options(options)


class _ConfigurableRegistration:
    """A registration whose ``configure`` hook changes its behavior — the
    real-injection contract R1-17 requires."""

    name = "cfg"
    kind = "cfg"
    schema_version = 1

    def __init__(self):
        self.mode = "default"

    def descriptor(self) -> DriveRegistrationDescriptor:
        return DriveRegistrationDescriptor(
            name="cfg",
            kind="cfg",
            schema_version=1,
            option_defaults={"mode": "default"},
            option_schema={"mode": {"type": "str", "choices": ["default", "fast"]}},
        )

    def configure(self, options: dict) -> None:
        self.mode = options["mode"]


class _OptionlessRegistration:
    """Declares an option but exposes NO ``configure`` hook — a misconfiguration
    that must be rejected rather than silently dropping the option (R1-17)."""

    name = "opt"
    kind = "opt"
    schema_version = 1

    def descriptor(self) -> DriveRegistrationDescriptor:
        return DriveRegistrationDescriptor(
            name="opt", kind="opt", schema_version=1, option_defaults={"x": 0}
        )


class TestOptionInjection:
    """R1-17: effective options are validated and injected, not stored + ignored."""

    def test_non_default_option_changes_behavior(self):
        from kohakuterrarium.terrarium.drive.registration.registration import (
            apply_registration_options,
            effective_options,
        )

        reg = _ConfigurableRegistration()
        eff = apply_registration_options(reg, reg.descriptor(), {"mode": "fast"})
        assert reg.mode == "fast"  # the injected option actually changed behavior
        assert eff == {"mode": "fast"}
        assert effective_options(reg) == {"mode": "fast"}

    def test_non_empty_defaults_without_configure_rejected(self):
        from kohakuterrarium.terrarium.drive.registration.registration import (
            apply_registration_options,
        )

        # R1-17: even with NO caller override the effective set is the declared
        # default {"x": 0}; a registration that carries a default it cannot apply
        # (no configure hook) is rejected, not silently stamped-and-ignored.
        reg = _OptionlessRegistration()
        with pytest.raises(DriveValidationError, match="no configure"):
            apply_registration_options(reg, reg.descriptor(), None)


@pytest.mark.parametrize(
    ("change", "wrong"),
    [
        ({"name": None}, "needs 'name' and 'kind'"),
        ({"module": None, "class": None}, "needs .*module.* and .*class"),
        ({"schema_version": "x"}, "schema_version"),
    ],
)
def test_a_manifest_entry_that_is_not_whole_is_refused(change, wrong):
    entry = {"name": "g", "kind": "g", "module": "m", "class": "C", **change}
    entry = {key: value for key, value in entry.items() if value is not None}
    with pytest.raises(DriveValidationError, match=wrong):
        DriveRegistrationDescriptor.from_manifest("p", entry)


_CUSTOM = {
    "name": "custom",
    "kind": "custom",
    "module": _TEST_MODULE,
    "class": "_CompatImpl",
    "schema_version": 2,
    "min_schema_version": 1,
    "required_roles": ["spec"],
    "verifier_mode": "actor",
}
_INCOMPATIBLE = DriveRegistrationIncompatibleError


@pytest.mark.parametrize(
    ("change", "error", "word"),
    [
        ({}, None, ""),
        ({"compatibility": {"api": 2}}, _INCOMPATIBLE, "compatibility"),
        ({"compatibility": {"feature": "x"}}, _INCOMPATIBLE, "compatibility"),
        # In JSON true is not 1, inside a marker either.
        ({"compatibility": {"caps": {"api": True}}}, _INCOMPATIBLE, "compatibility"),
        ({"schema_version": 5}, _INCOMPATIBLE, "schema"),
        ({"required_roles": ["projection"]}, DriveValidationError, "role"),
        ({"verifier_mode": "two_party"}, DriveValidationError, "verifier_mode"),
    ],
)
def test_code_that_is_not_what_its_manifest_says_is_not_used(change, error, word):
    entry = DriveRegistrationDescriptor.from_manifest("pkg", {**_CUSTOM, **change})
    if error is None:
        assert resolve_registration(entry).kind == "custom"
        return
    with pytest.raises(error, match=word):
        resolve_registration(entry)


@pytest.mark.parametrize(
    ("module", "name", "error", "word"),
    [
        (None, None, DriveRegistrationNotFoundError, "no import target"),
        ("ghostpkg.nope", "X", DriveRegistrationNotFoundError, "ghostpkg"),
        (_THIS_MODULE, "NoSuch", DriveRegistrationNotFoundError, "not found"),
        (_THIS_MODULE, "ROLE_METHODS", DriveValidationError, "not a DriveRegistration"),
        (
            _THIS_MODULE,
            "DriveRegistrationDescriptor",
            DriveValidationError,
            "failed to instantiate",
        ),
        (
            _THIS_MODULE,
            "GenericDriveRegistration",
            DriveValidationError,
            "identity mismatch",
        ),
    ],
)
def test_a_class_that_cannot_be_used_is_named(module, name, error, word):
    entry = DriveRegistrationDescriptor(
        name="g", kind="g", schema_version=1, module=module, class_name=name
    )
    with pytest.raises(error, match=word):
        resolve_registration(entry)
