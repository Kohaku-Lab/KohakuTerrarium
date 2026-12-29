"""Behaviour contract for the Drive dispatcher (design §5, §6.1).

Delivery races, stale/duplicate suppression, retry-backoff schedule, dead-letter,
fairness, backpressure, recovery, and clean start/stop over the real
``MemoryDriveRepository`` + a scriptable ``FakeSink`` with injected clock/rng.
"""

import asyncio
import logging
from datetime import timedelta

from kohakuterrarium.terrarium.drive.config import DriveRetryConfig
from kohakuterrarium.terrarium.drive.delivery.delivery import (
    USER_INTERRUPTED_REASON,
)
from kohakuterrarium.terrarium.drive.goal import (
    GoalDriveRegistration,
    build_goal_spec,
)
from kohakuterrarium.terrarium.drive.manager.readiness import settled_by_turn
from kohakuterrarium.terrarium.drive.manager.manager import DriveManager
from kohakuterrarium.terrarium.drive.repository.memory import MemoryDriveRepository
from kohakuterrarium.terrarium.drive.models import DriveStatus
from kohakuterrarium.terrarium.drive.registration.registration import (
    GenericDriveRegistration,
)
from kohakuterrarium.terrarium.drive.requests import DrivePatch
from kohakuterrarium.terrarium.drive.sink import (
    DeliveryOutcome,
    Settlement,
    SettlementStatus,
)
from kohakuterrarium.terrarium.drive.snapshot.snapshot import EnabledRegistrySnapshot
from kohakuterrarium.terrarium.drive.store.store import SqliteDriveRepository

from tests.unit.terrarium.drive._harness import (
    OTHER,
    WORKER,
    Clock,
    FakeSink,
    ScriptedRng,
    build_manager,
    creature_request,
    graph_request,
    ids,
    kinds,
    make_config,
    make_snapshot,
)


async def _round(h) -> None:
    await h.manager.dispatcher.dispatch_once()
    await h.manager.dispatcher.drain()


async def _create_worker(h, **over) -> str:
    record = await h.manager.create_drive(
        creature_request(**over), actor=WORKER, graph_id="g1"
    )
    return record.drive_id


# ── stopped assignee: deferred, no failure count ──────────────────────


class TestStoppedAssignee:
    async def test_a_stopped_assignee_is_no_failure_and_gets_it_later(self):
        h = build_manager()
        h.sink.stopped.add("worker")
        did = await _create_worker(h)
        await _round(h)
        delivery = (await h.repo.list_deliveries(did))[0]
        assert (delivery.state, delivery.attempt) == ("pending", 0)  # §6.1
        assert "drive_delivery_deferred" in kinds(h.observations)
        h.sink.stopped.discard("worker")
        await _round(h)
        assert (await h.repo.list_deliveries(did))[0].state == "acknowledged"


# ── stale / duplicate suppression ─────────────────────────────────────


class TestStaleSuppression:
    async def test_revision_bump_supersedes_pending_delivery(self):
        h = build_manager()
        did = await _create_worker(h)
        await h.manager.update_drive(
            did, DrivePatch(title="v2"), expected_revision=1, actor=WORKER
        )
        await _round(h)
        assert h.sink.delivered == []
        assert (await h.repo.list_deliveries(did))[0].state == "superseded"

    async def test_reassign_epoch_fences_old_delivery(self):
        h = build_manager()
        rec = await h.manager.create_drive(
            graph_request(), actor=WORKER, graph_id="g1", is_privileged=True
        )
        did = rec.drive_id
        old = (await h.repo.list_deliveries(did))[0]
        await h.manager.reassign(
            did, "other", "g1", expected_revision=1, actor=WORKER, is_privileged=True
        )
        states = {d.delivery_id: d.state for d in await h.repo.list_deliveries(did)}
        assert states[old.delivery_id] == "superseded"
        await _round(h)
        assert {d.creature_id for d in h.sink.delivered} == {"other"}

    async def test_duplicate_logical_send_yields_one_admission(self):
        h = build_manager()
        did = await _create_worker(h)
        # a second physical row with the SAME logical key (revision/epoch/gen)
        await h.repo.enqueue_delivery(did, reason="ready")
        await _round(h)
        states = sorted(d.state for d in await h.repo.list_deliveries(did))
        assert states.count("superseded") == 1
        assert len(h.sink.delivered) == 1


