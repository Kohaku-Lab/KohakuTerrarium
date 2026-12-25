"""Heavier DriveManager operations split out to respect the file-size cap.

These operations require hand-built repository transactions rather than the
standard mutation helpers. They cover idempotent custom commits, ownership
transfer, and terminal proposals whose validation, verification, audit, proposal
removal, and status transition must preserve atomicity. The concrete manager
supplies repository, clock, identity, registry, event, and readiness services.
"""

from dataclasses import replace
from typing import Any

import kohakuterrarium.terrarium.drive.wire as drive_wire
from kohakuterrarium.terrarium.drive.acl import (
    DriveCapability,
    DriveOperation,
    authorize,
)
from kohakuterrarium.terrarium.drive.errors import (
    DriveConflictError,
    DriveError,
    DriveIdempotencyConflictError,
    DriveNotFoundError,
    DrivePermissionError,
    DriveTransitionError,
    DriveValidationError,
)
from kohakuterrarium.terrarium.drive.models import (
    SYSTEM_ACTOR,
    USER_INTERRUPT_OPERATION,
    USER_INTERRUPTED_REASON,
    ActorRef,
    DriveRecord,
    DriveStatus,
)
from kohakuterrarium.terrarium.drive.policy import (
    validate_transition,
)
from kohakuterrarium.terrarium.drive.repository.repository import (
    IdempotencyRecord,
    Mutation,
    build_transition,
    new_audit,
    new_outbox,
    op_hash,
    require_revision,
)
from kohakuterrarium.terrarium.drive.requests import (
    DriveQuery,
    DriveTransitionProposal,
)
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

_TERMINAL_PROPOSAL_TARGETS = frozenset({DriveStatus.COMPLETED, DriveStatus.FAILED})
# A user interrupt suspends pursuit; suspended and terminal drives are left alone.
_USER_INTERRUPT_PAUSABLE = frozenset({DriveStatus.ACTIVE, DriveStatus.WAITING})


