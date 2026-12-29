"""Unit tests for :mod:`terrarium.drive.runtime` — the engine-side glue.

Pins: ``build_drive_runtime`` validation; the engine sink's admit /
rejected-because-stopped decision + settlement mapping; the fairness probe;
observation -> EngineEvent mapping (mapped kinds surface, internal kinds drop);
reconfigure results (applied_live / restart_required / rejected); and lifecycle
delegation (creature removal orphans a creature-scoped drive).
"""

import asyncio
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from kohakuterrarium.core.turn import TurnResult
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.terrarium.drive.config import (
    DriveRuntimeConfig,
    default_registrations,
)
from kohakuterrarium.terrarium.drive.store.store import DriveRepositoryClosedError
from kohakuterrarium.terrarium.drive.models import ActorRef, DriveStatus
from kohakuterrarium.terrarium.drive.registration.registration import (
    DriveRegistrationDescriptor,
    GenericDriveRegistration,
)
from kohakuterrarium.terrarium.drive.requests import CreateDriveRequest
from kohakuterrarium.terrarium.drive.runtime import (
    RESTART_REQUIRED,
    DriveRuntime,
    _EngineDriveSink,
    _result_to_settlement,
    build_drive_runtime,
)
from kohakuterrarium.terrarium.drive.sink import SettlementStatus
from kohakuterrarium.terrarium.events import EventKind

WORKER = ActorRef("creature", "worker")


class _Clock:
    def __init__(self):
        self.t = datetime(2026, 7, 11, tzinfo=timezone.utc)

    def __call__(self):
        return self.t

    def advance(self, s):
        self.t += timedelta(seconds=s)


class _FakeAgentState:
    def __init__(self):
        self._pending_mid_turn_inputs: list = []
        self.held_event_types: list[str] = []

    def holds_event_type(self, prefix: str) -> bool:
        return any(kind.startswith(prefix) for kind in self.held_event_types)

    @property
    def has_pending_mid_turn_inputs(self) -> bool:
        # Mirror Agent.has_pending_mid_turn_inputs — the public probe the
        # sink reads (no private-field access).
        return bool(self._pending_mid_turn_inputs)


class _FakeCreature:
    def __init__(
        self,
        cid,
        *,
        running=True,
        result=None,
        paused=False,
        stop_requested=False,
        naturally_idle=False,
        restoration_ready=True,
    ):
        self.creature_id = cid
        self.restoration_ready = restoration_ready
        self._running = running
        self.paused = paused
        self.stop_requested = stop_requested
        self.naturally_idle = naturally_idle
        self.start_count = 0
        self.agent = _FakeAgentState()
        self.result = result if result is not None else TurnResult(status="ok")
        self.injected: list = []

    @property
    def is_running(self):
        return self._running

    def is_naturally_idle(self):
        return self.naturally_idle

    async def start(self, *, requested=True):
        self.start_count += 1
        self._running = True
        if requested:
            self.stop_requested = False

    async def wait_restoration_ready(self):
        return None

    async def inject_event(self, event, *, correlation_id=None):
        self.injected.append((event, correlation_id))
        return self.result


class _FakeEngine:
    def __init__(self):
        self._creatures: dict = {}
        self.emitted: list = []

    def _emit(self, ev):
        self.emitted.append(ev)


class _AltRegistration:
    name = "zzz_alt"
    kind = "alt"
    schema_version = 1

    def descriptor(self):
        return DriveRegistrationDescriptor(
            name=self.name,
            kind=self.kind,
            schema_version=1,
            required_roles=frozenset({"spec"}),
        )

    def validate_spec(self, spec):
        return None


def _runtime(engine=None, registrations=None, clock=None):
    return DriveRuntime(
        engine or _FakeEngine(),
        DriveRuntimeConfig(enabled=True),
        tuple(registrations or default_registrations()),
        clock=clock,
    )


# ── engine sink ───────────────────────────────────────────────


@pytest.mark.parametrize(
    "creature",
    [
        _FakeCreature(
            "worker", running=False, stop_requested=True, naturally_idle=True
        ),
        _FakeCreature("worker", running=False),
        # Paused: it runs and takes no turn; a try would count as a failure.
        _FakeCreature("worker", paused=True),
        _FakeCreature("worker", restoration_ready=False),
    ],
    ids=["stopped by the user", "not running", "paused", "still coming back"],
)
async def test_a_creature_that_takes_no_turn_gets_no_delivery(creature):
    engine = _FakeEngine()
    engine._creatures["worker"] = creature
    out = await _EngineDriveSink(engine).deliver("worker", object(), delivery_id="d1")
    assert out.admitted is False
    assert (creature.start_count, creature.injected) == (0, [])


