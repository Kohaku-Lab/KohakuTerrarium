"""When a request without an answer is told, and as what."""

import asyncio
from datetime import datetime

import pytest

from kohakuterrarium.core.recovery.silence import SilenceDesk
from kohakuterrarium.llm.stream.signs import Again, Sign
from kohakuterrarium.testing.clock import FakeClock
from kohakuterrarium.testing.llm import ScriptedLLM


class _World:
    def __init__(self) -> None:
        self.clock = FakeClock(1_700_000_000.0)
        self.told: list[list[dict]] = []
        self.desk = SilenceDesk(self.told.append, lambda: self.clock)

    async def after(self, seconds: float) -> None:
        async def settled() -> None:
            for _ in range(20):
                await asyncio.sleep(0)

        await self.clock.advance(seconds, settled)
        await settled()

    def hows(self) -> list[str]:
        return [" ".join(one["how"] for one in told) for told in self.told]


# Seconds to wait, a sign, or what happens to the request; and every change told.
@pytest.mark.parametrize(
    ("steps", "told"),
    [
        ([19, "begun", 60], []),
        ([21], ["silent"]),
        ([21, "begun", 60], ["silent", ""]),
        # On its way to the service it does not wait; each try counts anew.
        ([Sign.SENDING, 60, Sign.SENT, 19, "begun"], []),
        ([Sign.SENDING, 60, Sign.SENT, 21], ["silent"]),
        ([21, Sign.SENDING, 5, Sign.SENT, 19, 2], ["silent", "", "silent"]),
        # A sign of life holds for a while, one of thinking until the answer.
        ([15, Sign.WORKS, 6, 30], ["works", "silent"]),
        ([15, Sign.WORKS, 6, 20, Sign.WORKS, 20], ["works"]),
        ([5, Sign.THINKS, 16, Sign.WORKS, 300, "begun"], ["thinks", ""]),
        # Something else is told of the request meanwhile.
        ([10, "hold", 60, "go on", 19, 2], ["silent"]),
        ([21, "hold", 60], ["silent", ""]),
        # A request that goes out again is told at once, until the service shows that
        # it works; the time goes on from the first try.
        ([Again(1, 3), Sign.SENDING, 5, Sign.SENT, 60, "begun"], ["again", ""]),
        (
            [Again(1, 3), 5, Again(2, 3), Sign.WORKS, 16],
            ["again", "again", "", "works"],
        ),
        (["hold", Again(1, 3), "go on", 19], []),
        # Nothing that comes after the first word counts.
        ([5, "begun", Sign.THINKS, 60], []),
    ],
)
async def test_a_request_is_told_after_twenty_seconds_without_a_word(steps, told):
    world = _World()
    request = world.desk.asks(ScriptedLLM([]))
    for step in steps:
        match step:
            case "begun":
                request.begun()
            case "hold" | "go on":
                request.hold(step == "hold")
            case Sign() | Again():
                request.sign(step)
            case _:
                await world.after(step)
    assert world.hows() == told
    request.begun()
    await world.after(0)
    assert world.clock.waiters == 0


async def test_the_number_of_the_try_is_told_with_the_time_of_the_first():
    world = _World()
    request = world.desk.asks(ScriptedLLM([]))
    begun = world.clock.now()
    await world.after(5)
    request.sign(Again(2, 3))
    [one] = world.desk.told()
    assert (one["try"], one["of"]) == (2, 3)
    assert datetime.fromisoformat(one["waits_since"]).timestamp() == begun


async def test_the_requests_of_a_creature_and_its_sub_agent_are_told_apart():
    world = _World()
    own = world.desk.asks(ScriptedLLM([]))
    await world.after(10)
    child = world.desk.asks(ScriptedLLM([]), job="agent_explore_1")
    await world.after(11)
    assert [one["job"] for one in world.desk.told()] == [""]
    await world.after(10)
    assert [one["job"] for one in world.desk.told()] == ["", "agent_explore_1"]
    own.begun()
    assert [one["job"] for one in world.told[-1]] == ["agent_explore_1"]
    child.begun()
    assert world.told[-1] == [] == world.desk.told()
