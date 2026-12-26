"""What a late machine said last: who reads it, and what is asked after it."""

import asyncio
from functools import partial

import pytest

from kohakuterrarium.terrarium.multi_node import late
from kohakuterrarium.terrarium.multi_node.late import LateMachines, NotYetError
from tests.helpers.waiting import wait_until

pytestmark = pytest.mark.timeout(20)


class Machine:
    """Says what is in ``rooms`` when it is asked, and answers when it ``may``.

    Only one that may not answer is late: ``patience`` sets how long it is waited for.
    """

    def __init__(self, patience) -> None:
        self._patience = patience
        self.rooms = {"news": {"new": 2}}
        self.asked, self.may, self.told = 0, asyncio.Event(), []
        self.known = LateMachines()

    async def _answer(self) -> dict:
        self.asked += 1
        said = {name: dict(state) for name, state in self.rooms.items()}
        await self.may.wait()
        return said

    async def read(self) -> dict:
        def came_late(answer, is_news):
            self.told.append((answer, is_news))

        self._patience(10.0 if self.may.is_set() else 0.05)
        return (await self.known.soon("far", "rooms", self._answer, came_late)).value


@pytest.fixture
def machine(monkeypatch):
    monkeypatch.setattr(late, "AGAIN_SECONDS", 0.01)
    return Machine(partial(monkeypatch.setattr, late, "SOON_SECONDS"))


async def test_a_reader_changes_only_its_own_answer(machine):
    machine.may.set()
    await machine.read()
    machine.may.clear()
    for _reader in range(2):
        shown = await machine.read()
        assert shown == {"news": {"new": 2}}
        shown["news"]["waits_for"] = "far"
    machine.known.close()


async def test_who_asks_after_a_change_hears_of_it(machine):
    """The request under way left before the change: its answer does not know it."""
    machine.may.set()
    await machine.read()
    machine.may.clear()
    await machine.read()
    machine.rooms["news"]["new"] = 0
    assert await machine.read() == {"news": {"new": 2}}
    assert machine.asked == 2
    machine.may.set()
    await wait_until(lambda: len(machine.told) == 2)
    assert machine.told == [
        ({"news": {"new": 2}}, False),
        ({"news": {"new": 0}}, True),
    ]


async def _waits_for_the_next(machine) -> None:
    """Somebody read after a change, while a request from before it was under way."""
    machine.may.set()
    await machine.read()
    machine.may.clear()
    await machine.read()
    machine.rooms["news"]["new"] = 0
    assert await machine.read() == {"news": {"new": 2}}


async def test_who_waits_hears_of_it_also_when_another_is_answered_first(machine):
    """The machine is quick again meanwhile: the next reader asks it by itself."""
    await _waits_for_the_next(machine)
    before, machine.may = machine.may, asyncio.Event()
    machine.may.set()
    await machine.known.ask("far", asyncio.sleep(0), within=10.0)
    await wait_until(lambda: "far" not in machine.known)
    assert await machine.read() == {"news": {"new": 0}}
    await wait_until(lambda: machine.told)
    assert machine.told == [({"news": {"new": 0}}, True)]
    before.set()
    await wait_until(lambda: len(machine.told) == 2)
    assert machine.asked == 3


async def test_who_waits_hears_of_it_also_when_the_last_answer_became_wrong(machine):
    await _waits_for_the_next(machine)
    machine.known.outdate("far", "rooms")
    machine.may.set()
    await wait_until(lambda: ({"news": {"new": 0}}, True) in machine.told)


async def test_a_reader_that_leaves_takes_the_answer_from_nobody(machine, monkeypatch):
    with pytest.raises(NotYetError):
        await machine.known.ask("far", asyncio.sleep(0.2), within=0.05)
    monkeypatch.setattr(late, "SOON_SECONDS", 10.0)
    monkeypatch.setattr(late, "AGAIN_SECONDS", 10.0)
    first = asyncio.create_task(machine.read())
    await wait_until(lambda: machine.asked == 1)
    second = asyncio.create_task(machine.read())
    await asyncio.sleep(0)
    first.cancel()
    await asyncio.sleep(0)
    machine.may.set()
    assert await second == {"news": {"new": 2}}
    machine.known.close()