async def test_a_creature_that_went_idle_by_itself_is_started():
    engine = _FakeEngine()
    creature = _FakeCreature("worker", running=False, naturally_idle=True)
    engine._creatures["worker"] = creature
    event = object()
    out = await _EngineDriveSink(engine).deliver("worker", event, delivery_id="d1")
    assert out.admitted is True
    assert (await out.settlement()).status is SettlementStatus.OK
    assert (creature.start_count, creature.injected) == (1, [(event, "d1")])


class _RecordingManager:
    """Records the order of the calls a user turn makes on a graph manager."""

    def __init__(self, settles_after: int = 1):
        self.calls: list[tuple[str, str]] = []
        self.dispatcher = self
        self._polls_left = settles_after

    async def wait_settled(self, assignee: str, *, timeout: float) -> bool:
        self.calls.append(("wait_settled", assignee))
        self._polls_left -= 1
        return self._polls_left <= 0

    async def resume_user_interrupted(self, creature_id: str) -> tuple[str, ...]:
        self.calls.append(("resume", creature_id))
        return ()


class TestUserTurn:
    def _runtime(self, creature, *, settles_after: int = 1):
        engine = _FakeEngine()
        engine._creatures[creature.creature_id] = creature
        runtime = build_drive_runtime(
            engine, DriveRuntimeConfig(enabled=True), default_registrations(), None
        )
        manager = _RecordingManager(settles_after)
        runtime._manager_for_creature = lambda creature_id: manager
        return runtime, manager

    async def test_a_user_turn_polls_until_the_delivery_settles(self):
        runtime, manager = self._runtime(_FakeCreature("worker"), settles_after=3)
        await runtime.on_user_turn("worker")
        assert manager.calls == [("wait_settled", "worker")] * 3 + [
            ("resume", "worker")
        ]

    async def test_a_user_turn_stops_waiting_once_the_creature_holds_the_delivery(
        self,
    ):
        creature = _FakeCreature("worker")
        runtime, manager = self._runtime(creature, settles_after=99)
        original = manager.wait_settled

        async def queue_then_wait(assignee, *, timeout):
            creature.agent.held_event_types.append("drive_ready")
            return await original(assignee, timeout=timeout)

        manager.wait_settled = queue_then_wait
        await runtime.on_user_turn("worker")
        assert manager.calls == [("wait_settled", "worker"), ("resume", "worker")]


@pytest.mark.parametrize(
    ("result", "status"),
    [
        (TurnResult(status="ok"), SettlementStatus.OK),
        (TurnResult(status="error", error="boom"), SettlementStatus.ERROR),
        # A plugin that ends a turn makes it a failed attempt.
        (TurnResult(status="stopped", error="again"), SettlementStatus.ERROR),
        (TurnResult(status="timeout"), SettlementStatus.ERROR),
        (TurnResult(status="rejected"), SettlementStatus.INTERRUPTED),
        (TurnResult(status="interrupted"), SettlementStatus.INTERRUPTED),
        (
            TurnResult(status="ok", interrupted_by_user=True),
            SettlementStatus.INTERRUPTED,
        ),
    ],
)
def test_how_a_turn_ended_is_how_its_delivery_ended(result, status):
    settled = _result_to_settlement(replace(result, correlation_id="d1"))
    assert settled.detail["correlation_id"] == "d1"
    assert settled.status is status
    assert (result.error or "") in settled.detail.get("error", "")
    by_user = settled.detail.get("interrupted_by_user", False)
    assert bool(by_user) is result.interrupted_by_user


# ── reconfigure ───────────────────────────────────────────────


class TestReconfigure:

    def test_remove_registration_restart_required(self):
        engine = _FakeEngine()
        rt = _runtime(
            engine=engine,
            registrations=[GenericDriveRegistration(), _AltRegistration()],
        )
        result = rt.reconfigure([GenericDriveRegistration()])
        assert result == RESTART_REQUIRED
        # The RUNNING snapshot is unchanged — no half-applied state.
        assert "alt" in rt.snapshot.available_kinds()
        assert any(
            e.kind is EventKind.DRIVE_RUNTIME_RECONFIGURE_REQUIRED
            for e in engine.emitted
        )


# ── lifecycle delegation ──────────────────────────────────────


def _creature_request(scope_id="worker"):
    return CreateDriveRequest(
        kind="generic",
        title="watch",
        scope_type="creature",
        scope_id=scope_id,
        owner=ActorRef("creature", scope_id),
        owner_scope="creature",
        created_by=ActorRef("creature", scope_id),
    )


