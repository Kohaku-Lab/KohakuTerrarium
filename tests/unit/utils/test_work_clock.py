"""Unit tests for :mod:`kohakuterrarium.utils.timing.work_clock`."""

import asyncio

import pytest

from kohakuterrarium.utils.timing import work_clock
from kohakuterrarium.utils.timing.work_clock import (
    WaitGroup,
    WorkClock,
    counting,
    waiting_for_person,
    waiting_for_service,
    within,
)

# Long enough for a loaded machine, short enough to run out inside a question.
LIMIT = 0.3
QUESTION = 0.5


@pytest.fixture
def now(monkeypatch):
    class _Now:
        t = 100.0

        def __call__(self) -> float:
            return self.t

    clock = _Now()
    monkeypatch.setattr(work_clock, "awake", clock)
    return clock


class TestWorkClock:
    def test_paused_stretches_are_left_out(self, now):
        clock = WorkClock()
        now.t += 3
        clock.pause()
        now.t += 50
        assert clock.spent == 3
        clock.resume()
        now.t += 2
        assert clock.spent == 5

    def test_overlapping_pauses_end_with_the_last_one(self, now):
        clock = WorkClock()
        clock.pause()
        now.t += 1
        clock.pause()
        clock.resume()
        now.t += 1
        assert clock.paused and clock.spent == 0
        clock.resume()
        now.t += 1
        assert not clock.paused and clock.spent == 1

    def test_resume_without_a_pause_changes_nothing(self, now):
        clock = WorkClock()
        clock.resume()
        now.t += 1
        clock.pause()
        assert clock.paused and clock.spent == 1


class TestScopes:
    def test_every_limit_of_the_asker_stands_still(self, now):
        outer, inner = WorkClock(), WorkClock()
        with counting(outer), counting(inner):
            with waiting_for_person():
                assert outer.paused and inner.paused
            assert not outer.paused and not inner.paused
        with waiting_for_person():
            assert not outer.paused, "the block has ended"

    def test_nobody_to_ask_keeps_the_limits_running(self):
        clock = WorkClock()
        with counting(clock), waiting_for_person(attended=False):
            assert not clock.paused

    async def test_a_task_that_outlives_the_block_lets_go(self):
        clock = WorkClock()
        asking, answered = asyncio.Event(), asyncio.Event()

        async def ask():
            with waiting_for_person():
                asking.set()
                await answered.wait()

        with counting(clock):
            task = asyncio.create_task(ask())
            await asking.wait()
            assert clock.paused
        assert not clock.paused, "the open question was given back"
        clock.pause()
        answered.set()
        await task
        assert clock.paused, "the late answer resumed somebody else's pause"

    def test_an_error_while_asking_resumes_the_limits(self):
        clock = WorkClock()
        with counting(clock):
            with pytest.raises(ValueError):
                with waiting_for_person():
                    raise ValueError
            assert not clock.paused


class TestWaitGroup:
    def test_members_follow_and_late_joiners_catch_up(self):
        group, early, late = WaitGroup(), WorkClock(), WorkClock()
        group.join(early)
        group.pause()
        group.pause()
        group.join(late)
        assert early.paused and late.paused
        group.leave(late)
        assert not late.paused
        group.resume()
        assert early.paused, "one of two questions is still open"
        group.resume()
        assert not early.paused

    def test_followed_takes_the_callers_own_limits_along(self):
        group, mine, own = WaitGroup(), WorkClock(), WorkClock()
        with counting(own):
            with group.followed(mine):
                group.pause()
                assert own.paused and mine.paused
            assert not own.paused and not mine.paused

    def test_work_that_waits_for_itself_or_in_a_circle_resumes(self):
        a, b, clock = WaitGroup(), WaitGroup(), WorkClock()
        a.join(clock)
        with counting(a), a.followed(), b.followed():
            with counting(b), a.followed():
                a.pause()
                assert clock.paused and b.paused
                a.resume()
                assert not (clock.paused or a.paused or b.paused)
                b.pause()
                assert clock.paused and a.paused
                b.resume()
                assert not (clock.paused or a.paused or b.paused)
                a.pause()
            assert a.paused, "leaving the circle took the open question along"
        assert clock.paused and not b.paused
        a.resume()
        assert not clock.paused


class TestWithin:
    async def test_result_and_error_pass_through(self):
        async def fail():
            raise LookupError("no")

        assert await within(asyncio.sleep(0, "done"), 5) == "done"
        with pytest.raises(LookupError):
            await within(fail(), 5)

    async def test_work_beyond_the_limit_is_cancelled(self):
        cancelled = asyncio.Event()

        async def slow():
            try:
                await asyncio.sleep(30)
            except asyncio.CancelledError:
                cancelled.set()
                raise

        with pytest.raises(asyncio.TimeoutError):
            await within(slow(), 0.02)
        assert cancelled.is_set()

    async def test_a_question_longer_than_the_limit_does_not_end_the_work(self):
        async def ask():
            with waiting_for_person():
                await asyncio.sleep(QUESTION)
            return "answered"

        assert await within(ask(), LIMIT) == "answered"

    async def test_the_limit_goes_on_after_the_answer(self):
        async def ask_then_hang():
            with waiting_for_person():
                await asyncio.sleep(QUESTION)
            await asyncio.sleep(30)

        with pytest.raises(asyncio.TimeoutError):
            await asyncio.wait_for(within(ask_then_hang(), LIMIT), 10)

    async def test_the_limit_stands_still_while_one_of_two_questions_is_open(self):
        async def ask(seconds):
            with waiting_for_person():
                await asyncio.sleep(seconds)

        async def both():
            await asyncio.gather(ask(0.01), ask(QUESTION))
            return "both"

        assert await within(both(), LIMIT) == "both"

    async def test_nested_limits_all_stand_still(self):
        async def ask():
            with waiting_for_person():
                await asyncio.sleep(QUESTION)
            return "answered"

        assert await within(within(ask(), LIMIT), LIMIT) == "answered"

    async def test_work_that_finishes_despite_the_cancel_keeps_its_result(self):
        async def stubborn():
            try:
                await asyncio.sleep(30)
            except asyncio.CancelledError:
                return "saved"

        assert await within(stubborn(), 0.02) == "saved"
        task = asyncio.create_task(within(stubborn(), 30))
        await asyncio.sleep(0.02)
        task.cancel()
        assert await task == "saved"

    async def test_cancelling_the_caller_joins_the_work(self):
        cleaned = asyncio.Event()

        async def slow():
            try:
                await asyncio.sleep(30)
            finally:
                await asyncio.sleep(0.02)
                cleaned.set()

        task = asyncio.create_task(within(slow(), 30))
        await asyncio.sleep(0.01)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert cleaned.is_set()


def test_a_silent_service_stops_the_limit_of_the_work_not_of_who_waits_for_it(now):
    work, caller, turn = WorkClock(), WorkClock(), WaitGroup()
    with turn.followed(caller), counting(turn), counting(work):
        with waiting_for_service():
            now.t += 50
        assert (work.spent, caller.spent) == (0, 50)
        with waiting_for_person():
            now.t += 7
    assert caller.spent == 50
