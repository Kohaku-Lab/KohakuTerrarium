"""What tests of ``kt run`` share."""

import asyncio

import pytest

from kohakuterrarium.cli.run import piped_input
from kohakuterrarium.cli.run import run
from kohakuterrarium.terrarium.engine.engine import Terrarium


class _Hurried:
    """``asyncio`` for a module whose pauses only pass the time until its next look."""

    def __getattr__(self, name):
        return getattr(asyncio, name)

    @staticmethod
    async def sleep(seconds):
        await asyncio.sleep(min(seconds, 0.01))


@pytest.fixture
def hurried(monkeypatch):
    """A run looks at once whether it is over."""
    for module in (run, piped_input):
        monkeypatch.setattr(module, "asyncio", _Hurried())


@pytest.fixture
def goes_on(monkeypatch, hurried):
    """Whether a run is still there when everything it started has come to rest."""
    engines = []
    enter = Terrarium.__aenter__

    async def entered(engine):
        engines.append(engine)
        return await enter(engine)

    def at_rest():
        members = engines[-1].list_creatures() if engines else []
        return members and all(m.is_running and m.agent.settled for m in members)

    async def look(coroutine, until=lambda: True) -> bool:
        running = asyncio.create_task(coroutine)
        while not running.done() and not (at_rest() and until()):
            await asyncio.sleep(0.01)
        # A run that is over ends within a few looks.
        await asyncio.sleep(0.2)
        ended = running.done()
        running.cancel()
        await asyncio.gather(running, return_exceptions=True)
        return not ended

    monkeypatch.setattr(Terrarium, "__aenter__", entered)
    return look
