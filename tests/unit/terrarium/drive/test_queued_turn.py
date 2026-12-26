"""A Drive stopped while its turn waits: the turn is taken back, a resume gives a new one.

Runs the real engine with a creature that is busy with a chat, so that the
Drive's turn really waits in the creature's queue.
"""

import asyncio

import pytest

from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.terrarium.drive.config import (
    DriveRuntimeConfig,
    default_registrations,
)
from kohakuterrarium.terrarium.drive.models import ActorRef, DriveStatus
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.testing.llm import ScriptedLLM

from tests.unit.terrarium.drive._harness import FakeSink, build_manager, graph_request

USER = ActorRef("user", "alice")
WORKER = ActorRef("creature", "worker")
STOPS = [DriveStatus.PAUSED, DriveStatus.CANCELLED]


class _HeldLLM(ScriptedLLM):
    """Answers the chat only once released; every other turn at once."""

    def __init__(self):
        super().__init__(["CHAT", "DRIVE", "DRIVE", "DRIVE"])
        self.asked, self.release = asyncio.Event(), asyncio.Event()

    async def chat(self, messages, **kwargs):
        if not self.release.is_set():
            self.asked.set()
            await self.release.wait()
        async for chunk in super().chat(messages, **kwargs):
            yield chunk


async def _until(check):
    async with asyncio.timeout(10):
        while not await check():
            await asyncio.sleep(0.01)


@pytest.fixture
async def busy():
    """``(manager, drive, worker, llm, chat)`` with the Drive's turn queued."""
    async with Terrarium(
        drive_config=DriveRuntimeConfig(enabled=True),
        drive_registrations=default_registrations(),
    ) as engine:
        llm = _HeldLLM()
        worker = await engine.add_creature(
            AgentConfig(name="worker", system_prompt="x", tool_format="native"),
            creature_id="worker",
            io="none",
            llm=llm,
        )
        manager = engine.drives.manager_for(worker.graph_id)
        chat = asyncio.create_task(worker.agent.run("chat"))
        await asyncio.wait_for(llm.asked.wait(), 10)
        record = await manager.create_drive(
            graph_request(scope_id=worker.graph_id),
            actor=USER,
            graph_id=worker.graph_id,
            is_privileged=True,
        )

        async def queued():
            [sent] = await manager.list_deliveries(record.drive_id)
            return sent.state == "admitted"

        await _until(queued)
        yield manager, record, worker, llm, chat
        llm.release.set()
        await chat


async def _move(manager, record, status, actor):
    current = await manager.get_drive(record.drive_id)
    return await manager.transition(
        record.drive_id, status, expected_revision=current.revision, actor=actor
    )


async def _states(manager, record):
    return [d.state for d in await manager.list_deliveries(record.drive_id)]


@pytest.mark.parametrize("stop", STOPS)
async def test_a_stopped_drive_gives_no_turn(busy, stop):
    manager, record, worker, llm, chat = busy
    await _move(manager, record, stop, USER)
    assert not worker.agent.holds_event_type("drive_")
    assert await _states(manager, record) == ["superseded"]
    llm.release.set()
    await chat
    await manager.dispatcher.drain()
    await manager.dispatcher.dispatch_once()
    assert llm.call_count == 1
    assert (await manager.get_drive(record.drive_id)).status is stop


@pytest.mark.parametrize("stop", STOPS)
@pytest.mark.parametrize("who", [USER, WORKER])
async def test_a_resume_right_after_gives_one_turn(busy, stop, who):
    manager, record, _worker, llm, chat = busy
    for _ in range(2):
        await _move(manager, record, stop, USER)
        await _move(manager, record, DriveStatus.ACTIVE, who)
    llm.release.set()
    await chat

    async def answered():
        return "acknowledged" in await _states(manager, record)

    await _until(answered)
    await manager.dispatcher.dispatch_once()
    await manager.dispatcher.drain()
    states = await _states(manager, record)
    assert set(states[:-1]) == {"superseded"} and states[-1] == "acknowledged"
    assert llm.call_count == 2
    assert (await manager.get_drive(record.drive_id)).status is DriveStatus.ACTIVE


@pytest.mark.parametrize("by_user", [True, False])
async def test_only_a_stop_by_the_user_pauses_a_drive_that_waits(busy, by_user):
    # The faults: a stopped creature starts again by itself, and a drive stays paused
    # because KT ended.
    manager, record, worker, llm, chat = busy
    if by_user:
        worker.agent.interrupt()
    else:
        await worker.agent.stop()
    llm.release.set()
    await asyncio.gather(chat, return_exceptions=True)

    async def settled():
        return "admitted" not in await _states(manager, record)

    await _until(settled)
    await manager.dispatcher.dispatch_once()
    await manager.dispatcher.drain()
    assert llm.call_count == 0
    status = (await manager.get_drive(record.drive_id)).status
    assert status is (DriveStatus.PAUSED if by_user else DriveStatus.ACTIVE)


async def test_other_work_in_the_queue_stays(busy):
    manager, record, worker, llm, chat = busy
    other = asyncio.create_task(worker.agent.run("second question"))
    await asyncio.sleep(0)
    await _move(manager, record, DriveStatus.PAUSED, USER)
    llm.release.set()
    await chat
    assert (await asyncio.wait_for(other, 10)).status == "ok"
    assert "second question" in str(llm.call_log)


class _SlowSink(FakeSink):
    """Holds a delivery on its way, as a creature that has to start first does."""

    def __init__(self):
        super().__init__()
        self.arriving, self.go = asyncio.Event(), asyncio.Event()

    async def deliver(self, creature_id, event, *, delivery_id):
        self.waiting.add(delivery_id)
        self.arriving.set()
        await self.go.wait()
        if delivery_id not in self.waiting:
            self.stopped.add(creature_id)
        outcome = await super().deliver(creature_id, event, delivery_id=delivery_id)
        self.stopped.discard(creature_id)
        return outcome


async def test_a_turn_still_on_its_way_is_called_back():
    h = build_manager(sink=_SlowSink())
    record = await h.manager.create_drive(
        graph_request(), actor=USER, graph_id="g1", is_privileged=True
    )
    giving = asyncio.create_task(h.manager.dispatcher.dispatch_once())
    await h.sink.arriving.wait()
    await _move(h.manager, record, DriveStatus.PAUSED, USER)
    await _move(h.manager, record, DriveStatus.ACTIVE, USER)
    h.sink.go.set()
    await giving
    await h.manager.dispatcher.dispatch_once()
    await h.manager.dispatcher.drain()
    assert await _states(h.manager, record) == ["superseded", "acknowledged"]


async def test_a_turn_that_has_begun_goes_on():
    h = build_manager()
    h.sink.gate = asyncio.Event()
    record = await h.manager.create_drive(
        graph_request(), actor=USER, graph_id="g1", is_privileged=True
    )
    await h.manager.dispatcher.dispatch_once()
    await _move(h.manager, record, DriveStatus.PAUSED, USER)
    assert await _states(h.manager, record) == ["admitted"]
    h.sink.gate.set()
    await h.manager.dispatcher.drain()
    assert await _states(h.manager, record) == ["acknowledged"]
