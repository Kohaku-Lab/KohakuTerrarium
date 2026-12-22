"""Unit tests for :mod:`kohakuterrarium.terrarium.creature.changes`."""

import asyncio
import threading
from types import SimpleNamespace

from kohakuterrarium.terrarium.creature import changes


def _agent(folder: str):
    return SimpleNamespace(executor=SimpleNamespace(_working_dir=folder))


async def test_the_agents_folder_and_every_option_are_passed_on(monkeypatch):
    seen = []
    monkeypatch.setattr(changes, "list_changes", lambda *a: seen.append(a) or {"n": 1})
    monkeypatch.setattr(
        changes, "file_diff", lambda *a, **k: seen.append((a, k)) or {"n": 2}
    )
    agent = _agent("/work")
    assert await changes.agent_workspace_changes(agent, "/work/sub") == {"n": 1}
    answer = await changes.agent_workspace_diff(
        agent, "b", old_path="a", root="/work/sub", context=9
    )
    assert answer == {"n": 2}
    options = {"old_path": "a", "root": "/work/sub", "context": 9}
    assert seen == [("/work", "/work/sub"), (("/work", "b"), options)]


async def test_a_slow_repository_does_not_stop_the_event_loop(monkeypatch):
    release = threading.Event()
    monkeypatch.setattr(changes, "list_changes", lambda *_: release.wait(20))
    waiting = asyncio.create_task(changes.agent_workspace_changes(_agent("/w")))
    await asyncio.sleep(0.05)
    assert not waiting.done()
    release.set()
    assert await waiting is True
