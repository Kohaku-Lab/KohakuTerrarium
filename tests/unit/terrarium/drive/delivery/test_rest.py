"""The running dispatcher: nothing is read while nothing is due, and what is due fires."""

import asyncio
from datetime import datetime, timedelta

import pytest

from kohakuterrarium.terrarium.drive.goal import (
    GoalDriveRegistration,
    build_goal_spec,
)
from kohakuterrarium.terrarium.drive.models import DriveStatus
from kohakuterrarium.terrarium.drive.registration.registration import (
    GenericDriveRegistration,
    Readiness,
)
from kohakuterrarium.terrarium.drive.requests import DrivePatch
from kohakuterrarium.terrarium.drive.sink import SettlementStatus
from kohakuterrarium.terrarium.drive.store.store import SqliteDriveRepository

from tests.unit.terrarium.drive._harness import (
    WORKER,
    Clock,
    FakeSink,
    build_manager,
    creature_request,
    ids,
    make_config,
    make_snapshot,
)

STEP = 0.02


class _Sink(FakeSink):
    def takes_deliveries(self, creature_id) -> bool:
        return creature_id not in self.stopped


class _Running:
    """A started manager with short steps, and how often its storage is used."""

    def __init__(self, **options):
        options.setdefault("sink", _Sink())
        self.h = build_manager(scan_interval=STEP, **options)
        self.uses = 0
        new = self.h.repo._new_transaction

        def counted():
            self.uses += 1
            return new()

        self.h.repo._new_transaction = counted

    def next_turn(self) -> datetime | None:
        """When the worker is known to get its next turn."""
        return self.h.manager.dispatcher.rest.expected("worker")

    async def __aenter__(self):
        await self.h.manager.start()
        return self

    async def __aexit__(self, *exc):
        await self.h.manager.stop()

    async def create(self, **over):
        status = over.pop("status", DriveStatus.ACTIVE)
        return await self.h.manager.create_drive(
            creature_request(**over),
            actor=WORKER,
            graph_id="g1",
            initial_status=status,
        )

    async def quiet(self) -> bool:
        """Whether the storage is left alone, once what happened has been looked at."""
        await asyncio.sleep(STEP * 8)
        before = self.uses
        await asyncio.sleep(STEP * 8)
        return self.uses == before

    async def delivered(self, count: int) -> bool:
        for _ in range(1000):
            if len(self.h.sink.delivered) >= count:
                break
            await asyncio.sleep(STEP / 4)
        return len(self.h.sink.delivered) == count


async def test_a_session_without_drives_has_no_timer():
    async with _Running() as run:
        assert await run.quiet()
        assert run.h.manager.dispatcher.rest._step() is None


async def test_a_finished_a_paused_and_a_running_drive_cost_nothing():
    sink = _Sink()
    sink.gate = asyncio.Event()
    async with _Running(sink=sink) as run:
        await run.create(status=DriveStatus.PAUSED)
        await run.create()
        assert await run.delivered(1)
        assert await run.quiet()
        sink.gate.set()
        assert await run.quiet()
        assert await run.delivered(1)


@pytest.mark.parametrize("status", [DriveStatus.ACTIVE, DriveStatus.WAITING])
async def test_a_later_drive_fires_when_the_clock_shows_its_time(status):
    async with _Running() as run:
        clock = run.h.clock
        await run.create(status=status, not_before=clock() + timedelta(hours=2))
        assert await run.quiet()
        # The clock is set back, then the computer sleeps past the time.
        clock.advance(-3600)
        assert await run.quiet()
        assert run.h.sink.delivered == []
        clock.advance(4 * 3600)
        assert await run.delivered(1)


async def test_a_drive_that_is_moved_forward_fires_at_its_new_time():
    async with _Running() as run:
        clock = run.h.clock
        drive = await run.create(not_before=clock() + timedelta(days=1))
        assert await run.quiet()
        await run.h.manager.update_drive(
            drive.drive_id,
            DrivePatch(not_before=clock() + timedelta(minutes=1)),
            expected_revision=drive.revision,
            actor=WORKER,
        )
        assert await run.quiet()
        clock.advance(61)
        assert await run.delivered(1)


