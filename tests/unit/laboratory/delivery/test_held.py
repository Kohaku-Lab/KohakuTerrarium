"""Messages wait for a target that is away, in order, also over the end of a process."""

import asyncio

import pytest

from kohakuterrarium.laboratory.delivery.held import Delivery, HeldMessages
from kohakuterrarium.laboratory.delivery.seen import SeenMessages
from kohakuterrarium.laboratory.delivery.shelf import MessageShelf
from tests.helpers.waiting import wait_until


class Target:
    """Takes messages while it is there."""

    def __init__(self) -> None:
        self.there = True
        self.got: list = []
        self.given_up: list = []
        self.refuses: set = set()
        self.asked: list = []
        self.sender_there = True

    async def deliver(self, _target, message):
        await asyncio.sleep(0)
        self.asked.append(message)
        if not self.there:
            return Delivery.HELD
        if message in self.refuses:
            return Delivery.LOST
        self.got.append(message)
        return Delivery.ARRIVED

    async def give_up(self, target, message):
        self.given_up.append((target, message))
        return self.sender_there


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


async def test_a_target_renamed_twice_while_a_message_is_on_its_way_gets_it():
    """Fault: it went to the name in between, which nobody has any more."""
    answers, tried = asyncio.Event(), []

    async def deliver(name, _message):
        tried.append(name)
        await answers.wait()
        return Delivery.ARRIVED if name == "hall" else Delivery.HELD

    held = HeldMessages(deliver, Target().give_up, retry_seconds=0.02)
    sent = held.put("talk", "hello")
    await wait_until(lambda: tried)
    for old, new in (("talk", "plans"), ("plans", "hall")):
        held.rename(lambda name, old=old, new=new: new if name == old else name)
    answers.set()
    assert await sent is Delivery.ARRIVED
    assert tried == ["talk", "hall"]


def _line(tmp_path, target):
    """What a process has: its messages, on the shelf that the next one opens."""
    held = HeldMessages(
        target.deliver,
        target.give_up,
        pack=lambda name, message: {"to": name, "text": message},
        unpack=lambda data, _number: (data["to"], data["text"]),
        retry_seconds=0.02,
    )
    shelf = MessageShelf(tmp_path / "waiting.db")
    held.keep_on(shelf.line("test"))
    return held, shelf


async def test_what_waits_goes_on_in_the_next_process(tmp_path):
    target = Target()
    held, shelf = _line(tmp_path, target)
    assert await held.send("t", 0) is Delivery.ARRIVED
    target.there = False
    for message in (1, 2, 3, 4):
        assert await held.send("t", message) is Delivery.HELD
    await wait_until(lambda: held.withdraw("t", 2))
    held.close()
    shelf.close()
    await asyncio.sleep(0)

    target.there, target.refuses = True, {3}
    held, shelf = _line(tmp_path, target)
    assert held.everything() == [("t", 1), ("t", 3), ("t", 4)]
    await wait_until(lambda: target.got == [0, 1, 4])
    # Its sender knew that it waits, so it is told of the end in this process.
    assert target.given_up == [("t", 3)]
    await wait_until(lambda: shelf.line("test").everything() == [])
    shelf.close()


async def test_a_sender_that_cannot_be_told_yet_is_told_later(tmp_path):
    target = Target()
    target.there, target.sender_there = False, False
    held, shelf = _line(tmp_path, target)
    assert await held.send("t", "lost") is Delivery.HELD
    target.there, target.refuses = True, {"lost"}
    await wait_until(lambda: len(target.given_up) > 2)
    # It is not sent again meanwhile, and stays on disk.
    asked = len(target.asked)
    await wait_until(lambda: len(target.given_up) > 4)
    assert len(target.asked) == asked
    assert len(shelf.line("test").everything()) == 1
    target.sender_there = True
    await wait_until(lambda: not held.has_waiting("t"))
    assert shelf.line("test").everything() == []
    shelf.close()


async def test_a_message_that_another_process_sent_is_not_sent_again(tmp_path):
    first, second = Target(), Target()
    first.there = second.there = False
    held, shelf = _line(tmp_path, first)
    assert await held.send("t", "once") is Delivery.HELD
    other, other_shelf = _line(tmp_path, second)
    assert other.waiting("t") == ["once"]
    # Read again, it is there once, with what was put there meanwhile behind it.
    assert await held.send("t", "later") is Delivery.HELD
    other.keep_on(other_shelf.line("test"))
    assert other.waiting("t") == ["once", "later"]
    first.there = True
    await wait_until(lambda: not held.has_waiting("t"))
    assert first.got == ["once", "later"]
    second.there = True
    await wait_until(lambda: not other.has_waiting("t"))
    assert second.got == [] and second.given_up == []
    shelf.close()
    other_shelf.close()