class TestLifecycle:
    async def test_removal_orphans_creature_scoped_drive(self):
        clock = _Clock()
        rt = _runtime(clock=clock)
        # Phase F: the manager is resolved per graph, not one engine-wide.
        manager = rt.manager_for("g1")
        record = await manager.create_drive(
            _creature_request(), actor=WORKER, graph_id="g1"
        )
        affected = await rt.on_creature_removed("worker", graph_id="g1")
        assert record.drive_id in affected
        after = await manager.get_drive(record.drive_id)
        # A creature-scoped drive orphans-and-blocks — never silently reassigned.
        assert after.status is DriveStatus.BLOCKED
        assignment = await manager.get_assignment(record.drive_id)
        assert assignment.assignment_state == "orphaned"

    # ── per-graph partitioning (Phase F, design §3.1) ─────────────

    async def test_on_creature_stopped_tolerates_closed_repo(self):
        clock = _Clock()
        rt = _runtime(clock=clock)

        async def _boom(*_a, **_k):
            raise DriveRepositoryClosedError(
                "Drive repository is closed; its executor has been shut down"
            )

        # Register a creature so _manager_for_creature resolves via graph_id.
        engine = rt._engine
        engine._creatures["worker"] = type("C", (), {"graph_id": "g1"})()
        mgr = rt.manager_for("g1")
        mgr.on_creature_stopped = _boom
        # Must not raise.
        await rt.on_creature_stopped("worker")


# ── start / stop ──────────────────────────────────────────────


class TestStoreBoundWhileStarting:
    @pytest.mark.parametrize("steps", range(8))
    async def test_only_the_dispatcher_of_the_store_goes_on(self, tmp_path, steps):
        """A creature becomes ready while its graph gets a session store: the dispatcher of
        the storage before it ends for good, however the two interleave."""
        others = asyncio.all_tasks()
        rt = _runtime()
        await rt.start()
        store = SessionStore(tmp_path / "s.kohakutr")
        try:
            starting = asyncio.create_task(rt.registry.ensure_started("g1"))
            for _ in range(steps):
                await asyncio.sleep(0)
            binding = asyncio.create_task(rt.registry.bind_store("g1", store))
            for _ in range(steps):
                await asyncio.sleep(0)
            await asyncio.wait_for(rt.registry.ensure_started("g1"), 30)
            await asyncio.wait_for(asyncio.gather(starting, binding), 30)

            assert rt.registry.durability_for("g1") != "ephemeral"
            await asyncio.wait_for(rt.stop(), 30)
            assert asyncio.all_tasks() - others == set()
        finally:
            store.close()


class TestDropStopOrdering:

    async def test_stop_all_drains_scheduled_stops_not_cancels(self):
        # drive-gaps ordering: a fire-and-forget stop from a topology drop must be
        # DRAINED by shutdown (awaited), not cancelled mid-round — a cancelled stop
        # leaves the detached dispatcher's _run racing a closing repo.
        rt = _runtime()
        rt.manager_for("g1")
        await rt.registry.ensure_started("g1")
        dropped = rt.registry.peek("g1")
        assert dropped.dispatcher._task is not None  # running

        rt.registry.drop_graph("g1")  # fire-and-forget stop scheduled
        assert rt.registry._stop_tasks  # a stop is in flight
        assert rt.registry.peek("g1") is None  # detached from _managers

        await rt.registry.stop_all()

        assert dropped.dispatcher._task is None  # drained to completion, not cancelled
        assert rt.registry._stop_tasks == set()
        await rt.stop()


class _BlockingCreature:
    """A creature whose restoration barrier never resolves until cancelled."""

    def __init__(self, cid, graph_id):
        self.creature_id = cid
        self.graph_id = graph_id
        self.is_running = True
        self.started = asyncio.Event()

    async def wait_restoration_ready(self):
        self.started.set()
        await asyncio.Event().wait()  # blocks until the task is cancelled


class TestReconcileDrain:
    async def test_stop_cancels_and_awaits_reconcile_tasks(self):
        # A reconcile task pending at teardown must be cancelled AND awaited so it
        # never calls a repository whose executor the store close is about to shut.
        rt = _runtime()
        creature = _BlockingCreature("c1", "g1")
        rt.schedule_reconcile(creature)
        await asyncio.wait_for(creature.started.wait(), timeout=30)
        assert rt._reconcile_tasks.get("g1")  # tracked per graph
        await rt.stop()
        assert rt._reconcile_tasks == {}  # fully drained, not just cancelled
