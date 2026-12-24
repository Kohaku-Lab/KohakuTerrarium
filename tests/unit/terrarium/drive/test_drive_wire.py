"""Unit tests for :mod:`kohakuterrarium.terrarium.drive.wire`."""

from datetime import datetime, timedelta, timezone

import pytest

from kohakuterrarium.terrarium.drive import wire
from kohakuterrarium.terrarium.drive.errors import DriveValidationError
from kohakuterrarium.terrarium.drive.models import (
    ActorRef,
    DriveAssignment,
    DriveAuditRecord,
    DriveDelivery,
    DriveProgress,
    DriveRecord,
    DriveStatus,
    DriveStatusChange,
)
from kohakuterrarium.terrarium.drive.requests import (
    CreateDriveRequest,
    DriveQuery,
    DriveTransitionProposal,
)

NOW = datetime(2026, 7, 11, 12, 0, tzinfo=timezone.utc)
LATER = NOW + timedelta(hours=2)
C1 = ActorRef("creature", "c1")
USER = ActorRef("user", "alice")


def make_record(**overrides):
    base = dict(
        drive_id="d1",
        kind="generic",
        schema_version=1,
        revision=3,
        title="t",
        spec={"instruction": "watch"},
        presentation={"label": "Deploy"},
        metadata={"parent_drive_id": "d0"},
        scope_type="graph",
        scope_id="g1",
        origin_scope_id="g0",
        status=DriveStatus.WAITING,
        status_reason="awaiting dep",
        priority=7,
        policy_name="generic",
        created_by=C1,
        owner=USER,
        owner_scope="actor",
        created_at=NOW,
        updated_by=C1,
        updated_at=LATER,
        lifecycle_epoch=2,
        terminal_evidence={"hash": "abc"},
        not_before=NOW,
        expires_at=LATER,
        dependency_ids=("dep1", "dep2"),
        policy_options={"split_policy": "orphan"},
    )
    base.update(overrides)
    return DriveRecord(**base)


def make_assignment():
    return DriveAssignment(
        drive_id="d1",
        assignment_id="a1",
        revision=3,
        lifecycle_epoch=2,
        assignee_graph_id="g1",
        assignment_state="assigned",
        updated_at=NOW,
        assignee_creature_id="worker",
        lease_owner="node-1",
        lease_expires_at=LATER,
        assigned_by=C1,
        assigned_at=NOW,
    )


def make_delivery():
    return DriveDelivery(
        delivery_id="del1",
        drive_id="d1",
        drive_revision=3,
        lifecycle_epoch=2,
        assignment_id="a1",
        assignee_creature_id="worker",
        reason="ready",
        state="admitted",
        attempt=1,
        available_at=NOW,
        created_at=NOW,
        readiness_generation=4,
        claimed_at=NOW,
        admitted_at=LATER,
        last_error=None,
        ack_reason="user_interrupted",
    )


# ---------------------------------------------------------------------------
# round trips (generic pack/unpack dispatch)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "obj",
    [
        make_record(),
        make_assignment(),
        make_delivery(),
        DriveProgress(
            progress_id="p1",
            drive_id="d1",
            actor=C1,
            summary="halfway",
            created_at=NOW,
            evidence={"k": "v"},
        ),
        DriveAuditRecord(
            audit_id="au1",
            drive_id="d1",
            revision=4,
            lifecycle_epoch=2,
            actor=C1,
            operation="transition",
            created_at=NOW,
            before_status=DriveStatus.ACTIVE,
            after_status=DriveStatus.COMPLETED,
            summary="done",
            details={"note": "ok"},
        ),
        CreateDriveRequest(
            kind="generic",
            title="obj",
            scope_type="creature",
            scope_id="c1",
            owner=C1,
            owner_scope="creature",
            created_by=C1,
            not_before=NOW,
            dependency_ids=("x",),
            idempotency_key="req-1",
        ),
        DriveTransitionProposal(
            proposal_id="pr1",
            drive_id="d1",
            target_status=DriveStatus.COMPLETED,
            proposed_by=C1,
            created_at=NOW,
            reason="finished",
            evidence={"log": "ok"},
            expected_revision=5,
        ),
    ],
)
def test_generic_round_trip(obj):
    payload = wire.pack(obj)
    assert payload["wire_schema"] == wire.WIRE_SCHEMA_VERSION
    restored = wire.unpack(payload)
    assert restored == obj
    assert type(restored) is type(obj)


