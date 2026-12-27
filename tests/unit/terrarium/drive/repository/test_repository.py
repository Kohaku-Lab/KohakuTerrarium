"""Behaviour contract for the Drive repository (design §4, §7).

The mutation/idempotency/CAS/delivery/query suite runs against BOTH backends
(``MemoryDriveRepository`` and ``SqliteDriveRepository``) through the ``repo``
fixture so drift between them fails a test. Pure builders, wire helpers, and
query predicates from ``drive_repository`` are unit-tested directly.
Persistence-only concerns (close/reopen, crash, lazy tables) live in
``test_drive_store.py``.
"""

import asyncio
from datetime import datetime, timedelta, timezone

import pytest

from kohakuterrarium.terrarium.drive.errors import (
    DriveConflictError,
    DriveIdempotencyConflictError,
    DriveValidationError,
)
from kohakuterrarium.terrarium.drive.models import ActorRef, DriveStatus
from kohakuterrarium.terrarium.drive.repository.memory import MemoryDriveRepository
from kohakuterrarium.terrarium.drive.repository.repository import (
    Mutation,
    build_create,
)
from kohakuterrarium.terrarium.drive.requests import (
    CreateDriveRequest,
    DrivePatch,
    DriveQuery,
)
from kohakuterrarium.terrarium.drive.store.store import SqliteDriveRepository

WORKER = ActorRef("creature", "worker")
OTHER = ActorRef("creature", "other")
USER = ActorRef("user", "alice")


class Clock:
    def __init__(self) -> None:
        self.t = datetime(2026, 7, 11, 12, 0, 0, tzinfo=timezone.utc)

    def __call__(self) -> datetime:
        return self.t

    def advance(self, seconds: float) -> None:
        self.t += timedelta(seconds=seconds)


def _ids():
    n = [0]

    def mint() -> str:
        n[0] += 1
        return f"id{n[0]:05d}"

    return mint


@pytest.fixture(params=["memory", "sqlite"])
def repo(request, tmp_path):
    clock = Clock()
    if request.param == "memory":
        r = MemoryDriveRepository(clock=clock, id_factory=_ids())
    else:
        r = SqliteDriveRepository(
            str(tmp_path / "d.sqlite"), clock=clock, id_factory=_ids()
        )
    r.clock = clock
    yield r
    close = getattr(r, "close_blocking", None)
    if close is not None:
        close()


def _req(**over) -> CreateDriveRequest:
    base = dict(
        kind="generic",
        title="watch",
        scope_type="creature",
        scope_id="worker",
        owner=WORKER,
        owner_scope="creature",
        created_by=WORKER,
    )
    base.update(over)
    return CreateDriveRequest(**base)


async def _make(repo, **over) -> str:
    rec = await repo.create_drive(_req(**over), actor=WORKER, graph_id="g1")
    return rec.drive_id


# ── creation ──────────────────────────────────────────────────────


class TestCreate:

    async def test_graph_scope_id_must_match_graph(self, repo):
        with pytest.raises(DriveValidationError):
            await repo.create_drive(
                _req(scope_type="graph", scope_id="other"), actor=WORKER, graph_id="g1"
            )

    async def test_drive_id_collision_retries_inside_create_transaction(
        self, repo, monkeypatch
    ):
        monkeypatch.setattr(repo, "_new_drive_id", lambda kind: f"{kind}-repeat")
        first = await repo.create_drive(_req(), actor=WORKER, graph_id="g1")
        ids = iter(("generic-repeat", "generic-fresh"))
        monkeypatch.setattr(repo, "_new_drive_id", lambda kind: next(ids))
        second = await repo.create_drive(_req(), actor=WORKER, graph_id="g1")
        assert first.drive_id == "generic-repeat"
        assert second.drive_id == "generic-fresh"


# ── update + CAS ──────────────────────────────────────────────────


class TestUpdate:

    async def test_stale_revision_conflicts(self, repo):
        did = await _make(repo)
        with pytest.raises(DriveConflictError):
            await repo.update_drive(
                did, DrivePatch(title="x"), expected_revision=99, actor=WORKER
            )
        # nothing persisted: revision unchanged, no extra audit row
        rec = await repo.get(did)
        assert rec.revision == 1
        assert [a.operation for a in await repo.list_audit(did)] == ["create"]

    async def test_concurrent_same_revision_one_loser(self, repo):
        did = await _make(repo)

        async def upd():
            return await repo.update_drive(
                did, DrivePatch(title="c"), expected_revision=1, actor=WORKER
            )

        results = await asyncio.gather(upd(), upd(), return_exceptions=True)
        losers = [r for r in results if isinstance(r, DriveConflictError)]
        winners = [r for r in results if not isinstance(r, Exception)]
        assert len(losers) == 1 and len(winners) == 1
        rec = await repo.get(did)
        assert rec.revision == 2  # advanced exactly once


