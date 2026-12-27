"""Unit tests for :mod:`kohakuterrarium.terrarium.drive.goal` (design §11).

Covers the GoalSpec validation + budgets and the GoalDriveRegistration policy
(schema / readiness incl. re_arm continuation / projection / per-Drive terminal
verification). The registration is a builtin beside ``generic``; no package
install is involved.
"""

import pytest

from kohakuterrarium.terrarium.drive import goal as goal_mod
from kohakuterrarium.terrarium.drive.errors import (
    DriveConflictError,
    DrivePermissionError,
    DriveTransitionError,
    DriveValidationError,
)
from kohakuterrarium.terrarium.drive.goal import GoalDriveRegistration
from kohakuterrarium.terrarium.drive.models import DriveStatus
from kohakuterrarium.terrarium.drive.registration.registration import (
    GenericDriveRegistration,
)

from tests.unit.terrarium.drive._harness import (
    ADMIN,
    USER,
    WORKER,
    build_manager,
    creature_request,
    make_snapshot,
)

# ── GoalSpec ────────────────────────────────────────────────────────


class TestGoalSpec:

    @pytest.mark.parametrize(
        "wrong",
        [
            {"objective": "   "},
            {"autonomy": "loop"},
            {"completion_policy": "vibes"},
            # One text where a list belongs is a common mistake.
            {"success_criteria": "tests pass"},
            {"success_criteria": ["tests pass", " "]},
            {"budgets": {"max_turns": 0}},
            {"budgets": {"unknown": 3}},
        ],
    )
    async def test_a_goal_that_makes_no_sense_is_refused(self, wrong):
        with pytest.raises(goal_mod.GoalSpecError):
            goal_mod.normalize_goal_spec({"objective": "x", **wrong})
        # Nor is one made of it.
        h = build_manager(snapshot=make_snapshot(GoalDriveRegistration()))
        asked = creature_request(kind="goal", spec={"objective": "x", **wrong})
        with pytest.raises(DriveValidationError):
            await h.manager.create_drive(asked, actor=WORKER, graph_id="g1")


# ── GoalDriveRegistration ───────────────────────────────────────────


class TestGoalRegistration:

    @pytest.mark.parametrize(
        ("before", "given", "kept"),
        [
            (None, {}, "continue_when_ready"),
            (None, {"autonomy": "manual"}, "manual"),
            # A change that leaves it out does not turn a goal into the other kind.
            ({"autonomy": "manual"}, {}, "manual"),
            ({"autonomy": "continue_when_ready"}, {}, "continue_when_ready"),
            # Stored before the field was written down: one turn per wake.
            ({}, {}, "manual"),
            ({}, {"autonomy": "continue_when_ready"}, "continue_when_ready"),
        ],
    )
    def test_a_stored_goal_says_whether_it_goes_on(self, before, given, kept):
        spec = GoalDriveRegistration().fill_spec({"objective": "x", **given}, before)
        assert spec == {"objective": "x", "autonomy": kept}


