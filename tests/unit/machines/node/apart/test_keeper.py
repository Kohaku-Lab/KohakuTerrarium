"""Unit tests for ``machines/node/apart/keeper.py``; the process itself is a stand-in."""

import asyncio
from pathlib import Path

import pytest

from kohakuterrarium.hosting.node_stopped import NodeStoppedError
from kohakuterrarium.machines.node.apart import keeper as keeper_mod
from kohakuterrarium.machines.node.apart.keeper import NodeKeeper
from kohakuterrarium.machines.node.apart.order import (
    AFTER_CRASH,
    AGAIN,
    FRESH,
    NodeOrder,
)
from kohakuterrarium.testing.clock import FakeClock
from tests.helpers.waiting import wait_until

pytestmark = [pytest.mark.asyncio, pytest.mark.timeout(30)]


class _Laboratory:
    """The side of the host: whether the process is connected, and its silence."""

    def __init__(self):
        self.joined = asyncio.Event()
        self.silence = 0.0

    @property
    def has_own_node(self):
        return self.joined.is_set()

    async def own_node_joined(self):
        await self.joined.wait()

    def silence_of_own_node(self):
        return self.silence


class _World:
    """Starts processes that connect at once and end when a test says so."""

    def __init__(self, monkeypatch):
        self.laboratory = _Laboratory()
        self.started: list[NodeOrder] = []
        self.current = None
        self.at_work: set[str] = set()
        # The boot ids of the processes that did not end in order.
        self.broke_off: list[str] = []
        self.fails = self.no_order = False
        # Set while a process takes as long to end as a test wants.
        self.slow: asyncio.Event | None = None
        self.log: list[str] = []
        self.clock = FakeClock(1_000_000)
        monkeypatch.setattr(keeper_mod, "NodeProcess", self._start)
        self.keeper = NodeKeeper(
            self.laboratory,
            self._order,
            at_work=self._work_of,
            clock=self.clock,
        )
        self.seen = []
        self.keeper.on_change.append(lambda status: self.seen.append(status.state))

    def _work_of(self, boot_id):
        self.broke_off.append(boot_id)
        return set(self.at_work)

    async def _order(self, why, left_out):
        if self.no_order:
            raise RuntimeError("no place to connect to")
        boot = f"boot-{len(self.started) + 1}"
        return NodeOrder("folder", why=why, left_out=left_out, boot_id=boot)

    def _start(self, order):
        if self.fails:
            raise OSError("no such program")
        self.started.append(order)
        self.current = _Process(len(self.started), self)
        self.log.append(f"start {self.current.pid}")
        self.laboratory.joined.set()
        return self.current

    async def crash(self, *at_work):
        """End the process now, and wait for what the keeper does about it."""
        self.at_work = set(at_work)
        n, before = len(self.started), self.keeper.status.crashes
        self.current.end(1)
        await wait_until(lambda: self.keeper.status.crashes > before)
        if self.keeper.status.state != "stopped":
            await wait_until(lambda: len(self.started) > n)
            await asyncio.wait_for(self.keeper.ready(), 30)
            await wait_until(lambda: self.keeper.status.state == "ready")

    async def pass_time(self, seconds):
        await self.clock.advance(seconds, lambda: asyncio.sleep(0.02))


class _Process:
    def __init__(self, pid, world):
        self.pid = pid
        self.log_path = Path(f"{pid}.log")
        self._world = world
        self.ended = asyncio.get_running_loop().create_future()

    def end(self, code):
        if not self.ended.done():
            self._world.laboratory.joined.clear()
            self._world.log.append(f"end {self.pid}")
            self.ended.set_result(code)

    async def stop(self, _patience):
        if self._world.slow is not None:
            await self._world.slow.wait()
        self.end(0)
        return 0


async def test_a_process_that_ends_starts_again_until_it_ends_too_often(monkeypatch):
    world = _World(monkeypatch)
    keeper = world.keeper
    keeper.start()
    keeper.start()
    await asyncio.wait_for(keeper.ready(), 30)
    await wait_until(lambda: keeper.status.state == "ready")
    assert world.seen == ["starting", "starting", "ready"]

    await world.crash()
    await world.crash()
    assert [order.why for order in world.started] == [FRESH, AFTER_CRASH, AFTER_CRASH]
    await world.crash()
    assert (keeper.status.state, keeper.status.exit_code) == ("stopped", 1)
    with pytest.raises(NodeStoppedError):
        await keeper.ready()
    # A second start of a running one does nothing, of a stopped one it starts it.
    keeper.start()
    await asyncio.wait_for(keeper.ready(), 30)
    assert len(world.started) == 4 and world.started[-1].why == AFTER_CRASH
    assert keeper.status.crashes == 0
    await keeper.stop()


