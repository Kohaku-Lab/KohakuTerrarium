"""Unit tests for ``studio/persistence/live.py`` while a node process is away."""

import asyncio
import time

import pytest

from kohakuterrarium.studio.persistence import live
from kohakuterrarium.terrarium.multi_node.own.directory import OwnDirectory


class _Service:
    """A host whose node process answers when ``there`` is set."""

    files_node = "_host"

    def __init__(self):
        self.directory = OwnDirectory()
        self.there = asyncio.Event()
        self.facts, self.asked, self.error = {}, 0, None

    async def node_call(self, name, args=None, *, node):
        assert (name, node) == ("sessions.live_facts", "_host")
        self.asked += 1
        await self.there.wait()
        if self.error is not None:
            raise self.error
        return dict(self.facts)


async def test_a_list_gets_what_was_said_last_while_the_node_is_away(monkeypatch):
    monkeypatch.setattr(live, "NEW_SECONDS", 0.5)
    monkeypatch.setattr(live, "KNOWN_SECONDS", 0.2)
    service = _Service()
    service.there.set()
    service.facts = {"g1": {"title": "old"}}
    service.directory.graphs = {"g1": object()}
    assert await live.live_facts(service) == {"g1": {"title": "old"}}

    # It works on something: every list gets the last answer, from one question,
    # and only the first list waits.
    service.there.clear()
    service.facts = {"g1": {"title": "new"}}
    monkeypatch.setattr(live, "KNOWN_SECONDS", 1.0)
    began = time.monotonic()
    for _ in range(11):
        assert await live.live_facts(service) == {"g1": {"title": "old"}}
    assert time.monotonic() - began < 10 * live.KNOWN_SECONDS and service.asked == 2
    monkeypatch.setattr(live, "KNOWN_SECONDS", 0.2)
    service.there.set()
    await asyncio.sleep(0.01)
    assert await live.live_facts(service) == {"g1": {"title": "new"}}

    # A session nobody has told of yet is waited for.
    service.there.clear()
    service.facts = {"g1": {}, "g2": {"title": "two"}}
    service.directory.graphs = {"g1": object(), "g2": object()}
    asking = asyncio.create_task(live.live_facts(service))
    await asyncio.sleep(0.2)
    assert not asking.done()
    service.there.set()
    assert (await asking)["g2"] == {"title": "two"}

    # A node that is stopped fails no list.
    service.error = RuntimeError("stopped")
    assert (await live.live_facts(service))["g2"] == {"title": "two"}


async def test_no_node_that_writes_here_has_nothing_to_tell():
    service = _Service()
    service.files_node = None
    assert await live.live_facts(service) == {} and service.asked == 0
    with pytest.raises(live.SessionNotLiveError):
        await live.ask_live(service, "sessions.x", "g1")
