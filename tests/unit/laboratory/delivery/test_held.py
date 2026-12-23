"""Messages wait for a target that is away, in order, and are given up after a while."""

import asyncio

import pytest

from kohakuterrarium.laboratory.adapters.delivery.held import Delivery, HeldMessages
from kohakuterrarium.laboratory.adapters.delivery.seen import SeenMessages
from tests.helpers.waiting import wait_until


class Target:
    """Takes messages while it is there."""

    def __init__(self) -> None:
        self.there = True
        self.got: list = []
        self.given_up: list = []
        self.refuses: set = set()

    async def deliver(self, _target, message):
        await asyncio.sleep(0)
        if not self.there:
            return Delivery.HELD
        if message in self.refuses:
            return Delivery.LOST
        self.got.append(message)
        return Delivery.ARRIVED

    def give_up(self, target, message):
        self.given_up.append((target, message))


async def test_messages_wait_and_arrive_in_order():
    target = Target()
    held = HeldMessages(target.deliver, target.give_up, retry_seconds=0.02)
    assert await held.send("t", 0) is Delivery.ARRIVED
    target.there = False
    both = await asyncio.gather(held.send("t", 1), held.send("t", 2))
    assert both == [Delivery.HELD, Delivery.HELD]
    assert await held.send("t", 3) is Delivery.HELD
    target.there = True
    target.refuses = {2}
    await wait_until(lambda: target.got == [0, 1, 3])
    # Its sender was told that it waits, so it is told of the end too.
    assert target.given_up == [("t", 2)]
    assert await held.send("t", 2) is Delivery.LOST
    assert target.given_up == [("t", 2)]
    assert not held._pumps and not held._queues


async def test_a_message_is_given_up_after_the_time_it_may_wait():
    target = Target()
    target.there = False
    held = HeldMessages(
        target.deliver, target.give_up, hold_seconds=0.2, retry_seconds=0.02
    )
    assert await held.send("t", "old") is Delivery.HELD
    await asyncio.sleep(0.12)
    assert await held.send("t", "new") is Delivery.HELD
    await wait_until(lambda: target.given_up == [("t", "old")])
    target.there = True
    await wait_until(lambda: target.got == ["new"])


async def test_one_absent_target_holds_up_no_other():
    away, there = Target(), Target()
    away.there = False
    targets = {"away": away, "there": there}
    held = HeldMessages(
        lambda name, message: targets[name].deliver(name, message),
        lambda name, message: targets[name].give_up(name, message),
        retry_seconds=30,
    )
    assert await held.send("away", 1) is Delivery.HELD
    assert await held.send("there", 1) is Delivery.ARRIVED
    held.close()


async def test_a_message_counts_as_seen_only_when_it_was_taken_in():
    seen = SeenMessages(remembered=2)
    with pytest.raises(RuntimeError), seen.taking("a"):
        raise RuntimeError("not taken in")
    assert "a" not in seen
    for key in "abc":
        with seen.taking(key):
            assert key in seen
    assert [key in seen for key in "abc"] == [False, True, True]
