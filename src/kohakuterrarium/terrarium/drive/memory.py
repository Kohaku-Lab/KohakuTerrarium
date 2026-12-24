"""In-memory Drive repository (design §7.1 "no session" mode).

This backend is used when a graph has no persistent store. It preserves the same
transactional contract as SQLite: writes are buffered, commit is all-or-nothing,
and rollback discards staged mutations. State survives creature stop but not
process shutdown.
"""

import copy
from collections.abc import Callable
from dataclasses import replace
from datetime import datetime

from kohakuterrarium.terrarium.drive.models import (
    DriveAssignment,
    DriveAuditRecord,
    DriveDelivery,
    DriveProgress,
    DriveRecord,
)
from kohakuterrarium.terrarium.drive.repository.repository import (
    DriveDeadLetter,
    DriveOutboxEntry,
    IdempotencyRecord,
    Mutation,
)
from kohakuterrarium.terrarium.drive.repository.base import BaseDriveRepository
from kohakuterrarium.terrarium.drive.requests import DriveTransitionProposal


class _MemoryDriveTransaction:
    """Stage mutations for an atomic in-memory commit or rollback."""

    def __init__(self, repo: "MemoryDriveRepository") -> None:
        self._repo = repo
        self._pending: list[Mutation] = []
        self.changed = False
        self.written = None

    async def begin(self) -> None:
        self._pending = []

    async def commit(self) -> None:
        # Applying a mutation updates several canonical containers incrementally;
        # a snapshot restores all of them if any step fails.
        snapshot = self._repo._snapshot_state()
        try:
            for mutation in self._pending:
                self._repo._apply(mutation)
        except BaseException:
            self._repo._restore_state(snapshot)
            raise
        self._pending = []

    async def rollback(self) -> None:
        self._pending = []

    async def apply(self, mutation: Mutation) -> None:
        self._pending.append(mutation)
        self.changed = True

    # Copy mutable payloads on read so callers cannot bypass revisioned mutations;
    # SQLite receives equivalent isolation through deserialization.

    async def get_drive(self, drive_id: str) -> DriveRecord | None:
        return copy.deepcopy(self._repo._drives.get(drive_id))

    async def get_assignment(self, drive_id: str) -> DriveAssignment | None:
        return self._repo._assignments.get(drive_id)

    async def get_delivery(self, delivery_id: str) -> DriveDelivery | None:
        return self._repo._deliveries.get(delivery_id)

    async def get_idempotency(self, actor: str, key: str) -> IdempotencyRecord | None:
        return self._repo._idempotency.get((actor, key))

    async def get_proposal(self, proposal_id: str) -> DriveTransitionProposal | None:
        return copy.deepcopy(self._repo._proposals.get(proposal_id))

    async def all_proposals(self) -> list[DriveTransitionProposal]:
        return [copy.deepcopy(p) for p in self._repo._proposals.values()]

    async def all_idempotency(self) -> list[IdempotencyRecord]:
        return [copy.deepcopy(r) for r in self._repo._idempotency.values()]

    async def all_drives(self) -> list[DriveRecord]:
        return [copy.deepcopy(r) for r in self._repo._drives.values()]

    async def all_deliveries(self) -> list[DriveDelivery]:
        return list(self._repo._deliveries.values())

    async def all_dead_letters(self) -> list[DriveDeadLetter]:
        return [copy.deepcopy(d) for d in self._repo._dead_letters.values()]

    async def deliveries_for_drive(self, drive_id: str) -> list[DriveDelivery]:
        return [d for d in self._repo._deliveries.values() if d.drive_id == drive_id]

    async def progress_for_drive(self, drive_id: str) -> list[DriveProgress]:
        return [
            copy.deepcopy(p) for p in self._repo._progress if p.drive_id == drive_id
        ]

    async def audit_for_drive(self, drive_id: str) -> list[DriveAuditRecord]:
        return [copy.deepcopy(a) for a in self._repo._audit if a.drive_id == drive_id]

    async def outbox_entries(
        self, *, include_dispatched: bool
    ) -> list[DriveOutboxEntry]:
        return [
            copy.deepcopy(e)
            for e in self._repo._outbox.values()
            if include_dispatched or not e.dispatched
        ]


