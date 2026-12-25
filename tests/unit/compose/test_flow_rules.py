"""What holds in every place of a flow: a stop, commands, failures, ends of time."""

import asyncio

import pytest
from pydantic import BaseModel

from kohakuterrarium.compose import BaseRunnable, Router, first, pure
from kohakuterrarium.compose.core import value_is_given
from kohakuterrarium.errors import FlowStoppedError, NotDoneError, TurnTimeoutError
from kohakuterrarium.utils.timing.work_clock import waiting_for_person


class _Stopped(BaseRunnable):
    """A creature a person stops each time it is asked."""

    asked = 0

    async def run(self, input):
        self.asked += 1
        raise FlowStoppedError("stopped")


class _Slow(BaseRunnable):
    """Works until it is cancelled."""

    working = 0

    async def run(self, input):
        self.working += 1
        try:
            await asyncio.Event().wait()
        finally:
            self.working -= 1


@pytest.mark.parametrize(
    "flow",
    [
        lambda a, slow, other: a | other,
        lambda a, slow, other: slow.within(0.02) | a | other,
        lambda a, slow, other: (a * 3) | other,
        lambda a, slow, other: a.retry(3, backoff=60) | other,
        lambda a, slow, other: (a & slow) | other,
        lambda a, slow, other: first(slow, a) | other,
        lambda a, slow, other: a.until(lambda x: True, limit=3) | other,
        lambda a, slow, other: pure(lambda x: [x]) >> a.within(9).each() | other,
        lambda a, slow, other: pure(lambda x: ("k", x)) >> Router({"k": a}) | other,
    ],
)
async def test_nobody_takes_over_for_a_creature_a_person_stopped(flow):
    others = []
    stopped, slow = _Stopped(), _Slow()
    with pytest.raises(FlowStoppedError):
        await flow(stopped, slow, others.append)("x")
    assert stopped.asked == 1 and others == [] and slow.working == 0


@pytest.mark.parametrize(
    "flow, given",
    [
        (lambda p: p, [True]),
        (lambda p: (p * 2) | p, [True]),
        (lambda p: p & p, [True, True]),
        (lambda p: p.contramap(str), [False]),
        (lambda p: p >> p >> p, [True, False, False]),
        (lambda p: p >> (p & (p | p)), [True, False, False]),
        (lambda p: pure(list) >> p.each(), [False]),
        (lambda p: p.until(lambda x: len(p.given) == 3), [True, False, False]),
        # The function is the caller's own code, wherever it stands.
        (lambda p: p >> (lambda x: p(x)) >> p, [True, True, False]),
        (lambda p: p.until(p.fails_when(lambda x: False)), [True, False]),
    ],
)
async def test_only_what_the_caller_hands_in_can_be_a_command(flow, given):
    class Probe(BaseRunnable):
        given = []

        async def run(self, input):
            self.given.append(value_is_given())
            return input

    probe = Probe()
    Probe.given = []
    await flow(probe)("x")
    assert Probe.given == given
    assert value_is_given()


async def test_a_loop_hands_in_only_its_start_and_what_is_fed():
    seen = []

    async def run(self, input):
        seen.append((input, value_is_given()))
        return input + "'"

    probe = type("Probe", (BaseRunnable,), {"run": run})()
    rounds = probe.iterate("a")
    await anext(rounds)
    await anext(rounds)
    rounds.feed("b")
    await anext(rounds)
    await anext(rounds)
    assert seen == [("a", True), ("a'", False), ("b", True), ("b'", False)]


async def test_rounds_end_when_done_or_used_up():
    grow = pure(lambda x: x + 1)

    async def big(x):
        return x >= 3

    assert await grow.until(big)(0) == 3
    assert await grow.until(big, limit=3)(0) == 3
    # At least one round, and never one more after the last.
    assert await grow.until(big, limit=1)(9) == 10
    with pytest.raises(NotDoneError, match="2 rounds") as unfinished:
        await grow.until(big, limit=2)(0)
    assert unfinished.value.last == 2


async def test_each_takes_any_list_but_no_text():
    class Answer(BaseModel):
        names: list[str]

    async def numbers():
        yield 1
        yield 2

    double = pure(lambda x: x * 2).each(limit=1)
    assert await double([]) == []
    assert await double(range(3)) == [0, 2, 4]
    assert await double(numbers()) == [2, 4]
    # Their letters and fields are never what was meant, and each would cost a turn.
    for wrong in ("abc", Answer(names=["a"])):
        with pytest.raises(TypeError, match="a list of items"):
            await double(wrong)


async def test_a_failed_item_stops_the_others():
    slow = _Slow()

    def fail(x):
        raise ValueError("bad item")

    routes = Router({"slow": slow, "bad": pure(fail)}).each()
    with pytest.raises(ValueError, match="bad item"):
        await routes(["slow", "slow", "bad"])
    assert slow.working == 0
    left_out = (Router({"bad": pure(fail)}) | (lambda x: None)).each()
    assert await left_out(["bad", "bad"]) == [None, None]


async def test_a_failed_branch_stops_the_others():
    slow = _Slow()

    async def fail(x):
        while not slow.working:
            await asyncio.sleep(0)
        raise ValueError("bad branch")

    with pytest.raises(ValueError, match="bad branch"):
        await (slow & fail)("x")
    assert slow.working == 0


async def test_a_failed_fallback_names_the_first_failure():
    def fail(error):
        def raising(x):
            raise error

        return pure(raising)

    with pytest.raises(RuntimeError, match="backup") as failure:
        await (fail(ValueError("primary")) | fail(RuntimeError("backup")))("x")
    assert str(failure.value.__cause__) == "primary"


@pytest.mark.parametrize(
    "again, waits",
    [
        (lambda flow: flow * 4, []),
        # No wait after the last attempt.
        (lambda flow: flow.retry(4, backoff=1.0, max_backoff=3.0), [1.0, 2.0, 3.0]),
    ],
    ids=["no wait", "longer each time, up to the most"],
)
async def test_the_waits_between_attempts(monkeypatch, again, waits):
    asked, waited = [], []

    async def sleep(seconds):
        waited.append(seconds)

    def fail(x):
        asked.append(x)
        raise ValueError("nope")

    monkeypatch.setattr(asyncio, "sleep", sleep)
    with pytest.raises(ValueError, match="nope"):
        await again(pure(fail))("x")
    assert (len(asked), waited) == (4, waits)


async def test_time_runs_out_but_not_while_a_person_is_asked():
    slow = _Slow()
    with pytest.raises(TurnTimeoutError, match="0.02 s"):
        await slow.within(0.02)("x")
    assert slow.working == 0

    async def ask_a_person(x):
        with waiting_for_person():
            await asyncio.sleep(0.1)
        return "yes"

    assert await pure(ask_a_person).within(0.05)("x") == "yes"

    async def own(x):
        raise asyncio.TimeoutError("a server's own")

    with pytest.raises(asyncio.TimeoutError, match="a server's own"):
        await pure(own).within(9)("x")
