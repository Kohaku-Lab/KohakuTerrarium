"""Triggers that wait for a time or a change: what they fire, and that a stop ends the wait."""

import asyncio

import pytest

from kohakuterrarium.core.events import EventType
from kohakuterrarium.modules.trigger.channel import ChannelTrigger
from kohakuterrarium.modules.trigger.context import ContextUpdateTrigger
from kohakuterrarium.modules.trigger.scheduler import SchedulerTrigger
from kohakuterrarium.modules.trigger.timer import TimerTrigger
from kohakuterrarium.testing.clock import FakeClock
from tests.helpers.waiting import wait_until


async def _next(trigger):
    return await asyncio.wait_for(trigger.wait_for_trigger(), timeout=30)


async def test_an_immediate_timer_fires_at_once_and_then_at_its_interval():
    timer = TimerTrigger(interval=0.01, prompt="ping", immediate=True)
    await timer.start()
    for _ in range(2):
        event = await _next(timer)
        assert (event.type, event.content) == (EventType.TIMER, "ping")
        assert event.context["interval"] == 0.01


async def test_a_sleep_counts_for_a_timer_and_a_clock_that_is_set_does_not():
    timer = TimerTrigger(interval=3600, prompt="tick")
    timer.clock = clock = FakeClock(1_000_000)
    await timer.start()
    waiting = asyncio.create_task(timer.wait_for_trigger())
    await wait_until(lambda: clock.waiters)
    clock.set(1_000_000 + 7200)
    await clock.advance(60, lambda: asyncio.sleep(0.01))
    assert not waiting.done()
    clock.sleep(7200)
    assert (await asyncio.wait_for(waiting, 30)).content == "tick"


async def test_a_change_of_the_context_fires_once():
    trigger = ContextUpdateTrigger(prompt="look", debounce_ms=0)
    await trigger.start()
    trigger.set_context({"input": "hello"})
    event = await _next(trigger)
    assert (event.type, event.prompt_override) == (EventType.CONTEXT_UPDATE, "look")
    assert event.context == {"input": "hello"}
    trigger.set_context({"input": "hello"})
    again = asyncio.create_task(trigger.wait_for_trigger())
    await asyncio.sleep(0.01)
    assert not again.done(), "the same again is no change"
    trigger.trigger_now({"manual": True})
    assert (await asyncio.wait_for(again, 30)).context["manual"] is True


@pytest.mark.parametrize(
    "trigger",
    [
        TimerTrigger(interval=60),
        SchedulerTrigger(every_minutes=30, prompt="p"),
        ContextUpdateTrigger(),
    ],
    ids=lambda trigger: type(trigger).__name__,
)
async def test_a_stop_ends_the_wait_and_a_stopped_trigger_never_waits(trigger):
    await trigger.start()
    waiting = asyncio.create_task(trigger.wait_for_trigger())
    await asyncio.sleep(0)
    await trigger.stop()
    assert await asyncio.wait_for(waiting, 30) is None
    assert await _next(trigger) is None


@pytest.mark.parametrize(
    "trigger, resumed",
    [
        # what fired at once does not fire again when the session is resumed
        (TimerTrigger(interval=42, prompt="p", immediate=True), {"immediate": False}),
        (SchedulerTrigger(daily_at="09:30", hourly_at=0, prompt="p"), {}),
        (
            ChannelTrigger(
                "inbox", prompt="p", filter_sender="b", ignore_sender_id="c"
            ),
            {},
        ),
    ],
    ids=lambda value: type(value).__name__,
)
def test_a_trigger_comes_back_with_its_settings(trigger, resumed):
    saved = trigger.to_resume_dict()
    again = type(trigger).from_resume_dict(saved)
    assert {name: getattr(again, name) for name in saved} == {
        **{name: getattr(trigger, name) for name in saved},
        **resumed,
    }