# ── retry / backoff / dead-letter ─────────────────────────────────────


class TestRetry:
    async def test_backoff_schedule_and_dead_letter(self):
        clock = Clock()
        t0 = clock()
        h = build_manager(
            clock=clock,
            sink=FakeSink(default=SettlementStatus.ERROR),
            rng=ScriptedRng((0.5,)),  # no jitter -> exact backoff
            config=make_config(
                retry=DriveRetryConfig(max_attempts=3, initial_backoff_s=2)
            ),
        )
        did = await _create_worker(h)

        await _round(h)
        d1 = (await h.repo.list_deliveries(did))[0]
        assert d1.state == "retry_wait" and d1.attempt == 1
        assert d1.last_error
        assert d1.available_at == t0 + timedelta(seconds=2)

        clock.advance(2)
        await _round(h)
        d2 = (await h.repo.list_deliveries(did))[0]
        assert d2.state == "retry_wait" and d2.attempt == 2
        assert d2.available_at == t0 + timedelta(seconds=6)  # +2 then +4

        clock.advance(4)
        await _round(h)
        d3 = (await h.repo.list_deliveries(did))[0]
        assert d3.state == "dead_letter"
        assert (await h.repo.get(did)).status is DriveStatus.BLOCKED  # §5.6 default
        outbox = [e.kind for e in await h.repo.list_outbox(include_dispatched=True)]
        assert "drive_dead_lettered" in outbox
        assert "drive_delivery_dead_lettered" in kinds(h.observations)

    async def test_sink_exception_is_transient_retry(self):
        h = build_manager()
        h.sink.raise_on.add("worker")
        did = await _create_worker(h)
        await _round(h)
        delivery = (await h.repo.list_deliveries(did))[0]
        assert delivery.state == "retry_wait" and delivery.attempt == 1


# ── fairness / scheduler order ────────────────────────────────────────


class TestFairness:
    async def test_one_admission_per_assignee_per_round(self):
        h = build_manager()
        await _create_worker(h, title="a")
        await _create_worker(h, title="b")
        await h.manager.dispatcher.dispatch_once()
        assert len(h.sink.delivered) == 1
        await h.manager.dispatcher.drain()
        await _round(h)
        assert len(h.sink.delivered) == 2

    async def test_scheduler_prefers_higher_priority(self):
        h = build_manager()
        await _create_worker(h, title="low", priority=0)
        high = await _create_worker(h, title="high", priority=10)
        await h.manager.dispatcher.dispatch_once()
        assert h.sink.delivered[0].event.context["drive_id"] == high

    async def test_max_consecutive_yields_to_foreign_work(self):
        h = build_manager(config=make_config(max_consecutive_drive_turns=1))
        await _create_worker(h, title="a")
        await _create_worker(h, title="b")
        await _round(h)  # first admitted -> consecutive == 1
        assert len(h.sink.delivered) == 1
        h.sink.foreign.add("worker")
        await h.manager.dispatcher.dispatch_once()  # should yield, not admit
        assert len(h.sink.delivered) == 1
        assert "drive_yielded" in kinds(h.observations)
        h.sink.foreign.discard("worker")
        await _round(h)
        assert len(h.sink.delivered) == 2


# ── backpressure (dispatch side) ──────────────────────────────────────


class TestBackpressure:
    async def test_concurrency_limit_is_observable(self):
        gate = asyncio.Event()
        h = build_manager(config=make_config(dispatcher_concurrency=1))
        h.sink.gate = gate
        await _create_worker(h, title="w")
        await h.manager.create_drive(
            creature_request(
                title="o", scope_id="other", owner=OTHER, created_by=OTHER
            ),
            actor=OTHER,
            graph_id="g1",
        )
        await h.manager.dispatcher.dispatch_once()  # one admitted (gated), one blocked
        assert len(h.sink.delivered) == 1
        assert "drive_backpressured" in kinds(h.observations)
        gate.set()
        await h.manager.dispatcher.drain()
        await _round(h)
        assert len(h.sink.delivered) == 2


# ── projection failure fails closed ───────────────────────────────────