# ── mutation isolation (R1-07) ────────────────────────────────────


class TestMutationIsolation:
    """A stored record's nested mutable payloads must not alias caller state.

    ``DriveRecord`` is a frozen dataclass holding mutable dicts; a caller that
    mutates ``spec``/``metadata``/``presentation``/``policy_options`` in place
    on a fetched record must not be able to change canonical state without a
    revision/audit. Both backends must expose identical isolation.
    """

    async def test_mutating_fetched_record_does_not_change_canonical_state(self, repo):
        did = await _make(
            repo,
            spec={"nested": {"k": "v"}},
            metadata={"m": [1, 2]},
            presentation={"p": "x"},
            policy_options={"o": {"deep": 1}},
        )
        fetched = await repo.get(did)
        fetched.spec["nested"]["k"] = "hacked"
        fetched.spec["added"] = True
        fetched.metadata["m"].append(99)
        fetched.presentation["p"] = "tampered"
        fetched.policy_options["o"]["deep"] = 999

        again = await repo.get(did)
        assert again.spec == {"nested": {"k": "v"}}
        assert again.metadata == {"m": [1, 2]}
        assert again.presentation == {"p": "x"}
        assert again.policy_options == {"o": {"deep": 1}}
        assert again.revision == 1
        assert [a.operation for a in await repo.list_audit(did)] == ["create"]

    async def test_mutating_request_after_create_does_not_leak(self, repo):
        spec = {"live": {"x": 1}}
        rec = await repo.create_drive(_req(spec=spec), actor=WORKER, graph_id="g1")
        spec["live"]["x"] = 2
        spec["injected"] = True
        again = await repo.get(rec.drive_id)
        assert again.spec == {"live": {"x": 1}}

    async def test_progress_evidence_isolated(self, repo):
        did = await _make(repo)
        await repo.report_progress(
            did, summary="s", evidence={"e": {"n": 1}}, actor=WORKER
        )
        rows = await repo.list_progress(did)
        rows[0].evidence["e"]["n"] = 999
        again = await repo.list_progress(did)
        assert again[0].evidence == {"e": {"n": 1}}


# ── idempotency ───────────────────────────────────────────────────


class TestIdempotency:
    async def test_same_key_same_op_returns_original_one_audit(self, repo):
        req = _req(idempotency_key="k1")
        rec1 = await repo.create_drive(req, actor=WORKER, graph_id="g1")
        rec2 = await repo.create_drive(req, actor=WORKER, graph_id="g1")
        assert rec1.drive_id == rec2.drive_id
        # exactly ONE drive and one audit row despite two calls
        assert len(await repo.list_drives(DriveQuery())) == 1
        assert len(await repo.list_audit(rec1.drive_id)) == 1

    async def test_same_key_different_op_conflicts(self, repo):
        await repo.create_drive(_req(idempotency_key="k1"), actor=WORKER, graph_id="g1")
        with pytest.raises(DriveIdempotencyConflictError):
            await repo.create_drive(
                _req(title="DIFFERENT", idempotency_key="k1"),
                actor=WORKER,
                graph_id="g1",
            )

    async def test_idempotency_is_per_actor(self, repo):
        # The ledger is keyed on (actor, key): the same key from two actors is
        # two independent operations, not a collision.
        await repo.create_drive(
            _req(idempotency_key="shared"), actor=WORKER, graph_id="g1"
        )
        await repo.create_drive(
            _req(
                idempotency_key="shared",
                scope_type="graph",
                scope_id="g1",
                owner=OTHER,
                owner_scope="graph",
                created_by=OTHER,
            ),
            actor=OTHER,
            graph_id="g1",
        )
        assert len(await repo.list_drives(DriveQuery())) == 2

    async def test_idempotent_update_replays_result(self, repo):
        did = await _make(repo)
        r1 = await repo.update_drive(
            did,
            DrivePatch(title="z"),
            expected_revision=1,
            actor=WORKER,
            idempotency_key="u1",
        )
        r2 = await repo.update_drive(
            did,
            DrivePatch(title="z"),
            expected_revision=1,
            actor=WORKER,
            idempotency_key="u1",
        )
        assert r1.revision == r2.revision == 2
        # replay must not double-apply: still exactly one update audit row
        assert [a.operation for a in await repo.list_audit(did)] == ["create", "update"]