async def test_a_stopped_process_is_tried_again_later_and_later(monkeypatch):
    world = _World(monkeypatch)
    keeper = world.keeper

    async def tried_after(seconds):
        """It waits exactly so long, and brings no turn that was cut off."""
        assert keeper.status.state == "stopped"
        assert keeper.status.next_try == world.clock.now() + seconds
        n = len(world.started)
        await world.pass_time(seconds - 1)
        assert len(world.started) == n
        await world.pass_time(1)
        await asyncio.wait_for(keeper.ready(), 30)
        await wait_until(lambda: keeper.status.state == "ready")
        assert len(world.started) == n + 1 and keeper.status.next_try is None
        assert world.started[-1].why == AFTER_CRASH

    keeper.start()
    await asyncio.wait_for(keeper.ready(), 30)
    for _ in range(3):
        await world.crash()
    await tried_after(600)
    for _ in range(2):
        await world.pass_time(599)
        await world.crash()
        await tried_after(3600)
    # One that lived for ten minutes has its three chances again.
    await world.pass_time(600)
    await world.crash()
    await world.crash()
    assert keeper.status.state == "ready"
    await world.crash()
    # So has one that somebody starts before its time.
    assert keeper.status.next_try == world.clock.now() + 600
    keeper.start()
    await asyncio.wait_for(keeper.ready(), 30)
    await wait_until(lambda: keeper.status.state == "ready")
    assert keeper.status.next_try is None and world.clock.waiters == 0
    await world.crash()
    assert keeper.status.state == "ready"
    for _ in range(2):
        await world.crash()
    assert keeper.status.state == "stopped"
    n = len(world.started)
    await keeper.stop()
    await world.pass_time(7200)
    assert len(world.started) == n


async def test_the_session_at_work_each_time_is_left_out_and_the_rest_go_on(
    monkeypatch,
):
    world = _World(monkeypatch)
    world.keeper.start()
    await asyncio.wait_for(world.keeper.ready(), 30)
    await world.crash("a", "b")
    await world.crash("a")
    await world.crash("a", "b")
    # Not the third crash in a row for "b".
    assert [order.left_out for order in world.started] == [(), (), (), ("a",)]
    assert world.keeper.status.state == "ready"
    assert world.keeper.status.left_out == ("a",)
    # Opened again it has its three chances, and the node has its own.
    await world.crash("a")
    await world.crash("a")
    assert world.started[-1].left_out == ()
    await world.crash("a")
    assert world.started[-1].left_out == ("a",)
    assert world.keeper.status.state == "ready"
    await world.keeper.stop()


async def test_a_restart_in_order_is_no_crash(monkeypatch):
    world = _World(monkeypatch)
    world.keeper.start()
    await asyncio.wait_for(world.keeper.ready(), 30)
    for _ in range(4):
        await world.keeper.restart()
        await asyncio.wait_for(world.keeper.ready(), 30)
    assert {order.why for order in world.started[1:]} == {AGAIN}
    assert world.keeper.status.crashes == 0
    await world.keeper.stop()


async def test_a_process_that_sleeps_starts_for_who_needs_it(monkeypatch):
    world = _World(monkeypatch)
    keeper = world.keeper
    # The first one, too, starts for who needs it.
    assert keeper.status.state == "asleep" and not await keeper.sleep()
    await asyncio.wait_for(keeper.ready(), 30)
    await wait_until(lambda: keeper.status.state == "ready")
    world.slow = asyncio.Event()
    sleeping = asyncio.create_task(keeper.sleep())
    await wait_until(lambda: keeper.status.state == "asleep")
    # Two who come while it still ends wait for the next one.
    asks = [asyncio.create_task(keeper.ready()) for _ in range(2)]
    await asyncio.sleep(0.1)
    assert world.log == ["start 1"] and not any(one.done() for one in asks)
    world.slow.set()
    assert await asyncio.wait_for(sleeping, 30)
    await asyncio.wait_for(asyncio.gather(*asks), 30)
    assert world.log == ["start 1", "end 1", "start 2"]
    await wait_until(lambda: keeper.status.state == "ready")

    assert await keeper.sleep()
    await asyncio.sleep(0.1)
    assert (keeper.status.state, keeper.status.pid) == ("asleep", None)
    assert keeper.status.crashes == 0 and world.log[3:] == ["end 2"]
    keeper.wake()
    keeper.wake()
    await wait_until(lambda: keeper.status.state == "ready")
    keeper.wake()
    assert [order.why for order in world.started] == [FRESH, AGAIN, AGAIN]
    # A crash after it counts as one.
    await world.crash()
    assert world.started[-1].why == AFTER_CRASH

    assert await keeper.sleep()
    await keeper.stop()
    keeper.wake()
    with pytest.raises(NodeStoppedError):
        await keeper.ready()
    assert len(world.started) == 4


async def _closing(monkeypatch):
    """A world whose process is ready, and takes its time to end."""
    world = _World(monkeypatch)
    world.keeper.start()
    await wait_until(lambda: world.keeper.status.state == "ready")
    world.slow = asyncio.Event()
    return world


