"""Unit tests for :mod:`kohakuterrarium.terrarium.drive.snapshot.snapshot`.

Behavior asserts on the enabled-registry snapshot: name/kind collision (with
provenance), immutability, load-time prompt normalization + byte caps
(optional oversize omitted, required oversize -> unavailable, aggregate budget),
broken-required-role -> unavailable, and derived availability against a record.
"""

from datetime import datetime, timezone

import pytest

from kohakuterrarium.terrarium.drive.errors import DriveValidationError
from kohakuterrarium.terrarium.drive.models import (
    ActorRef,
    DriveRecord,
    DriveStatus,
)
from kohakuterrarium.terrarium.drive.models import DriveAvailability as DA
from kohakuterrarium.terrarium.drive.registration.registration import (
    DriveProjection,
    DriveRegistrationDescriptor,
    Readiness,
    VerificationResult,
)
from kohakuterrarium.terrarium.drive.snapshot.snapshot import (
    EnabledRegistrySnapshot,
    availability_for_kind,
)

_NOW = datetime(2026, 7, 11, tzinfo=timezone.utc)


class _Reg:
    """Configurable in-process registration stub."""

    def __init__(
        self,
        name,
        kind,
        *,
        schema_version=1,
        min_schema_version=None,
        source_package=None,
        required=("spec",),
        optional=("prompt",),
        prompt=None,
    ):
        self.name = name
        self.kind = kind
        self.schema_version = schema_version
        self._min = min_schema_version
        self._src = source_package
        self._required = frozenset(required)
        self._optional = frozenset(optional)
        self._prompt = prompt

    def descriptor(self):
        return DriveRegistrationDescriptor(
            name=self.name,
            kind=self.kind,
            schema_version=self.schema_version,
            min_schema_version=self._min,
            source_package=self._src,
            required_roles=self._required,
            optional_roles=self._optional,
            prompt_contribution=self._prompt,
        )

    def validate_spec(self, spec):
        return None

    def validate_transition(self, before, proposal, context):
        return None

    def readiness(self, drive, deps, now):
        return Readiness(ready=True)

    def project_event(self, drive, assignment, reason):
        return DriveProjection(event_type="drive_ready")

    def verify_terminal(self, proposal, context):
        return VerificationResult(approved=True)

    def prompt_contribution(self):
        return self._prompt


class _MissingVerifier:
    """Declares a required 'verifier' role but does not implement it."""

    name = "broken"
    kind = "broken"
    schema_version = 1

    def descriptor(self):
        return DriveRegistrationDescriptor(
            name="broken",
            kind="broken",
            schema_version=1,
            required_roles=frozenset({"verifier"}),
        )


def _record(kind="generic", schema_version=1):
    return DriveRecord(
        drive_id="d1",
        kind=kind,
        schema_version=schema_version,
        revision=1,
        title="t",
        spec={},
        presentation={},
        metadata={},
        scope_type="creature",
        scope_id="c1",
        origin_scope_id="c1",
        status=DriveStatus.ACTIVE,
        status_reason=None,
        priority=0,
        policy_name="generic",
        created_by=ActorRef("creature", "c1"),
        owner=ActorRef("creature", "c1"),
        owner_scope="creature",
        created_at=_NOW,
        updated_by=ActorRef("creature", "c1"),
        updated_at=_NOW,
        lifecycle_epoch=0,
    )


class TestCollisions:
    def test_duplicate_name_is_hard_error_with_provenance(self):
        with pytest.raises(
            DriveValidationError, match="duplicate drive registration name 'x'"
        ):
            EnabledRegistrySnapshot.build(
                [
                    _Reg("x", "a", source_package="pkg-a"),
                    _Reg("x", "b", source_package="pkg-b"),
                ]
            )

    def test_duplicate_kind_is_hard_error_with_provenance(self):
        with pytest.raises(DriveValidationError) as exc:
            EnabledRegistrySnapshot.build(
                [
                    _Reg("first", "shared", source_package="pkg-a"),
                    _Reg("second", "shared", source_package="pkg-b"),
                ]
            )
        msg = str(exc.value)
        assert "kind 'shared'" in msg
        assert "pkg-a/first" in msg and "pkg-b/second" in msg


class TestPromptNormalization:

    @pytest.mark.parametrize("needed", [False, True])
    @pytest.mark.parametrize(
        "limits",
        [
            {"per_prompt_max_bytes": 900},
            {"per_prompt_max_bytes": 5000, "aggregate_prompt_max_bytes": 1500},
        ],
    )
    def test_a_prompt_too_long_is_left_out_or_ends_who_needs_it(self, needed, limits):
        """``a`` fits both limits, ``b`` neither the one for each nor the one for all."""
        required = ("spec", "prompt") if needed else ("spec",)
        snap = EnabledRegistrySnapshot.build(
            [
                _Reg("a", "a", prompt="x" * 800),
                _Reg("b", "b", required=required, optional=(), prompt="y" * 1000),
            ],
            **limits,
        )
        assert snap.get("a").prompt_text is not None
        assert snap.get("b").prompt_text is None
        assert snap.get("b").available is not needed
        assert ("prompt" in (snap.get("b").unavailable_reason or "")) is needed


class _NoneRequiredPrompt(_Reg):
    """Declares ``prompt`` required; its callable returns ``None``."""

    def __init__(self):
        super().__init__(
            "np", "np", required=("spec", "prompt"), optional=(), prompt=None
        )


class _RaisingRequiredPrompt(_Reg):
    """Declares ``prompt`` required; its callable raises."""

    def __init__(self):
        super().__init__(
            "rp", "rp", required=("spec", "prompt"), optional=(), prompt="ok"
        )

    def prompt_contribution(self):
        raise RuntimeError("prompt boom")


class _NonStringRequiredPrompt(_Reg):
    """Declares ``prompt`` required; its callable returns a non-string."""

    def __init__(self):
        super().__init__(
            "sp", "sp", required=("spec", "prompt"), optional=(), prompt="ok"
        )

    def prompt_contribution(self):
        return 123


class TestRequiredPromptFailClosed:
    """A REQUIRED prompt that raises / returns None / returns a non-string must
    fail closed (unavailable), same as a byte-budget overflow — never a silently
    prompt-less registration that still declares prompt required (R1-27 edge)."""

    @pytest.mark.parametrize(
        "reg",
        [_NoneRequiredPrompt(), _RaisingRequiredPrompt(), _NonStringRequiredPrompt()],
    )
    def test_broken_required_prompt_is_unavailable(self, reg):
        snap = EnabledRegistrySnapshot.build([reg])
        entry = snap.get(reg.name)
        assert entry.available is False
        assert "prompt" in (entry.unavailable_reason or "")
        assert snap.available_kinds() == frozenset()


class TestBrokenRequiredRole:
    def test_missing_required_role_makes_unavailable(self):
        snap = EnabledRegistrySnapshot.build([_MissingVerifier()])
        entry = snap.for_kind("broken")
        assert entry.available is False
        assert "verifier" in entry.unavailable_reason


class TestAvailabilityDerivation:

    def test_unknown_schema_version_is_incompatible(self):
        snap = EnabledRegistrySnapshot.build(
            [_Reg("generic", "generic", schema_version=1)]
        )
        assert availability_for_kind("generic", 2, snap) is DA.REGISTRATION_INCOMPATIBLE