class TestProjectionFailure:
    async def test_projection_error_retries_not_delivered(self):
        class BadProjection(GenericDriveRegistration):
            def project_event(self, drive, assignment, reason):
                raise RuntimeError("projection boom")

        snap = EnabledRegistrySnapshot.build([BadProjection()])
        h = build_manager(snapshot=snap)
        did = await _create_worker(h)
        await _round(h)
        delivery = (await h.repo.list_deliveries(did))[0]
        assert h.sink.delivered == []  # never reached the sink
        assert delivery.state == "retry_wait"


# ── start / stop lifecycle ────────────────────────────────────────────


class TestLifecycle:

    async def test_stop_release_survives_sqlite_reopen(self, tmp_path):
        clock = Clock()
        path = str(tmp_path / "d.sqlite")
        repo = SqliteDriveRepository(path, clock=clock, id_factory=ids("r"))
        manager = DriveManager(
            repo,
            EnabledRegistrySnapshot.build([GenericDriveRegistration()]),
            make_config(),
            FakeSink(),
            clock=clock,
            rng=ScriptedRng(),
            id_factory=ids("m"),
        )
        rec = await manager.create_drive(
            creature_request(), actor=WORKER, graph_id="g1"
        )
        did = rec.drive_id
        await repo.claim_deliveries("drive-dispatcher", 10, lease_seconds=30)
        await manager.stop()  # release is committed durably before we close
        repo.close_blocking()

        reopened = SqliteDriveRepository(path, clock=clock, id_factory=ids("r2"))
        try:
            assert (await reopened.get_assignment(did)).lease_owner is None
            assert (await reopened.list_deliveries(did))[0].state == "pending"
            again = await reopened.claim_deliveries("fresh", 10, lease_seconds=30)
            assert len(again) == 1
        finally:
            reopened.close_blocking()


# ── observer failure is fail-open ─────────────────────────────────────


class TestObserverFailure:
    async def test_raising_observer_does_not_break_delivery(self):
        clock = Clock()
        repo = MemoryDriveRepository(clock=clock, id_factory=ids("r"))
        sink = FakeSink()

        def boom(_obs):
            raise RuntimeError("observer boom")

        manager = DriveManager(
            repo,
            EnabledRegistrySnapshot.build([GenericDriveRegistration()]),
            make_config(),
            sink,
            observer=boom,
            clock=clock,
            rng=ScriptedRng(),
            id_factory=ids("m"),
        )
        record = await manager.create_drive(
            creature_request(), actor=WORKER, graph_id="g1"
        )
        await manager.dispatcher.dispatch_once()
        await manager.dispatcher.drain()
        assert (await repo.list_deliveries(record.drive_id))[0].state == "acknowledged"


# ── repository closed underneath a running round (design §6.4) ────────


class _GateDeliverSink:
    """Blocks INSIDE ``deliver`` so a dispatch round stays in-flight until the
    gate opens — lets a test close the repo while a round is mid-flight."""

    def __init__(self) -> None:
        self.gate = asyncio.Event()
        self.in_deliver = asyncio.Event()

    async def deliver(self, creature_id, event, *, delivery_id):
        self.in_deliver.set()
        await self.gate.wait()

        async def _settle() -> Settlement:
            return Settlement(SettlementStatus.OK)

        return DeliveryOutcome.accepted(_settle)

    def has_queued_foreign_work(self, creature_id) -> bool:
        return False


class _Capture(logging.Handler):
    def __init__(self) -> None:
        super().__init__()
        self.messages: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.messages.append(record.getMessage())