async def test_a_restart_that_is_asked_for_twice_is_one(monkeypatch):
    world = await _closing(monkeypatch)
    keeper = world.keeper
    first = asyncio.create_task(keeper.restart())
    await asyncio.sleep(0.01)
    # A second page, somebody who starts it, and a request that needs the node.
    second = asyncio.create_task(keeper.restart())
    keeper.start()
    asks = asyncio.create_task(keeper.ready())
    await asyncio.sleep(0.1)
    assert world.log == ["start 1"] and not asks.done()
    # The page that asked first is closed.
    first.cancel()
    world.slow.set()
    await asyncio.wait_for(second, 30)
    await asyncio.wait_for(asks, 30)
    await wait_until(lambda: keeper.status.state == "ready")
    await asyncio.sleep(0.05)
    assert world.log == ["start 1", "end 1", "start 2"]
    assert keeper.status.pid == world.current.pid == 2
    # The one keeper there is still starts it again.
    await world.crash()
    assert world.log[3:] == ["end 2", "start 3"]
    await keeper.stop()
    assert world.log[5:] == ["end 3"]


async def test_nothing_starts_after_the_end(monkeypatch):
    world = await _closing(monkeypatch)
    keeper = world.keeper
    restart = asyncio.create_task(keeper.restart())
    await asyncio.sleep(0.01)
    asks = asyncio.create_task(keeper.ready())
    stops = [asyncio.create_task(keeper.stop()) for _ in range(2)]
    await asyncio.sleep(0.01)
    assert not any(stop.done() for stop in stops)
    world.slow.set()
    await asyncio.wait_for(asyncio.gather(restart, *stops), 30)
    with pytest.raises(NodeStoppedError):
        await asyncio.wait_for(asks, 30)
    keeper.start()
    await keeper.restart()
    await asyncio.sleep(0.05)
    assert world.log == ["start 1", "end 1"]


async def test_a_restart_of_a_stopped_one_goes_on_with_no_turn(monkeypatch):
    world = _World(monkeypatch)
    world.keeper.start()
    await asyncio.wait_for(world.keeper.ready(), 30)
    for _ in range(3):
        await world.crash()
    assert world.keeper.status.state == "stopped"
    await world.keeper.restart()
    await asyncio.wait_for(world.keeper.ready(), 30)
    assert world.started[-1].why == AFTER_CRASH
    # It has its three chances again.
    await world.crash()
    assert world.keeper.status.state == "ready" and world.keeper.status.crashes == 1
    await world.keeper.stop()


async def test_a_silent_process_is_busy_and_not_gone(monkeypatch):
    world = _World(monkeypatch)
    world.keeper.start()
    await wait_until(lambda: world.keeper.status.state == "ready")
    world.laboratory.silence = 8.0
    status = world.keeper.status
    assert status.state == "busy" and status.since < world.keeper._status.since + 1
    await asyncio.wait_for(world.keeper.ready(), 30)
    world.laboratory.silence = 0.0
    assert world.keeper.status.state == "ready"
    await world.keeper.stop()


@pytest.mark.parametrize("trouble", ["fails", "no_order"])
async def test_a_process_that_cannot_be_started_holds_nobody_up(monkeypatch, trouble):
    world = _World(monkeypatch)
    setattr(world, trouble, True)
    world.keeper.start()
    with pytest.raises(NodeStoppedError):
        await asyncio.wait_for(world.keeper.ready(), 30)
    setattr(world, trouble, False)
    await world.pass_time(600)
    await asyncio.wait_for(world.keeper.ready(), 30)
    assert world.started[0].why == FRESH
    await world.keeper.stop()


async def test_the_order_reaches_the_process_as_it_was():
    order = NodeOrder("s", port=5, token="t", why=AGAIN, left_out=("x",))
    assert NodeOrder.from_line(order.to_line()) == order


async def test_a_process_that_hangs_is_restarted_only_when_asked(monkeypatch):
    """Its turn does not begin again by itself: the same step would hold it up again."""
    monkeypatch.setenv("KT_LOOP_END_SECONDS", "60")
    world = _World(monkeypatch)
    keeper = world.keeper
    keeper.start()
    await asyncio.wait_for(keeper.ready(), 30)
    await wait_until(lambda: keeper.status.state == "ready")
    world.laboratory.silence = 30
    assert (keeper.status.state, keeper.status.hangs) == ("busy", False)
    world.laboratory.silence = 75
    assert (keeper.status.state, keeper.status.hangs) == ("busy", True)
    assert len(world.started) == 1
    restart = asyncio.create_task(keeper.restart())
    await wait_until(lambda: len(world.started) == 2)
    world.laboratory.silence = 0
    await restart
    await wait_until(lambda: keeper.status.state == "ready")
    assert not keeper.status.hangs and world.started[-1].why == AFTER_CRASH
    # What it cut off is told as the end of this process, that of a restart in order not.
    await keeper.restart()
    await wait_until(lambda: len(world.started) == 3)
    assert world.broke_off == ["boot-1"]
    await keeper.stop()
