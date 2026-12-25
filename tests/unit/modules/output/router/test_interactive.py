"""A question to the user: its answer, its end without one, and what every screen is told."""

import asyncio

import pytest

from kohakuterrarium.modules.output.event import ACTION_TIMEOUT, OutputEvent, UIReply
from kohakuterrarium.modules.output.router.router import OutputRouter
from kohakuterrarium.testing.output import OutputRecorder


class _Screen(OutputRecorder):
    """Records the questions it shows and the ones it is told to close."""

    def __init__(self, broken=False):
        super().__init__()
        self.shown, self.closed, self.broken = asyncio.Event(), [], broken
        self.hold = None

    async def emit(self, event):
        await super().emit(event)
        self.shown.set()
        if self.hold is not None:
            await self.hold.wait()

    def on_supersede(self, event_id):
        self.closed.append(event_id)


def _question(event_id="q", **more):
    return OutputEvent(type="confirm", id=event_id, interactive=True, **more)


def _screens():
    first, second = _Screen(), _Screen()
    router = OutputRouter(first)
    router.add_secondary(second)
    return router, first, second


def _reply(router, action="yes", event_id="q", **values):
    return router.submit_reply_with_status(
        UIReply(event_id=event_id, action_id=action, values=values)
    )


async def test_the_first_answer_counts_and_closes_the_question_everywhere():
    router, first, second = _screens()
    asked = asyncio.create_task(router.emit_and_wait(_question()))
    await second.shown.wait()
    with pytest.raises(ValueError, match="already pending"):
        await router.emit_and_wait(_question())
    assert _reply(router, k=1) == (True, "accepted")
    assert _reply(router, "no") == (False, "superseded")
    reply = await asked
    assert (reply.action_id, reply.values) == ("yes", {"k": 1})
    assert first.closed == second.closed == ["q"]
    assert _reply(router) == (False, "unknown")


@pytest.mark.parametrize("own, asked", [(0.01, None), (999, 0.01)])
async def test_a_question_without_an_answer_ends_at_its_limit(own, asked):
    router, first, second = _screens()
    reply = await router.emit_and_wait(_question(timeout_s=own), timeout_s=asked)
    assert reply.action_id == ACTION_TIMEOUT and reply.is_timeout
    assert first.closed == second.closed == ["q"]
    assert _reply(router) == (False, "unknown")


@pytest.mark.parametrize("while_showing", [True, False])
async def test_a_cancelled_question_is_closed(while_showing):
    router, first, second = _screens()
    if while_showing:
        second.hold = asyncio.Event()
    asked = asyncio.create_task(router.emit_and_wait(_question()))
    await second.shown.wait()
    await asyncio.sleep(0)
    asked.cancel()
    with pytest.raises(asyncio.CancelledError):
        await asked
    assert first.closed == second.closed == ["q"]
    assert _reply(router) == (False, "unknown")


async def test_a_question_that_cannot_be_shown_is_closed():
    class HalfShown(OutputRouter):
        async def emit(self, event):
            await self.default_output.emit(event)
            raise RuntimeError("second screen exploded")

    screen = _Screen()
    router = HalfShown(screen)
    with pytest.raises(RuntimeError, match="exploded"):
        await router.emit_and_wait(_question())
    assert screen.closed == ["q"] and _reply(router) == (False, "unknown")


@pytest.mark.parametrize("bad", [{"id": "q"}, {"interactive": True}])
async def test_a_question_needs_a_name_and_to_be_one(bad):
    with pytest.raises(ValueError):
        await OutputRouter(OutputRecorder()).emit_and_wait(
            OutputEvent(type="confirm", **bad)
        )