def test_the_status_change_is_kept_and_old_records_have_none():
    change = DriveStatusChange(before=DriveStatus.PAUSED, by=USER, at=NOW)
    payload = wire.pack_drive_record(make_record(status_change=change))
    data = payload["data"]
    assert data["status_change"] == {
        "before": "paused",
        "by": "user:alice",
        "at": "2026-07-11T12:00:00+00:00",
    }
    assert wire.unpack_drive_record(payload).status_change == change
    del data["status_change"]
    assert wire.unpack_drive_record(payload).status_change is None


def test_query_round_trip_with_statuses_kinds_owner():
    q = DriveQuery(
        graph_id="g1",
        statuses=frozenset({DriveStatus.ACTIVE, DriveStatus.WAITING}),
        kinds=frozenset({"generic", "goal"}),
        owner=USER,
        limit=25,
    )
    back = wire.unpack(wire.pack(q))
    assert back.statuses == q.statuses
    assert back.kinds == q.kinds
    assert back.owner == USER
    assert back.limit == 25


# ---------------------------------------------------------------------------
# version / type / malformed handling
# ---------------------------------------------------------------------------


def test_unknown_wire_version_rejected():
    payload = wire.pack(make_record())
    payload["wire_schema"] = 999
    with pytest.raises(DriveValidationError):
        wire.unpack(payload)
    with pytest.raises(DriveValidationError):
        wire.unpack_drive_record(payload)


def test_unknown_wire_type_rejected():
    payload = wire.pack(make_record())
    payload["wire_type"] = "drive_unicorn"
    with pytest.raises(DriveValidationError):
        wire.unpack(payload)


def test_specific_unpacker_rejects_wrong_type():
    payload = wire.pack(make_assignment())
    with pytest.raises(DriveValidationError):
        wire.unpack_drive_record(payload)


@pytest.mark.parametrize("payload", [None, 42, "x", [], ("a",)])
def test_non_dict_payload_rejected(payload):
    with pytest.raises(DriveValidationError):
        wire.unpack(payload)


def test_missing_required_identity_field_fails_closed():
    payload = wire.pack(make_record())
    payload["data"].pop("drive_id")
    with pytest.raises(DriveValidationError):
        wire.unpack(payload)


def test_bad_datetime_and_status_fail_closed():
    payload = wire.pack(make_record())
    payload["data"]["created_at"] = "not-a-date"
    with pytest.raises(DriveValidationError):
        wire.unpack(payload)
    payload2 = wire.pack(make_record())
    payload2["data"]["status"] = "sleeping"
    with pytest.raises(DriveValidationError):
        wire.unpack(payload2)


def test_pack_unknown_type_rejected():
    with pytest.raises(DriveValidationError):
        wire.pack(object())


# ---------------------------------------------------------------------------
# unknown / extra fields cannot overwrite framework identity
# ---------------------------------------------------------------------------


def test_datetime_z_suffix_is_accepted():
    payload = wire.pack(make_record())
    payload["data"]["created_at"] = "2026-07-11T12:00:00Z"
    back = wire.unpack(payload)
    assert back.created_at == NOW


# ---------------------------------------------------------------------------
# fail-closed coercion of individual field types
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "field,bad_value",
    [
        ("created_at", 12345),  # datetime field given a non-string
        ("owner", 99),  # actor field given a non-string
        ("spec", 42),  # dict field given a non-dict
        ("dependency_ids", "dep1"),  # sequence field given a bare string
    ],
)
def test_wrong_field_type_fails_closed(field, bad_value):
    payload = wire.pack(make_record())
    payload["data"][field] = bad_value
    with pytest.raises(DriveValidationError):
        wire.unpack(payload)


def test_omitted_optional_collections_default_to_empty():
    payload = wire.pack(make_record())
    for key in ("dependency_ids", "policy_options", "spec"):
        payload["data"].pop(key)
    back = wire.unpack(payload)
    assert back.dependency_ids == ()
    assert back.policy_options == {}
    assert back.spec == {}