class TestPausedGoalCompletion:
    @pytest.mark.parametrize(
        ("policy", "proposer", "evidence"),
        [
            ("self_propose", WORKER, {}),
            ("self_propose", USER, {}),
            ("user_confirm", USER, {}),
            ("verifier", WORKER, {"checks": "passed"}),
        ],
    )
    async def test_completion_finalizes_without_reactivating_or_delivering(
        self, policy, proposer, evidence
    ):
        h = build_manager(snapshot=make_snapshot(GoalDriveRegistration()))
        record = await h.manager.create_drive(
            creature_request(
                kind="goal",
                spec={
                    "objective": "finish",
                    "success_criteria": ["tests pass"],
                    "completion_policy": policy,
                    "autonomy": "continue_when_ready",
                },
            ),
            actor=WORKER,
            graph_id="g1",
        )
        paused = await h.manager.transition(
            record.drive_id,
            DriveStatus.PAUSED,
            expected_revision=record.revision,
            actor=WORKER,
            status_reason="user_interrupted",
        )
        await h.manager._scan_ready()
        await h.manager.dispatcher.dispatch_once()
        await h.manager.dispatcher.drain()
        assert await h.manager.get_drive(record.drive_id) == paused
        before = await h.manager.list_deliveries(record.drive_id)
        with pytest.raises(DriveConflictError):
            await h.manager.propose_transition(
                record.drive_id,
                DriveStatus.COMPLETED,
                actor=proposer,
                is_privileged=True,
                evidence=evidence,
                expected_revision=record.revision,
            )
        completed = await h.manager.propose_transition(
            record.drive_id,
            DriveStatus.COMPLETED,
            actor=proposer,
            is_privileged=proposer == USER,
            evidence=evidence,
            expected_revision=paused.revision,
        )
        assert completed.status is DriveStatus.COMPLETED
        assert completed.revision == paused.revision + 1
        assert completed.lifecycle_epoch == paused.lifecycle_epoch
        await h.manager._scan_ready()
        await h.manager.dispatcher.dispatch_once()
        await h.manager.dispatcher.drain()
        assert await h.manager.list_deliveries(record.drive_id) == before
        assert h.sink.delivered == []

    async def test_a_goal_whose_policy_asks_for_evidence_stays_without_it(self):
        h = build_manager(snapshot=make_snapshot(GoalDriveRegistration()))
        record = await h.manager.create_drive(
            creature_request(
                kind="goal",
                spec={"objective": "finish", "completion_policy": "verifier"},
            ),
            actor=WORKER,
            graph_id="g1",
        )
        paused = await h.manager.transition(
            record.drive_id,
            DriveStatus.PAUSED,
            expected_revision=record.revision,
            actor=WORKER,
        )
        before = await h.manager.list_deliveries(record.drive_id)
        with pytest.raises(DriveTransitionError, match="verifier rejected"):
            await h.manager.propose_transition(
                record.drive_id,
                DriveStatus.COMPLETED,
                actor=USER,
                is_privileged=True,
                evidence={},
                expected_revision=paused.revision,
            )
        assert await h.manager.get_drive(record.drive_id) == paused
        assert await h.manager.list_deliveries(record.drive_id) == before
        assert h.sink.delivered == []

    @pytest.mark.parametrize("proposer", [WORKER, ADMIN])
    async def test_a_proposal_waits_for_the_user_and_nobody_else(self, proposer):
        h = build_manager(snapshot=make_snapshot(GoalDriveRegistration()))
        spec = {"objective": "finish", "completion_policy": "user_confirm"}
        record = await h.manager.create_drive(
            creature_request(kind="goal", spec=spec), actor=WORKER, graph_id="g1"
        )
        proposal = await h.manager.propose_transition(
            record.drive_id, DriveStatus.COMPLETED, actor=proposer, is_privileged=True
        )
        assert h.manager.pending_proposal_id(record) == proposal.proposal_id
        with pytest.raises(DrivePermissionError):
            await h.manager.approve_proposal(
                proposal.proposal_id, actor=ADMIN, is_privileged=True
            )
        assert await h.manager.get_drive(record.drive_id) == record
        done = await h.manager.approve_proposal(
            proposal.proposal_id, actor=USER, is_privileged=True
        )
        assert done.status is DriveStatus.COMPLETED

    @pytest.mark.parametrize(
        ("kind", "target"),
        [("generic", DriveStatus.COMPLETED), ("goal", DriveStatus.FAILED)],
    )
    async def test_other_paused_terminal_edges_remain_forbidden(self, kind, target):
        h = build_manager(
            snapshot=make_snapshot(GoalDriveRegistration(), GenericDriveRegistration())
        )
        record = await h.manager.create_drive(
            creature_request(kind=kind, spec={"objective": "finish"}),
            actor=WORKER,
            graph_id="g1",
        )
        paused = await h.manager.transition(
            record.drive_id,
            DriveStatus.PAUSED,
            expected_revision=record.revision,
            actor=WORKER,
        )
        with pytest.raises(DriveTransitionError, match="not permitted"):
            await h.manager.propose_transition(
                record.drive_id,
                target,
                actor=WORKER,
                expected_revision=paused.revision,
            )
        assert await h.manager.get_drive(record.drive_id) == paused
