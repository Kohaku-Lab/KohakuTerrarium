"""Unit tests for ``laboratory/node/apart/keeper.py``; the process itself is a stand-in."""

import asyncio

import pytest

from kohakuterrarium.laboratory.node.apart import keeper as keeper_mod
from kohakuterrarium.laboratory.node.apart.keeper import NodeKeeper, NodeStoppedError
from kohakuterrarium.laboratory.node.apart.order import (
    AFTER_CRASH,
    AGAIN,
    FRESH,
    NodeOrder,
)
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
        self.fails = False
        monkeypatch.setattr(keeper_mod, "NodeProcess", self._start)
        self.keeper = NodeKeeper(
            self.laboratory, self._order, at_work=lambda _boot: set(self.at_work)
        )
        self.seen = []
        self.keeper.on_change.append(lambda status: self.seen.append(status.state))

    def _order(self, why, left_out):
        return NodeOrder("folder", why=why, left_out=left_out)

    def _start(self, order):
        if self.fails:
            raise OSError("no such program")
        self.started.append(order)
        self.current = _Process(len(self.started), self.laboratory)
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
            await asyncio.wait_for(self.keeper.ready(), 5)
            await wait_until(lambda: self.keeper.status.state == "ready")


class _Process:
    def __init__(self, pid, laboratory):
        self.pid = pid
        self._laboratory = laboratory
        self.ended = asyncio.get_running_loop().create_future()

    def end(self, code):
        self._laboratory.joined.clear()
        if not self.ended.done():
            self.ended.set_result(code)

    async def stop(self, _patience):
        self.end(0)
        return 0


async def test_a_process_that_ends_starts_again_until_it_ends_too_often(monkeypatch):
    world = _World(monkeypatch)
    keeper = world.keeper
    keeper.start()
    keeper.start()
    await asyncio.wait_for(keeper.ready(), 5)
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
    await asyncio.wait_for(keeper.ready(), 5)
    assert len(world.started) == 4 and world.started[-1].why == AFTER_CRASH
    assert keeper.status.crashes == 0
    await keeper.stop()


async def test_the_session_at_work_each_time_is_left_out_and_the_rest_go_on(
    monkeypatch,
):
    world = _World(monkeypatch)
    world.keeper.start()
    await asyncio.wait_for(world.keeper.ready(), 5)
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
    await asyncio.wait_for(world.keeper.ready(), 5)
    for _ in range(4):
        await world.keeper.restart()
        await asyncio.wait_for(world.keeper.ready(), 5)
    assert {order.why for order in world.started[1:]} == {AGAIN}
    assert world.keeper.status.crashes == 0
    await world.keeper.stop()


async def test_a_silent_process_is_busy_and_not_gone(monkeypatch):
    world = _World(monkeypatch)
    world.keeper.start()
    await wait_until(lambda: world.keeper.status.state == "ready")
    world.laboratory.silence = 8.0
    status = world.keeper.status
    assert status.state == "busy" and status.since < world.keeper._status.since + 1
    await asyncio.wait_for(world.keeper.ready(), 5)
    world.laboratory.silence = 0.0
    assert world.keeper.status.state == "ready"
    await world.keeper.stop()


async def test_a_process_that_cannot_be_started_holds_nobody_up(monkeypatch):
    world = _World(monkeypatch)
    world.fails = True
    world.keeper.start()
    with pytest.raises(NodeStoppedError):
        await asyncio.wait_for(world.keeper.ready(), 5)
    world.fails = False
    world.keeper.start()
    await asyncio.wait_for(world.keeper.ready(), 5)
    await world.keeper.stop()


async def test_the_order_reaches_the_process_as_it_was():
    order = NodeOrder("s", port=5, token="t", why=AGAIN, left_out=("x",))
    assert NodeOrder.from_line(order.to_line()) == order
