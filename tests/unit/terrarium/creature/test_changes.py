"""Unit tests for :mod:`kohakuterrarium.terrarium.creature.changes`."""

import asyncio
import threading
from types import SimpleNamespace

from kohakuterrarium.terrarium.creature import changes


def _agent(folder: str):
    return SimpleNamespace(executor=SimpleNamespace(_working_dir=folder))


async def test_a_slow_repository_does_not_stop_the_event_loop(monkeypatch):
    release = threading.Event()
    monkeypatch.setattr(changes, "list_changes", lambda *_: release.wait(30))
    waiting = asyncio.create_task(changes.agent_workspace_changes(_agent("/w")))
    await asyncio.sleep(0.05)
    assert not waiting.done()
    release.set()
    assert await waiting is True