async def test_a_write_through_another_repository_and_thread_is_seen(tmp_path):
    clock, path = Clock(), tmp_path / "d.sqlite"
    repo = SqliteDriveRepository(path, clock=clock, id_factory=ids("r"))
    try:
        async with _Running(repo=repo, clock=clock) as run:
            drive = await run.create(status=DriveStatus.PAUSED)
            assert await run.quiet()

            async def resume():
                other = SqliteDriveRepository(str(path), clock=clock)
                try:
                    await other.transition_drive(
                        drive.drive_id,
                        DriveStatus.ACTIVE,
                        expected_revision=drive.revision,
                        actor=WORKER,
                    )
                finally:
                    other.close_blocking()

            await asyncio.to_thread(asyncio.run, resume())
            assert await run.delivered(1)
    finally:
        repo.close_blocking()


async def test_a_time_that_passed_while_the_session_was_closed_fires_at_the_start():
    async with _Running() as first:
        await first.create(not_before=first.h.clock() + timedelta(hours=1))
    first.h.clock.advance(7200)
    async with _Running(repo=first.h.repo, clock=first.h.clock) as again:
        assert await again.delivered(1)


async def test_a_paused_creature_costs_nothing_and_gets_its_drive_afterwards():
    async with _Running() as run:
        run.h.sink.stopped.add("worker")
        await run.create()
        assert await run.quiet()
        tried = len(run.h.sink.delivered)
        run.h.sink.stopped.clear()
        assert await run.delivered(tried + 1)


async def test_a_failed_turn_is_tried_again_when_its_wait_is_over():
    async with _Running(sink=_Sink(default=SettlementStatus.ERROR)) as run:
        await run.create()
        assert await run.delivered(1)
        assert await run.quiet()
        assert run.next_turn() > run.h.clock()
        run.h.clock.advance(3600)
        assert await run.delivered(2)


async def test_a_goal_continues_after_its_cooldown_and_a_spent_one_costs_nothing():
    config = make_config(readiness_cooldown_s=60)
    snapshot = make_snapshot(GoalDriveRegistration())
    async with _Running(config=config, snapshot=snapshot) as run:
        spec = build_goal_spec(
            "go", autonomy="continue_when_ready", budgets={"max_turns": 2}
        )
        await run.create(kind="goal", spec=spec)
        assert await run.delivered(1)
        assert await run.quiet()
        assert run.next_turn() == run.h.clock() + timedelta(seconds=60)
        run.h.clock.advance(61)
        assert await run.delivered(2)
        run.h.clock.advance(61)
        assert await run.quiet()
        assert run.next_turn() is None
        assert await run.delivered(2)


class _Outside(GenericDriveRegistration):
    """Ready when something outside KT says so."""

    def __init__(self, next_check_at: datetime | None = None):
        super().__init__()
        self.open, self.asked, self.next_check_at = False, 0, next_check_at

    def readiness(self, drive, dependencies, now):
        self.asked += 1
        return Readiness(ready=self.open, next_check_at=self.next_check_at)


async def test_a_registration_that_reads_something_else_is_asked_again():
    outside = _Outside()
    async with _Running(snapshot=make_snapshot(outside)) as run:
        await run.create()
        assert not await run.quiet()
        outside.open = True
        assert await run.delivered(1)


async def test_a_registration_that_names_a_time_is_left_alone_until_then():
    clock = Clock()
    outside = _Outside(clock() + timedelta(hours=1))
    async with _Running(snapshot=make_snapshot(outside), clock=clock) as run:
        await run.create()
        assert await run.quiet()
        outside.open = True
        assert await run.quiet()
        clock.advance(3601)
        assert await run.delivered(1)


async def test_a_storage_that_does_not_tell_of_writes_is_read_again_and_again():
    run = _Running()
    run.h.repo.watch_changes = None
    async with run:
        assert not await run.quiet()
