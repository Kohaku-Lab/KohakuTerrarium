"""Who may do what with a drive: its owner, the creature it is given to, a
privileged creature; and what stays possible when its kind cannot be loaded."""

from datetime import datetime, timezone

import pytest

from kohakuterrarium.terrarium.drive.acl import (
    DriveOperation as Op,
    allowed_actions,
    authorize,
)
from kohakuterrarium.terrarium.drive.errors import (
    DrivePermissionError,
    DriveRegistrationDisabledError,
    DriveRegistrationIncompatibleError,
)
from kohakuterrarium.terrarium.drive.models import (
    ActorRef,
    DriveAssignment,
    DriveRecord,
    DriveStatus as St,
)
from kohakuterrarium.terrarium.drive.registration.registration import (
    GenericDriveRegistration,
)
from kohakuterrarium.terrarium.drive.snapshot.snapshot import EnabledRegistrySnapshot

_NOW = datetime(2026, 7, 11, tzinfo=timezone.utc)
_KNOWN = EnabledRegistrySnapshot.build([GenericDriveRegistration()])
_NOTHING_LOADED = EnabledRegistrySnapshot.build([])

_USER = ActorRef("user", "alice")
_OWNER = ActorRef("creature", "owner1")
_WORKER = ActorRef("creature", "worker1")

_NO = DrivePermissionError
_OFF = DriveRegistrationDisabledError


def _drive(owner, status=St.ACTIVE, schema_version=1) -> DriveRecord:
    own = owner.kind == "creature"
    return DriveRecord(
        drive_id="d1",
        kind="generic",
        schema_version=schema_version,
        revision=1,
        title="t",
        spec={},
        presentation={},
        metadata={},
        scope_type="creature" if own else "graph",
        scope_id="owner1" if own else "g1",
        origin_scope_id="owner1" if own else "g1",
        status=status,
        status_reason=None,
        priority=0,
        policy_name="generic",
        created_by=owner,
        owner=owner,
        owner_scope="creature" if own else "actor",
        created_at=_NOW,
        updated_by=owner,
        updated_at=_NOW,
        lifecycle_epoch=0,
    )


def _given_to(creature_id: str) -> DriveAssignment:
    return DriveAssignment(
        drive_id="d1",
        assignment_id="a1",
        revision=1,
        lifecycle_epoch=0,
        assignee_graph_id="g1",
        assignment_state="assigned",
        updated_at=_NOW,
        assignee_creature_id=creature_id,
    )


def _check(refused, op, actor, drive, given, loaded, **more):
    if refused is None:
        authorize(op, actor, drive, given, loaded, **more)
        return
    with pytest.raises(refused):
        authorize(op, actor, drive, given, loaded, **more)


@pytest.mark.parametrize(
    "op, target, known, not_loaded",
    [
        (Op.READ, None, None, None),
        (Op.UPDATE, None, None, _OFF),
        (Op.REPORT_PROGRESS, None, None, None),
        (Op.PROPOSE_TERMINAL, None, None, _OFF),
        (Op.TRANSITION, St.PAUSED, None, None),
        (Op.TRANSITION, St.CANCELLED, None, None),
        (Op.TRANSITION, St.ACTIVE, None, _OFF),
        (Op.TRANSFER_OWNER, None, _NO, _NO),
        (Op.ASSIGN, None, _NO, _NO),
        (Op.RETIRE, None, _NO, _NO),
    ],
)
def test_the_owner(op, target, known, not_loaded):
    drive, given = _drive(_OWNER), _given_to("owner1")
    _check(known, op, _OWNER, drive, given, _KNOWN, target_status=target)
    _check(not_loaded, op, _OWNER, drive, given, _NOTHING_LOADED, target_status=target)


@pytest.mark.parametrize(
    "op, target, refused",
    [
        (Op.REPORT_PROGRESS, None, None),
        (Op.PROPOSE_TERMINAL, None, None),
        (Op.TRANSITION, St.WAITING, None),
        (Op.TRANSITION, St.BLOCKED, None),
        (Op.TRANSITION, St.ACTIVE, _NO),
        (Op.TRANSITION, St.CANCELLED, _NO),
        (Op.UPDATE, None, _NO),
        (Op.REASSIGN, None, _NO),
        (Op.RETIRE, None, _NO),
    ],
)
def test_the_creature_a_running_drive_of_the_user_is_given_to(op, target, refused):
    drive, given = _drive(_USER), _given_to("worker1")
    _check(refused, op, _WORKER, drive, given, _KNOWN, target_status=target)


@pytest.mark.parametrize(
    "status, refused",
    [
        (St.WAITING, None),
        (St.BLOCKED, None),
        (St.PAUSED, None),
        (St.CANCELLED, None),
        (St.DRAFT, _NO),
        (St.COMPLETED, _NO),
        (St.FAILED, _NO),
        (St.RETIRED, _NO),
    ],
)
def test_a_stopped_drive_runs_again_for_who_has_it_a_finished_one_does_not(
    status, refused
):
    drive, given = _drive(_USER, status), _given_to("worker1")
    again = {"target_status": St.ACTIVE}
    _check(refused, Op.TRANSITION, _WORKER, drive, given, _KNOWN, **again)
    offered = "transition" in allowed_actions(_WORKER, drive, given, _KNOWN)
    assert offered is (refused is None)
    _check(_NO, Op.TRANSITION, _WORKER, drive, _given_to("other"), _KNOWN, **again)
    _check(None, Op.TRANSITION, _USER, drive, given, _KNOWN, **again)
    if refused is None:
        _check(_OFF, Op.TRANSITION, _WORKER, drive, given, _NOTHING_LOADED, **again)


@pytest.mark.parametrize(
    "op", [Op.CREATE_GRAPH, Op.ASSIGN, Op.TRANSFER_OWNER, Op.RETIRE]
)
def test_the_rights_over_a_graph_come_with_the_privilege(op):
    new = op is Op.CREATE_GRAPH
    drive, given = (None, None) if new else (_drive(_USER), _given_to("worker1"))
    more = {"kind": "generic"} if new else {}
    _check(None, op, _OWNER, drive, given, _KNOWN, is_privileged=True, **more)
    _check(_NO, op, _OWNER, drive, given, _KNOWN, **more)


def test_a_kind_that_is_not_loaded_makes_no_drive_and_offers_what_stops_one():
    _check(_OFF, Op.CREATE_SELF, _OWNER, None, None, _NOTHING_LOADED, kind="generic")
    drive, given = _drive(_OWNER), _given_to("owner1")
    offered = allowed_actions(_OWNER, drive, given, _NOTHING_LOADED)
    assert {"transition", "read"} <= set(offered)
    assert not {"update", "propose_terminal"} & set(offered)


def test_a_drive_of_a_newer_schema_is_not_changed():
    drive = _drive(_OWNER, schema_version=2)
    newer = DriveRegistrationIncompatibleError
    _check(newer, Op.UPDATE, _OWNER, drive, _given_to("owner1"), _KNOWN)
