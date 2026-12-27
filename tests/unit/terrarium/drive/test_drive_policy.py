"""Unit tests for :mod:`kohakuterrarium.terrarium.drive.policy`."""

from datetime import datetime, timedelta, timezone

import pytest

from kohakuterrarium.terrarium.drive.errors import (
    DriveTransitionError,
    DriveValidationError,
)
from kohakuterrarium.terrarium.drive.models import (
    ActorRef,
    DriveAssignment,
    DriveDelivery,
    DriveRecord,
    DriveStatus,
)
from kohakuterrarium.terrarium.drive import policy as dp

S = DriveStatus
NOW = datetime(2026, 7, 11, 12, 0, tzinfo=timezone.utc)
PAST = NOW - timedelta(hours=1)
FUTURE = NOW + timedelta(hours=1)
OWNER = ActorRef("creature", "owner")
USER = ActorRef("user", "alice")


def make_record(**overrides):
    base = dict(
        drive_id="d1",
        kind="generic",
        schema_version=1,
        revision=1,
        title="t",
        spec={},
        presentation={},
        metadata={},
        scope_type="graph",
        scope_id="g1",
        origin_scope_id="g1",
        status=S.ACTIVE,
        status_reason=None,
        priority=0,
        policy_name="generic",
        created_by=OWNER,
        owner=OWNER,
        owner_scope="creature",
        created_at=NOW,
        updated_by=OWNER,
        updated_at=NOW,
        lifecycle_epoch=0,
    )
    base.update(overrides)
    return DriveRecord(**base)


def make_assignment(**overrides):
    base = dict(
        drive_id="d1",
        assignment_id="a1",
        revision=1,
        lifecycle_epoch=0,
        assignee_graph_id="g1",
        assignment_state="assigned",
        updated_at=NOW,
        assignee_creature_id="worker",
    )
    base.update(overrides)
    return DriveAssignment(**base)


def make_delivery(**overrides):
    base = dict(
        delivery_id="del1",
        drive_id="d1",
        drive_revision=1,
        lifecycle_epoch=0,
        assignment_id="a1",
        assignee_creature_id="worker",
        reason="ready",
        state="pending",
        attempt=0,
        available_at=NOW,
        created_at=NOW,
        readiness_generation=0,
    )
    base.update(overrides)
    return DriveDelivery(**base)


# What a status may become without the leave of a registration.
NEXT = {
    S.DRAFT: {S.ACTIVE, S.CANCELLED},
    S.ACTIVE: {
        S.WAITING,
        S.BLOCKED,
        S.PAUSED,
        S.COMPLETED,
        S.FAILED,
        S.CANCELLED,
    },
    S.WAITING: {S.ACTIVE, S.PAUSED, S.BLOCKED, S.CANCELLED},
    S.PAUSED: {S.ACTIVE, S.BLOCKED, S.CANCELLED},
    S.BLOCKED: {S.ACTIVE, S.PAUSED, S.COMPLETED, S.CANCELLED},
    S.COMPLETED: {S.RETIRED},
    S.FAILED: {S.RETIRED},
    S.CANCELLED: {S.ACTIVE, S.RETIRED},
    S.RETIRED: set(),
}


@pytest.mark.parametrize("current", list(S))
def test_a_status_becomes_these_and_no_others(current):
    for target in S:
        if target in NEXT[current]:
            dp.validate_transition(current, target)
        else:
            with pytest.raises(DriveTransitionError):
                dp.validate_transition(current, target)


# ---------------------------------------------------------------------------


def test_is_ready_for_delivery_requires_active_and_conditions():
    rec = make_record(status=S.ACTIVE, not_before=PAST)
    assert dp.is_ready_for_delivery(rec, NOW, {})
    # waiting is not deliverable even when its wake conditions are met
    waiting = make_record(status=S.WAITING, not_before=PAST)
    assert dp.wake_conditions_met(waiting, NOW, {})
    assert not dp.is_ready_for_delivery(waiting, NOW, {})
    # active but future not_before / expired / pending dep => not ready
    assert not dp.is_ready_for_delivery(make_record(not_before=FUTURE), NOW, {})
    assert not dp.is_ready_for_delivery(make_record(expires_at=PAST), NOW, {})
    assert not dp.is_ready_for_delivery(rec, NOW, {"d2": S.ACTIVE})
    for ended in (S.COMPLETED, S.FAILED, S.CANCELLED, S.RETIRED):
        assert dp.is_ready_for_delivery(rec, NOW, {"d2": ended})


# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("scope", "target", "members", "fits"),
    [
        ("creature", "worker", {"worker"}, True),
        ("creature", "other", {"other"}, False),
        ("creature", None, set(), False),
        ("graph", "worker", {"worker", "x"}, True),
        ("graph", "stranger", {"worker"}, False),
        ("graph", None, {"worker"}, True),
    ],
)
def test_who_a_drive_can_be_given_to(scope, target, members, fits):
    record = make_record(
        scope_type=scope, scope_id="worker" if scope == "creature" else "g1"
    )
    who = {"target_creature_id": target, "graph_member_ids": frozenset(members)}
    if fits:
        dp.validate_assignment_target(record, **who)
        return
    with pytest.raises(DriveValidationError):
        dp.validate_assignment_target(record, **who)


# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "record,assignment,delivery_overrides,gen",
    [
        (None, make_assignment(), {}, 0),
        (make_record(status=S.COMPLETED), make_assignment(), {}, 0),
        (make_record(revision=2), make_assignment(), {}, 0),
        (make_record(lifecycle_epoch=1), make_assignment(), {}, 0),
        (make_record(), None, {}, 0),
        (make_record(), make_assignment(assignment_id="a2"), {}, 0),
        (
            make_record(),
            make_assignment(assignee_creature_id="other"),
            {},
            0,
        ),
        (make_record(), make_assignment(), {}, 1),
        (make_record(), make_assignment(), {"state": "superseded"}, 0),
        (make_record(), make_assignment(), {"state": "dead_letter"}, 0),
        (make_record(), make_assignment(), {"state": "acknowledged"}, 0),
        (make_record(), make_assignment(), {"state": "admitted"}, 0),
    ],
)
def test_stale_delivery_suppressed(record, assignment, delivery_overrides, gen):
    delivery = make_delivery(**delivery_overrides)
    assert dp.is_delivery_stale(
        delivery, record, assignment, current_readiness_generation=gen
    )


# ---------------------------------------------------------------------------


def sched(drive_id, *, available_at=NOW, priority=0, created_at=NOW, last=None):
    return dp.DriveScheduleItem(
        drive_id=drive_id,
        available_at=available_at,
        priority=priority,
        created_at=created_at,
        last_delivered_at=last,
    )


@pytest.mark.parametrize(
    "first, second",
    [
        # Each key decides although every later one says the opposite.
        (
            sched("z", available_at=PAST, priority=0, created_at=NOW, last=NOW),
            sched("a", available_at=NOW, priority=9, created_at=PAST),
        ),
        (
            sched("z", priority=5, created_at=NOW, last=NOW),
            sched("a", priority=1, created_at=PAST),
        ),
        (sched("z", created_at=NOW), sched("a", created_at=PAST, last=PAST)),
        (
            sched("z", created_at=NOW, last=PAST),
            sched("a", created_at=PAST, last=NOW),
        ),
        (sched("z", created_at=PAST), sched("a", created_at=NOW)),
        (sched("a"), sched("z")),
    ],
    ids=["due", "priority", "never served", "longest unserved", "older", "id"],
)
def test_the_order_of_serving(first, second):
    for given in ([first, second], [second, first]):
        assert dp.order_schedule(given) == [first, second]


# ---------------------------------------------------------------------------


def comp(gid, *members):
    return dp.GraphComponent(graph_id=gid, creature_ids=frozenset(members))


@pytest.mark.parametrize(
    ("record", "policy", "parts", "kind", "graph"),
    [
        ("worker", None, {"a": "worker x", "b": "y"}, "follow", "a"),
        ("ghost", None, {"a": "worker", "b": "y"}, "orphan", None),
        (None, "anchor:y", {"a": "x", "b": "y z"}, None, "b"),
        (None, "anchor:missing", {"a": "x", "b": "y z"}, "orphan", None),
        # Of two that are as large the lower id, a larger one whatever its id.
        (None, "largest_component", {"z": "a b", "a": "c d"}, None, "a"),
        (None, "largest_component", {"z": "a b c", "a": "d"}, None, "z"),
        (None, "largest_component", {}, "orphan", None),
        (None, "orphan", {"a": "x", "b": "y"}, "orphan", None),
        (None, "clone", {"a": "x", "b": "y"}, "clone", None),
    ],
)
def test_where_a_drive_goes_when_its_graph_splits(record, policy, parts, kind, graph):
    """``record`` names the creature a Drive belongs to, None for one of the graph."""
    parts = [comp(gid, *members.split()) for gid, members in parts.items()]
    if record:
        placement = dp.select_split_placement(
            make_record(scope_type="creature", scope_id=record), None, parts
        )
    else:
        free = make_assignment(assignment_state="unassigned", assignee_creature_id=None)
        # The Drive says it itself, or who splits says it.
        own = make_record(policy_options={"split_policy": policy})
        placement = dp.select_split_placement(own, free, parts)
        assert placement == dp.select_split_placement(
            make_record(), free, parts, split_policy=policy
        )
        with pytest.raises(DriveValidationError):
            dp.select_split_placement(make_record(), free, parts, split_policy="bogus")
    assert kind is None or placement.kind == kind
    assert graph is None or placement.graph_id == graph


# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("kind", "attempt", "then"),
    [
        ("UNAVAILABLE_ASSIGNEE", 0, "DEFER"),
        ("INVALID_OR_STALE", 0, "SUPERSEDE"),
        ("POLICY", 0, "FAIL_CLOSED"),
        ("TRANSIENT", 2, "RETRY_BACKOFF"),
        ("TRANSIENT", 5, "DEAD_LETTER"),
        ("TURN_ERROR", 2, "RETRY_BACKOFF"),
        ("TURN_ERROR", 5, "DEAD_LETTER"),
    ],
)
def test_what_follows_a_delivery_that_failed(kind, attempt, then):
    failed = dp.DeliveryFailureKind[kind]
    follows = dp.classify_delivery_failure(failed, attempt=attempt, max_attempts=5)
    assert follows is dp.RetryDisposition[then]