# ── assignment / reassignment ─────────────────────────────────────


class TestAssignment:

    async def test_superseded_delivery_not_reclaimable(self, repo):
        rec = await repo.create_drive(
            _req(scope_type="graph", scope_id="g1", assignee_creature_id="worker"),
            actor=USER,
            graph_id="g1",
        )
        did = rec.drive_id
        await repo.enqueue_delivery(did, reason="ready")
        await repo.claim_deliveries("disp1", 10, lease_seconds=30)
        # reassignment supersedes the in-flight delivery
        await repo.assign_drive(
            did,
            assignee_creature_id="other",
            assignee_graph_id="g1",
            expected_revision=1,
            actor=USER,
        )
        # the superseded delivery must never be handed out again
        assert await repo.claim_deliveries("disp2", 10, lease_seconds=30) == ()
        assert (await repo.list_deliveries(did))[0].state == "superseded"

    async def test_a_drive_of_a_creature_stays_with_it(self, repo):
        did = await _make(repo)
        now = {"expected_revision": 1, "actor": WORKER}
        with pytest.raises(DriveValidationError):
            await repo.unassign_drive(did, **now)
        with pytest.raises(DriveValidationError):
            await repo.assign_drive(
                did, assignee_creature_id="other", assignee_graph_id="g1", **now
            )


# ── deliveries: enqueue / claim / mark / purge ────────────────────


class TestDelivery:

    async def test_enqueue_unassigned_rejected(self, repo):
        rec = await repo.create_drive(
            _req(scope_type="graph", scope_id="g1"), actor=USER, graph_id="g1"
        )
        with pytest.raises(DriveValidationError):
            await repo.enqueue_delivery(rec.drive_id, reason="ready")

    async def test_a_claim_holds_until_its_lease_ends(self, repo):
        did = await _make(repo)
        await repo.enqueue_delivery(did, reason="ready")
        await repo.claim_deliveries("disp1", 10, lease_seconds=30)
        assert await repo.claim_deliveries("disp2", 10, lease_seconds=30) == ()
        repo.clock.advance(60)
        assert len(await repo.claim_deliveries("disp2", 10, lease_seconds=30)) == 1
        assert (await repo.get_assignment(did)).lease_owner == "disp2"

    async def test_future_available_at_not_claimed(self, repo):
        did = await _make(repo)
        future = repo.clock() + timedelta(seconds=60)
        await repo.enqueue_delivery(did, reason="retry", available_at=future)
        assert await repo.claim_deliveries("disp1", 10, lease_seconds=30) == ()
        repo.clock.advance(120)
        assert len(await repo.claim_deliveries("disp1", 10, lease_seconds=30)) == 1

    @pytest.mark.parametrize("ended", [False, True])
    async def test_only_what_a_finished_drive_sent_is_purged(self, repo, ended):
        did = await _make(repo)
        sent = await repo.enqueue_delivery(did, reason="ready")
        await repo.mark_delivery(sent.delivery_id, "acknowledged")
        if ended:
            await repo.transition_drive(
                did, DriveStatus.COMPLETED, expected_revision=1, actor=WORKER
            )
        repo.clock.advance(10_000)
        removed = await repo.purge_deliveries(
            acknowledged_seconds=1, superseded_seconds=1
        )
        assert removed == int(ended)
        assert len(await repo.list_deliveries(did)) == int(not ended)


# ── queries ───────────────────────────────────────────────────────


class TestQuery:
    async def test_filters(self, repo):
        a = await repo.create_drive(
            _req(kind="generic", title="a"), actor=WORKER, graph_id="g1"
        )
        b = await repo.create_drive(
            _req(
                kind="goal",
                title="b",
                scope_type="graph",
                scope_id="g1",
                owner=USER,
                owner_scope="actor",
                created_by=USER,
            ),
            actor=USER,
            graph_id="g1",
        )
        await repo.transition_drive(
            b.drive_id, DriveStatus.COMPLETED, expected_revision=1, actor=USER
        )
        by_kind = await repo.list_drives(DriveQuery(kinds=frozenset({"goal"})))
        assert {r.drive_id for r in by_kind} == {b.drive_id}
        by_status = await repo.list_drives(
            DriveQuery(statuses=frozenset({DriveStatus.ACTIVE}))
        )
        assert {r.drive_id for r in by_status} == {a.drive_id}
        by_owner = await repo.list_drives(DriveQuery(owner=USER))
        assert {r.drive_id for r in by_owner} == {b.drive_id}
        non_terminal = await repo.list_drives(DriveQuery(include_terminal=False))
        assert {r.drive_id for r in non_terminal} == {a.drive_id}
        by_assignee = await repo.list_drives(DriveQuery(assignee_creature_id="worker"))
        assert {r.drive_id for r in by_assignee} == {a.drive_id}