class TestRepoCloseRace:
    async def test_repo_close_mid_round_quiesces_cleanly(self, tmp_path):
        # A store close that shuts the repo executor while a dispatch round is
        # in flight must quiesce the dispatcher — ZERO "dispatch round failed"
        # logs and no crash in stop() — not spin against the dead executor.
        clock = Clock()
        repo = SqliteDriveRepository(
            str(tmp_path / "d.sqlite"), clock=clock, id_factory=ids("r")
        )
        sink = _GateDeliverSink()
        manager = DriveManager(
            repo,
            EnabledRegistrySnapshot.build([GenericDriveRegistration()]),
            make_config(),
            sink,
            clock=clock,
            rng=ScriptedRng(),
            id_factory=ids("m"),
            scan_interval=0.02,
        )
        capture = _Capture()
        lg = logging.getLogger("kohakuterrarium.terrarium.drive.delivery.delivery")
        lg.addHandler(capture)
        lg.setLevel(logging.ERROR)
        try:
            await manager.create_drive(creature_request(), actor=WORKER, graph_id="g1")
            await manager.start()
            # A round is now in flight, blocked inside the sink's deliver().
            await asyncio.wait_for(sink.in_deliver.wait(), timeout=30)
            repo.close_blocking()  # companion closer shuts the executor
            sink.gate.set()  # the in-flight round resumes -> repo call on a dead repo
            await manager.stop()  # must not raise
        finally:
            lg.removeHandler(capture)
            repo.close_blocking()
        assert [m for m in capture.messages if "dispatch round failed" in m] == []

    async def test_stop_awaits_in_flight_round_before_returning(self, tmp_path):
        # A clean stop() must fully drain the in-flight round — its repo calls
        # included — before returning, so a companion closer that runs after a
        # clean stop never races a live round (design §6.4). Here the round is
        # held mid-deliver; releasing the gate lets the awaited stop() drain it.
        clock = Clock()
        repo = SqliteDriveRepository(
            str(tmp_path / "d.sqlite"), clock=clock, id_factory=ids("r")
        )
        sink = _GateDeliverSink()
        manager = DriveManager(
            repo,
            EnabledRegistrySnapshot.build([GenericDriveRegistration()]),
            make_config(),
            sink,
            clock=clock,
            rng=ScriptedRng(),
            id_factory=ids("m"),
            scan_interval=0.02,
        )
        try:
            rec = await manager.create_drive(
                creature_request(), actor=WORKER, graph_id="g1"
            )
            await manager.start()
            await asyncio.wait_for(sink.in_deliver.wait(), timeout=30)
            # Open the gate concurrently so the awaited stop() drains the round.
            opener = asyncio.ensure_future(_set_soon(sink.gate))
            await manager.stop()
            await opener
            # The round settled on the LIVE repo and its dispatcher lease is gone.
            deliveries = await repo.list_deliveries(rec.drive_id)
            assert deliveries[0].state == "acknowledged"
            assert (await repo.get_assignment(rec.drive_id)).lease_owner is None
        finally:
            repo.close_blocking()


async def _set_soon(event: asyncio.Event) -> None:
    event.set()


# ── user interrupt: acknowledged with a reason, paused, never re-armed ──


async def _create_continuing_goal(h) -> str:
    record = await h.manager.create_drive(
        creature_request(
            kind="goal",
            spec=build_goal_spec("keep going", autonomy="continue_when_ready"),
        ),
        actor=WORKER,
        graph_id="g1",
    )
    return record.drive_id