class MemoryDriveRepository(BaseDriveRepository):
    """Store Drives transactionally in process-local containers."""

    # Every canonical collection must be restored together on commit failure.
    _STATE_COLLECTIONS = (
        "_drives",
        "_assignments",
        "_deliveries",
        "_audit",
        "_progress",
        "_outbox",
        "_dead_letters",
        "_idempotency",
        "_proposals",
    )

    def __init__(
        self,
        *,
        clock: Callable[[], datetime] | None = None,
        id_factory: Callable[[], str] | None = None,
    ) -> None:
        super().__init__(clock=clock, id_factory=id_factory)
        self._drives: dict[str, DriveRecord] = {}
        self._assignments: dict[str, DriveAssignment] = {}
        self._deliveries: dict[str, DriveDelivery] = {}
        self._audit: list[DriveAuditRecord] = []
        self._progress: list[DriveProgress] = []
        self._outbox: dict[str, DriveOutboxEntry] = {}
        self._dead_letters: dict[str, DriveDeadLetter] = {}
        self._idempotency: dict[tuple[str, str], IdempotencyRecord] = {}
        self._proposals: dict[str, DriveTransitionProposal] = {}

    def _new_transaction(self) -> _MemoryDriveTransaction:
        return _MemoryDriveTransaction(self)

    @property
    def durability(self) -> str:
        return "ephemeral"

    def _snapshot_state(self) -> dict[str, object]:
        # Rows are replaced rather than mutated in place, so shallow container
        # copies are sufficient for rollback.
        return {
            name: copy.copy(getattr(self, name)) for name in self._STATE_COLLECTIONS
        }

    def _restore_state(self, snapshot: dict[str, object]) -> None:
        for name, value in snapshot.items():
            setattr(self, name, value)

    def _apply(self, mutation: Mutation) -> None:
        # Copy mutable payloads on ingress so retained caller references cannot
        # mutate committed state.
        for record in mutation.drives:
            self._drives[record.drive_id] = copy.deepcopy(record)
        for assignment in mutation.assignments:
            self._assignments[assignment.drive_id] = assignment
        for delivery in mutation.deliveries:
            self._deliveries[delivery.delivery_id] = delivery
        self._audit.extend(copy.deepcopy(a) for a in mutation.audit)
        self._progress.extend(copy.deepcopy(p) for p in mutation.progress)
        for entry in mutation.outbox:
            self._outbox[entry.outbox_id] = copy.deepcopy(entry)
        for letter in mutation.dead_letters:
            self._dead_letters[letter.delivery_id] = copy.deepcopy(letter)
        for idem in mutation.idempotency:
            self._idempotency[(idem.actor, idem.key)] = idem
        for proposal in mutation.proposals:
            self._proposals[proposal.proposal_id] = copy.deepcopy(proposal)
        for outbox_id in mutation.outbox_dispatched:
            entry = self._outbox.get(outbox_id)
            if entry is not None:
                self._outbox[outbox_id] = replace(entry, dispatched=True)
        for delivery_id in mutation.deleted_deliveries:
            self._deliveries.pop(delivery_id, None)
        for proposal_id in mutation.deleted_proposals:
            self._proposals.pop(proposal_id, None)
        for drive_id in mutation.deleted_drives:
            self._delete_drive_cascade(drive_id)

    def _delete_drive_cascade(self, drive_id: str) -> None:
        # Cascading preserves per-Drive ownership after splits; actor/key
        # idempotency is graph-scoped and therefore retained separately.
        self._drives.pop(drive_id, None)
        self._assignments.pop(drive_id, None)
        for did in [d for d, v in self._deliveries.items() if v.drive_id == drive_id]:
            self._deliveries.pop(did, None)
        for oid in [o for o, e in self._outbox.items() if e.drive_id == drive_id]:
            self._outbox.pop(oid, None)
        for dlid in [
            k for k, dl in self._dead_letters.items() if dl.drive_id == drive_id
        ]:
            self._dead_letters.pop(dlid, None)
        for pid in [p for p, pr in self._proposals.items() if pr.drive_id == drive_id]:
            self._proposals.pop(pid, None)
        self._progress = [p for p in self._progress if p.drive_id != drive_id]
        self._audit = [a for a in self._audit if a.drive_id != drive_id]