# ── outbox ────────────────────────────────────────────────────────


class TestOutbox:
    async def test_mark_dispatched_and_watch(self, repo):
        await _make(repo)
        pending = await repo.list_outbox()
        assert len(pending) == 1
        await repo.mark_outbox_dispatched(pending[0].outbox_id)
        assert await repo.list_outbox() == ()
        assert len(await repo.list_outbox(include_dispatched=True)) == 1
        # watch_outbox drains only undispatched, owns no loop
        await _make(repo)
        seen = [e async for e in repo.watch_outbox()]
        assert all(not e.dispatched for e in seen) and len(seen) == 1


# ── export / import (Phase F seam) ────────────────────────────────


class TestExportImport:
    async def test_round_trip_moves_rows(self, repo, tmp_path):
        did = await _make(repo)
        other = await _make(repo)
        sent = await repo.enqueue_delivery(did, reason="ready")
        await repo.mark_delivery(
            sent.delivery_id, "dead_letter", reason="turn_error", detail={"tries": 3}
        )
        await repo.report_progress(did, summary="p", evidence={}, actor=WORKER)
        payload = await repo.export_rows(drive_ids=frozenset({did}))
        dest = SqliteDriveRepository(
            str(tmp_path / "dest.sqlite"), clock=Clock(), id_factory=_ids()
        )
        try:
            await dest.import_rows(payload)
            moved = await dest.get(did)
            assert moved is not None and moved.title == "watch"
            assert await dest.get(other) is None
            again = await dest.export_rows()
            assert again["dead_letters"] == payload["dead_letters"]
            [dead] = again["dead_letters"]
            assert (dead["reason"], dead["detail"]) == ("turn_error", {"tries": 3})
            assert len(await dest.list_deliveries(did)) == 1
            assert len(await dest.list_progress(did)) == 1
            assert [a.operation for a in await dest.list_audit(did)] == [
                "create",
                "report_progress",
            ]
        finally:
            dest.close_blocking()

    async def test_import_wrong_schema_rejected(self, repo):
        with pytest.raises(DriveValidationError):
            await repo.import_rows({"wire_schema": 999})


# ── mutation staging is atomic (rollback discards) ────────────────


class TestTransactionAtomicity:
    async def test_exception_before_commit_persists_nothing(self, repo):
        did = await _make(repo)
        rec = await repo.get(did)
        with pytest.raises(RuntimeError):
            async with repo.transaction() as txn:
                # stage a partial mutation (a drive row WITHOUT its audit/outbox)
                bumped = type(rec)(**{**rec.__dict__, "title": "GHOST", "revision": 2})
                await txn.apply(Mutation(drives=[bumped]))
                raise RuntimeError("crash before commit")
        after = await repo.get(did)
        assert after.title == "watch" and after.revision == 1

    async def test_mid_commit_failure_restores_full_precommit_state(self, monkeypatch):
        # Memory-backend specific: the failure is interposed inside the real
        # _apply, AFTER the drive row is written but BEFORE the delete step, so a
        # non-atomic commit would leave a PARTIALLY-COMMITTED title visible.
        clock = Clock()
        repo = MemoryDriveRepository(clock=clock, id_factory=_ids())
        repo.clock = clock
        did = await _make(repo)
        keep = await _make(repo, title="keep")
        before = await repo.get(did)
        assert before.title == "watch" and before.revision == 1

        def boom(_drive_id):
            raise RuntimeError("late commit failure")

        monkeypatch.setattr(repo, "_delete_drive_cascade", boom)

        bumped = type(before)(
            **{**before.__dict__, "title": "PARTIALLY-COMMITTED", "revision": 2}
        )
        with pytest.raises(RuntimeError, match="late commit failure"):
            async with repo.transaction() as txn:
                # drives applies first (mutates title), deleted_drives runs last
                await txn.apply(Mutation(drives=[bumped], deleted_drives=[keep]))

        after = await repo.get(did)
        assert after.title == "watch" and after.revision == 1
        assert await repo.get(keep) is not None

        # a subsequent successful transaction still commits cleanly
        monkeypatch.undo()
        async with repo.transaction() as txn:
            mutation, record = build_create(
                _req(),
                actor=WORKER,
                graph_id="g1",
                status=DriveStatus.ACTIVE,
                now=repo.clock(),
                mint=repo._mint,
            )
            await txn.apply(mutation)
        assert await repo.get(record.drive_id) is not None