class TestUserInterrupt:

    async def test_a_turn_the_user_stopped_pauses_the_goal_and_is_not_repeated(self):
        sink = FakeSink(default=SettlementStatus.INTERRUPTED)
        h = build_manager(sink=sink, snapshot=make_snapshot(GoalDriveRegistration()))
        did = await _create_continuing_goal(h)
        first = (await h.repo.list_deliveries(did))[0]
        sink.per_delivery_detail[first.delivery_id] = {"interrupted_by_user": True}

        await _round(h)
        await h.manager._scan_ready()
        await _round(h)

        (settled,) = await h.repo.list_deliveries(did)
        assert (settled.state, settled.attempt) == ("acknowledged", 0)
        assert settled.ack_reason == USER_INTERRUPTED_REASON
        assert not settled_by_turn(settled)
        assert len(sink.delivered) == 1
        record = await h.repo.get(did)
        assert record.status is DriveStatus.PAUSED
        assert record.status_reason == USER_INTERRUPTED_REASON
        # Who looks at it is told.
        [told] = [o for o in h.observations if o.kind == "drive_status_changed"]
        assert told.payload["status"] == "paused"
        assert told.payload["revision"] == record.revision

        # Resumed by hand it gets a turn of its own, once.
        sink.default = SettlementStatus.OK
        await h.manager.transition(
            did, DriveStatus.ACTIVE, expected_revision=record.revision, actor=WORKER
        )
        await _round(h)
        assert len(sink.delivered) == 2
        assert "superseded" not in {d.state for d in await h.repo.list_deliveries(did)}

    async def test_the_users_next_turn_resumes_and_redelivers(self):
        sink = FakeSink(default=SettlementStatus.INTERRUPTED)
        h = build_manager(sink=sink, snapshot=make_snapshot(GoalDriveRegistration()))
        did = await _create_continuing_goal(h)
        first = (await h.repo.list_deliveries(did))[0]
        sink.per_delivery_detail[first.delivery_id] = {"interrupted_by_user": True}
        await _round(h)
        assert (await h.repo.get(did)).status is DriveStatus.PAUSED

        sink.default = SettlementStatus.OK
        assert await h.manager.resume_user_interrupted("someone-else") == ()
        assert await h.manager.resume_user_interrupted("worker") == (did,)
        resumed = await h.repo.get(did)
        assert resumed.status is DriveStatus.ACTIVE
        assert resumed.status_reason is None
        await _round(h)

        redelivered = [
            d for d in await h.repo.list_deliveries(did) if d.reason == "resume"
        ]
        assert [d.state for d in redelivered] == ["acknowledged"]
        assert len(sink.delivered) == 2
        assert await h.manager.resume_user_interrupted("worker") == ()

        active = await h.repo.get(did)
        await h.manager.transition(
            did, DriveStatus.PAUSED, expected_revision=active.revision, actor=WORKER
        )
        assert await h.manager.resume_user_interrupted("worker") == ()
        assert (await h.repo.get(did)).status is DriveStatus.PAUSED

    async def test_a_stop_holds_every_drive_that_would_start_a_turn(self):
        # The fault: the user stops an answer, and a resting or queued goal starts
        # the creature again a moment later.
        h = build_manager(snapshot=make_snapshot(GoalDriveRegistration()))
        goes_on = await _create_continuing_goal(h)
        by_hand = (
            await h.manager.create_drive(
                creature_request(
                    kind="goal", spec=build_goal_spec("once", autonomy="manual")
                ),
                actor=WORKER,
                graph_id="g1",
            )
        ).drive_id
        for _ in range(3):
            await _round(h)
            # Who had its turn comes after who still waits for one.
            h.clock.advance(1)
        turns = len(h.sink.delivered)

        await h.manager.pause_going_on("worker")
        await h.manager._scan_ready()
        await _round(h)
        assert len(h.sink.delivered) == turns
        assert (await h.repo.get(goes_on)).status is DriveStatus.PAUSED
        # A goal that waits for a wake is not one that would go on.
        assert (await h.repo.get(by_hand)).status is DriveStatus.ACTIVE

        assert await h.manager.resume_user_interrupted("worker") == (goes_on,)
        await _round(h)
        assert len(h.sink.delivered) == turns + 1

    async def test_wait_settled_returns_once_the_interrupt_has_paused_the_drive(self):
        sink = FakeSink(default=SettlementStatus.INTERRUPTED)
        sink.gate = asyncio.Event()
        h = build_manager(sink=sink)
        did = await _create_worker(h)
        first = (await h.repo.list_deliveries(did))[0]
        sink.per_delivery_detail[first.delivery_id] = {"interrupted_by_user": True}
        await h.manager.dispatcher.dispatch_once()
        assert (await h.repo.get(did)).status is DriveStatus.ACTIVE

        sink.gate.set()
        await h.manager.dispatcher.wait_settled("worker")

        assert (await h.repo.get(did)).status is DriveStatus.PAUSED
        assert await h.manager.resume_user_interrupted("worker") == (did,)

    async def test_wait_settled_gives_up_on_a_delivery_that_never_settles(self):
        sink = FakeSink()
        sink.gate = asyncio.Event()
        h = build_manager(sink=sink)
        await _create_worker(h)
        await h.manager.dispatcher.dispatch_once()

        assert await h.manager.dispatcher.wait_settled("worker", timeout=0.01) is False
        assert await h.manager.dispatcher.wait_settled("nobody") is True
        sink.gate.set()
        await h.manager.dispatcher.drain()
        assert await h.manager.dispatcher.wait_settled("worker") is True