async def test_a_message_can_be_taken_back_while_it_waits():
    target = Target()
    target.there = False
    held = HeldMessages(target.deliver, target.give_up, retry_seconds=0.02)
    for message in ("one", "two", "three"):
        assert await held.send("t", message) is Delivery.HELD
    assert held.waiting("t") == ["one", "two", "three"]
    assert held.targets() == ["t"]
    await asyncio.sleep(0.01)
    assert held.withdraw("t", "two")
    assert not held.withdraw("t", "two")
    target.there = True
    await wait_until(lambda: target.got == ["one", "three"])
    assert target.given_up == [] and held.waiting("t") == []
    assert not held.withdraw("t", "one")


async def test_a_message_on_its_way_is_not_taken_back():
    arrived, trying = asyncio.Event(), asyncio.Event()

    async def deliver(_target, _message):
        trying.set()
        await arrived.wait()
        return Delivery.ARRIVED

    held = HeldMessages(deliver, Target().give_up)
    first, second = held.put("t", 1), held.put("t", 2)
    await trying.wait()
    assert not held.withdraw("t", 1)
    assert held.withdraw("t", 2)
    arrived.set()
    assert await asyncio.gather(first, second) == [
        Delivery.ARRIVED,
        Delivery.WITHDRAWN,
    ]


@pytest.mark.parametrize(
    "also_later, first_ends, arrive",
    [(True, Delivery.WITHDRAWN, [2]), (False, Delivery.HELD, [1, 2])],
)
async def test_a_message_taken_back_on_its_way_that_did_not_arrive(
    also_later, first_ends, arrive
):
    """Faults: an answer that was taken back while the machine was silent still arrived;
    a typed input was lost although its sender was told that it is on its way."""
    ends, trying, target = asyncio.Event(), asyncio.Event(), Target()

    async def deliver(name, message):
        trying.set()
        await ends.wait()
        return await target.deliver(name, message)

    target.there = False
    held = HeldMessages(deliver, target.give_up, retry_seconds=0.02)
    first, second = held.put("t", 1), held.put("t", 2)
    await trying.wait()
    assert not held.withdraw("t", 1, also_later=also_later)
    ends.set()
    assert await asyncio.gather(first, second) == [first_ends, Delivery.HELD]
    target.there = True
    await wait_until(lambda: not held.has_waiting("t"))
    assert target.got == arrive and target.given_up == []


async def test_a_lost_message_is_told_once_while_those_behind_it_move_on():
    """Fault: a move while the sender is told took the messages out from under it."""
    old, new = Target(), Target()
    old.refuses, old.sender_there = {1}, False
    telling, told = asyncio.Event(), asyncio.Event()

    async def give_up(name, message):
        if not old.sender_there:
            return await old.give_up(name, message)
        telling.set()
        await told.wait()
        return await new.give_up(name, message)

    held = HeldMessages(
        lambda name, message: (new if name == "new" else old).deliver(name, message),
        give_up,
        retry_seconds=0.02,
    )
    old.there = False
    both = await asyncio.gather(held.send("old", 1), held.send("old", 2))
    assert both == [Delivery.HELD, Delivery.HELD]
    old.there = True
    # Its sender is away at first; the second time it is there and takes a while.
    await wait_until(lambda: old.given_up)
    old.sender_there = True
    await asyncio.wait_for(telling.wait(), 30)
    held.move("old", "new")
    assert not held.withdraw("old", 1)
    told.set()
    await wait_until(lambda: new.got == [2])
    await wait_until(lambda: not held.targets())
    assert new.given_up == [("old", 1)]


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


async def test_a_waiting_message_is_tried_at_once_when_its_target_may_be_back():
    target = Target()
    target.there = False
    held = HeldMessages(target.deliver, target.give_up, retry_seconds=30)
    assert await held.send("t", 1) is Delivery.HELD
    held.try_now()
    await asyncio.sleep(0.05)
    assert held.has_waiting("t")
    target.there = True
    held.try_now()
    await wait_until(lambda: not held.has_waiting("t"))


async def test_a_message_counts_as_seen_only_when_it_was_taken_in():
    seen = SeenMessages(remembered=2)
    with pytest.raises(RuntimeError), seen.taking("a"):
        raise RuntimeError("not taken in")
    assert "a" not in seen
    for key in "abc":
        with seen.taking(key):
            assert key in seen
    assert [key in seen for key in "abc"] == [False, True, True]