class DriveManagerOps:
    """Build atomic mutations for ownership and terminal verification."""

    async def _commit_control_transition(
        self,
        drive_id: str,
        target: DriveStatus,
        *,
        expected_revision: int,
        actor: ActorRef,
        status_reason: str | None,
        idempotency_key: str | None,
        is_privileged: bool,
        extra_grants: frozenset[DriveCapability] = frozenset(),
        operation: str = "transition",
    ) -> tuple[DriveRecord, bool]:
        """Authorize and commit against one snapshot; replay has no new effects."""
        fresh = False

        async def build(txn, now):
            nonlocal fresh
            current = await txn.get_drive(drive_id)
            if current is None:
                raise DriveNotFoundError(f"no Drive {drive_id!r}")
            assignment = await txn.get_assignment(drive_id)
            authorize(
                DriveOperation.TRANSITION,
                actor,
                current,
                assignment,
                self._snapshot,
                is_privileged=is_privileged,
                target_status=target,
                extra_grants=extra_grants,
            )
            require_revision(current, expected_revision)
            self._validate_registration_transition(
                current, target, {"operation": operation}
            )
            mutation, record = build_transition(
                current,
                target,
                actor=actor,
                terminal_evidence=None,
                status_reason=status_reason,
                extra_transitions=self._registration_extra_transitions(current.kind),
                operation=operation,
                now=now,
                mint=self._mint,
            )
            fresh = True
            return mutation, record

        # Keep the repository's existing identity so persisted receipts still match.
        record = await self._run_mutation(
            "transition",
            actor,
            idempotency_key,
            {"drive_id": drive_id, "target": target.value},
            build,
        )
        return record, fresh

    async def _on_delivery_user_interrupted(self, drive_id: str) -> None:
        """Pause a drive whose turn the user interrupted.

        No readiness scan re-arms it: pursuit resumes with the user's next
        turn on the assignee, or through an explicit resume or wake.
        """
        record = await self._repo.get(drive_id)
        if record is None or record.status not in _USER_INTERRUPT_PAUSABLE:
            return
        try:
            paused = await self._repo.transition_drive(
                drive_id,
                DriveStatus.PAUSED,
                expected_revision=record.revision,
                actor=SYSTEM_ACTOR,
                status_reason=USER_INTERRUPTED_REASON,
                operation=USER_INTERRUPT_OPERATION,
            )
        except DriveError as exc:
            # The acknowledgement already blocks self-continuation.
            logger.warning(
                "user-interrupt pause failed", drive_id=drive_id, error=str(exc)
            )
            return
        self._emit(
            "drive_status_changed",
            drive_id,
            {
                "status": paused.status.value,
                "revision": paused.revision,
                "reason": USER_INTERRUPTED_REASON,
            },
        )

    async def pause_going_on(self, creature_id: str) -> None:
        """Pause the drives that would give the creature a turn after the user stopped it.

        A turn of a drive that the user stopped pauses that drive when it settles.
        """
        query = DriveQuery(
            statuses=frozenset({DriveStatus.ACTIVE}), assignee_creature_id=creature_id
        )
        for record in await self._repo.list_drives(query):
            if await self._would_go_on(record):
                await self._on_delivery_user_interrupted(record.drive_id)
                await self._dispatcher.withdraw(record.drive_id)

    async def resume_user_interrupted(self, creature_id: str) -> tuple[str, ...]:
        """Reactivate and redeliver the drives a user interrupt paused.

        Covers the drives assigned to ``creature_id``; a pause with any other
        reason stays paused. Returns the resumed drive ids.
        """
        resumed: list[str] = []
        query = DriveQuery(
            statuses=frozenset({DriveStatus.PAUSED}), assignee_creature_id=creature_id
        )
        for record in await self._repo.list_drives(query):
            if record.status_reason != USER_INTERRUPTED_REASON:
                continue
            try:
                active = await self._repo.transition_drive(
                    record.drive_id,
                    DriveStatus.ACTIVE,
                    expected_revision=record.revision,
                    actor=SYSTEM_ACTOR,
                    operation="user_turn_resume",
                )
            except DriveError as exc:
                logger.warning(
                    "user-turn resume failed", drive_id=record.drive_id, error=str(exc)
                )
                continue
            self._emit(
                "drive_status_changed",
                record.drive_id,
                {
                    "status": active.status.value,
                    "revision": active.revision,
                    "reason": "user_turn",
                },
            )
            await self._ensure_wake_generation(active)
            await self._maybe_enqueue(active, "resume", manual=True)
            resumed.append(record.drive_id)
        return tuple(resumed)

    async def _run_mutation(
        self,
        operation: str,
        actor: ActorRef,
        idempotency_key: str | None,
        payload: dict[str, Any],
        build,
    ) -> Any:
        """Commit a custom mutation under the repository idempotency contract.

        ``build(txn, now)`` returns the mutation and its externally visible result.
        The result is stored with the same transaction so exact retries can return
        it without rebuilding or repeating side effects.
        """
        async with self._repo.transaction() as txn:
            digest: str | None = None
            if idempotency_key:
                digest = op_hash(operation, payload)
                existing = await txn.get_idempotency(actor.format(), idempotency_key)
                if existing is not None:
                    if existing.operation_hash != digest:
                        raise DriveIdempotencyConflictError(
                            f"idempotency key {idempotency_key!r} reused with a "
                            "different operation",
                            idempotency_key=idempotency_key,
                        )
                    return drive_wire.unpack(existing.result)
            now = self._clock()
            mutation, result = await build(txn, now)
            if idempotency_key and digest is not None:
                mutation.idempotency.append(
                    IdempotencyRecord(
                        actor=actor.format(),
                        key=idempotency_key,
                        operation_hash=digest,
                        result=drive_wire.pack(result),
                        created_at=now,
                    )
                )
            await txn.apply(mutation)
            return result

    async def _write_audit(
        self,
        record: DriveRecord,
        actor: ActorRef,
        operation: str,
        *,
        summary: str = "",
        details: dict[str, Any] | None = None,
    ) -> None:
        async with self._repo.transaction() as txn:
            current = await txn.get_drive(record.drive_id)
            if current is None:
                return
            audit = new_audit(
                current,
                actor,
                operation,
                self._clock(),
                self._mint(),
                summary=summary,
                details=details or {},
            )
            await txn.apply(Mutation(audit=[audit]))

    async def transfer_owner(
        self,
        drive_id: str,
        new_owner: ActorRef,
        *,
        expected_revision: int,
        actor: ActorRef,
        idempotency_key: str | None = None,
        is_privileged: bool = False,
    ) -> DriveRecord:
        """Transfer ownership without changing the drive's creator identity."""
        current = await self._require(drive_id)
        assignment = await self._repo.get_assignment(drive_id)
        authorize(
            DriveOperation.TRANSFER_OWNER,
            actor,
            current,
            assignment,
            self._snapshot,
            is_privileged=is_privileged,
        )

        async def build(txn, now):
            record = await txn.get_drive(drive_id)
            if record is None:
                raise DriveNotFoundError(f"no Drive {drive_id!r}")
            require_revision(record, expected_revision)
            updated = replace(
                record,
                owner=new_owner,
                revision=record.revision + 1,
                updated_by=actor,
                updated_at=now,
            )
            audit = new_audit(
                updated,
                actor,
                "transfer_owner",
                now,
                self._mint(),
                details={
                    "old_owner": record.owner.format(),
                    "new_owner": new_owner.format(),
                },
            )
            outbox = new_outbox(drive_id, "drive_owner_transferred", now, self._mint())
            return Mutation(drives=[updated], audit=[audit], outbox=[outbox]), updated

        result = await self._run_mutation(
            "transfer_owner",
            actor,
            idempotency_key,
            {"drive_id": drive_id, "new_owner": new_owner.format()},
            build,
        )
        self._emit(
            "drive_owner_transferred",
            drive_id,
            {"new_owner": new_owner.format(), "revision": result.revision},
        )
        return result

    async def propose_transition(
        self,
        drive_id: str,
        target_status: DriveStatus,
        *,
        actor: ActorRef,
        evidence: dict[str, Any] | None = None,
        reason: str | None = None,
        expected_revision: int | None = None,
        is_privileged: bool = False,
    ) -> DriveTransitionProposal | DriveRecord:
        """Propose completion or failure under the configured verifier mode.

        ``none`` commits immediately, ``extension`` invokes the registration and
        fails closed, and actor-based modes persist a proposal for later approval.
        """
        if target_status not in _TERMINAL_PROPOSAL_TARGETS:
            raise DriveValidationError(
                "propose_transition is for terminal completed/failed only"
            )
        current = await self._require(drive_id)
        assignment = await self._repo.get_assignment(drive_id)
        authorize(
            DriveOperation.PROPOSE_TERMINAL,
            actor,
            current,
            assignment,
            self._snapshot,
            is_privileged=is_privileged,
        )
        self._check_evidence_size(evidence)
        # Refuse up front what finalisation would refuse, so no proposal is
        # created that can never be approved.
        validate_transition(
            current.status,
            target_status,
            extra_transitions=self._registration_extra_transitions(current.kind),
        )
        self._validate_registration_transition(
            current, target_status, {"terminal": True, "evidence": evidence or {}}
        )
        # Every proposal is pinned when created so later canonical changes cause
        # approval conflict instead of finalizing a newer drive state.
        pinned_revision = (
            expected_revision if expected_revision is not None else current.revision
        )
        proposal = DriveTransitionProposal(
            proposal_id=self._mint(),
            drive_id=drive_id,
            target_status=target_status,
            proposed_by=actor,
            created_at=self._clock(),
            reason=reason,
            evidence=evidence or {},
            expected_revision=pinned_revision,
            lifecycle_epoch=current.lifecycle_epoch,
        )
        mode = self._verifier_mode(current.kind)
        match mode:
            case "none":
                return await self._finalize_proposal(proposal, actor)
            case "extension":
                if await self._run_extension_verifier(current, proposal, actor):
                    return await self._finalize_proposal(proposal, actor)
        # What another actor has to approve waits for that.
        await self._persist_proposal(proposal)
        await self._dispatcher.withdraw(drive_id)
        self._emit(
            "drive_proposal_pending",
            drive_id,
            {"proposal_id": proposal.proposal_id, "target": target_status.value},
        )
        return proposal

    async def _persist_proposal(self, proposal: DriveTransitionProposal) -> None:
        """Persist an actor-approved proposal and update the runtime index."""
        async with self._repo.transaction() as txn:
            await txn.apply(Mutation(proposals=[proposal]))
        self._pending_proposals[proposal.proposal_id] = proposal

    async def _load_proposal(self, proposal_id: str) -> DriveTransitionProposal | None:
        """Load durable proposal state, with a runtime fallback before persistence."""
        stored = await self._repo.get_proposal(proposal_id)
        if stored is not None:
            return stored
        return self._pending_proposals.get(proposal_id)

    def pending_proposal_id(self, record: DriveRecord) -> str | None:
        """The newest proposal awaiting approval at the record's current revision."""
        waiting = [
            proposal
            for proposal in self._pending_proposals.values()
            if proposal.drive_id == record.drive_id
            and proposal.lifecycle_epoch == record.lifecycle_epoch
            and proposal.expected_revision == record.revision
        ]
        newest = max(waiting, key=lambda proposal: proposal.created_at, default=None)
        return newest.proposal_id if newest is not None else None

    async def approve_proposal(
        self,
        proposal_id: str,
        *,
        actor: ActorRef,
        is_privileged: bool = False,
        operator: bool = False,
    ) -> DriveRecord:
        """Authorize and finalize a pending actor-based proposal."""
        proposal = await self._load_proposal(proposal_id)
        if proposal is None:
            raise DriveValidationError(f"no pending proposal {proposal_id!r}")
        current = await self._require(proposal.drive_id)
        assignment = await self._repo.get_assignment(proposal.drive_id)
        authorize(
            DriveOperation.VERIFY_TERMINAL,
            actor,
            current,
            assignment,
            self._snapshot,
            is_privileged=is_privileged,
            extra_grants=self._operator_grants(operator),
        )
        if (
            self._verifier_mode(current.kind) == "two_party"
            and actor == proposal.proposed_by
        ):
            raise DrivePermissionError(
                "two_party completion requires a distinct approver"
            )
        if self._verifier_mode(current.kind) == "extension":
            approved = replace(proposal, proposed_by=actor)
            if not await self._run_extension_verifier(current, approved, actor):
                raise DrivePermissionError("only the user approves this proposal")
        # Revision and epoch pinning prevents a stale proposal from finalizing
        # state changed by update, ownership transfer, or reassignment.
        self._require_proposal_current(proposal, current)
        # Operator audit evidence and proposal removal commit with the terminal
        # transition so approval cannot partially succeed.
        record = await self._finalize_proposal(
            proposal,
            actor,
            operator_grant=self._operator_grant_details(operator, "verify_terminal"),
            delete_proposal_id=proposal.proposal_id,
        )
        self._pending_proposals.pop(proposal_id, None)
        return record

    @staticmethod
    def _require_proposal_current(
        proposal: DriveTransitionProposal, current: DriveRecord
    ) -> None:
        if (
            proposal.expected_revision is not None
            and proposal.expected_revision != current.revision
        ) or proposal.lifecycle_epoch != current.lifecycle_epoch:
            raise DriveConflictError(
                f"proposal {proposal.proposal_id!r} was pinned to revision "
                f"{proposal.expected_revision}/epoch {proposal.lifecycle_epoch} but "
                f"the Drive is now revision {current.revision}/epoch "
                f"{current.lifecycle_epoch}",
                expected_revision=proposal.expected_revision,
                actual_revision=current.revision,
            )

    async def _finalize_proposal(
        self,
        proposal: DriveTransitionProposal,
        actor: ActorRef,
        *,
        operator_grant: dict[str, Any] | None = None,
        delete_proposal_id: str | None = None,
    ) -> DriveRecord:
        current = await self._require(proposal.drive_id)
        revision = (
            proposal.expected_revision
            if proposal.expected_revision is not None
            else current.revision
        )
        record = await self._repo.transition_drive(
            proposal.drive_id,
            proposal.target_status,
            expected_revision=revision,
            actor=actor,
            terminal_evidence=proposal.evidence or None,
            extra_transitions=self._registration_extra_transitions(current.kind),
            operation="propose_terminal",
            operator_grant=operator_grant,
            delete_proposal_id=delete_proposal_id,
        )
        self._emit(
            "drive_status_changed",
            proposal.drive_id,
            {"status": record.status.value, "revision": record.revision},
        )
        await self._dispatcher.withdraw(proposal.drive_id)
        return record

    async def _run_extension_verifier(
        self,
        current: DriveRecord,
        proposal: DriveTransitionProposal,
        actor: ActorRef,
    ) -> bool:
        """Ask the registration: true when it approves, false when the user has to.

        Raises when it refuses.
        """
        entry = self._snapshot.for_kind(current.kind) if self._snapshot else None
        verify = getattr(entry.registration, "verify_terminal", None) if entry else None
        if not callable(verify):
            await self._write_audit(
                current,
                actor,
                "verify_rejected",
                summary="required terminal verifier is missing",
                details={"proposal_id": proposal.proposal_id},
            )
            raise DriveTransitionError(
                "required terminal verifier is missing",
                from_status=current.status.value,
                to_status=proposal.target_status.value,
            )
        try:
            result = verify(proposal, {"record": current})
        except Exception as exc:  # Verifier failures must reject the transition.
            await self._write_audit(
                current,
                actor,
                "verify_rejected",
                summary=str(exc),
                details={"proposal_id": proposal.proposal_id},
            )
            raise DriveTransitionError(
                f"terminal verifier failed: {exc}",
                from_status=current.status.value,
                to_status=proposal.target_status.value,
            ) from exc
        if getattr(result, "approved", False):
            return True
        if getattr(result, "awaits_user", False):
            return False
        reason = getattr(result, "reason", None) or ""
        await self._write_audit(
            current,
            actor,
            "verify_rejected",
            summary=reason,
            details={"proposal_id": proposal.proposal_id},
        )
        raise DriveTransitionError(
            "terminal verifier rejected the proposal" + (reason and f": {reason}"),
            from_status=current.status.value,
            to_status=proposal.target_status.value,
        )

    def _verifier_mode(self, kind: str) -> str:
        entry = self._snapshot.for_kind(kind) if self._snapshot else None
        return entry.descriptor.verifier_mode if entry is not None else "none"

    def _registration_extra_transitions(
        self, kind: str
    ) -> frozenset[tuple[DriveStatus, DriveStatus]]:
        """Return registration-approved edges beyond the generic status graph.

        Unavailable registrations declare no extra edges. Every declared edge
        must contain two ``DriveStatus`` values so extensions cannot inject an
        unvalidated transition shape.
        """
        entry = self._snapshot.for_kind(kind) if self._snapshot else None
        if entry is None or not entry.available:
            return frozenset()
        fn = getattr(entry.registration, "extra_transitions", None)
        if not callable(fn):
            return frozenset()
        edges: set[tuple[DriveStatus, DriveStatus]] = set()
        for edge in fn() or ():
            if (
                isinstance(edge, tuple)
                and len(edge) == 2
                and isinstance(edge[0], DriveStatus)
                and isinstance(edge[1], DriveStatus)
            ):
                edges.add(edge)
            else:
                raise DriveValidationError(
                    "extra_transitions must yield (DriveStatus, DriveStatus) tuples, "
                    f"got {edge!r}"
                )
        return frozenset(edges)

    def _validate_registration_transition(
        self, current: DriveRecord, target: DriveStatus, context: dict[str, Any]
    ) -> None:
        entry = self._snapshot.for_kind(current.kind) if self._snapshot else None
        if entry is None or not entry.available:
            return
        validate = getattr(entry.registration, "validate_transition", None)
        if not callable(validate):
            return
        try:
            validate(current, target, context)
        except DriveError:
            raise
        except Exception as exc:  # Validator failures must reject the transition.
            raise DriveTransitionError(
                f"registration rejected transition: {exc}",
                from_status=current.status.value,
                to_status=target.value,
            ) from exc
