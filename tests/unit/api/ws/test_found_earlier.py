"""A list that was read before its marks were made is read again on the next beat."""

import asyncio
from types import SimpleNamespace

import pytest
from fastapi import WebSocket

from kohakuterrarium.api.asked import Asked
from kohakuterrarium.api.auth.config import AuthConfig
from kohakuterrarium.api.deps import set_service
from kohakuterrarium.api.routes.persistence.lists.open_list import OpenList
from kohakuterrarium.api.ws import changes
from kohakuterrarium.api.ws.changes import Caller, Kind, Watch
from kohakuterrarium.api.ws.sources import RUNS
from kohakuterrarium.studio.persistence.live import live_facts
from kohakuterrarium.terrarium.multi_node.own.directory import OwnDirectory
from kohakuterrarium.terrarium.multi_node.own.held_up import unless_held_up


class _Node:
    """A server whose creatures run in a process that answers while ``there`` is set."""

    files_node = "_host"

    def __init__(self):
        self.directory = OwnDirectory(is_current=True)
        self.there = asyncio.Event()
        self.there.set()
        self.name, self.asked = "Mika", 0

    def connected_nodes(self):
        return ()

    def call_it(self, name):
        self.name = name
        stirs = self.directory.stirs + 1
        self.directory.take({"graphs": {}, "about": {}, "stirs": stirs})

    async def node_call(self, _operation, *, node):
        self.asked += 1
        name = self.name
        await self.there.wait()
        return {"g1": {"name": name}}


@pytest.fixture
async def node():
    node = _Node()
    set_service(node)
    yield node
    set_service(None)


async def _window(*kinds):
    """An open page that has read ``kinds``."""
    state = SimpleNamespace(asked=Asked(), auth_config=AuthConfig())
    app = SimpleNamespace(state=state)
    websocket = WebSocket({"type": "websocket", "app": app, "headers": []}, None, None)
    watch = Watch(Caller(websocket, None, None, ()), lambda: None)
    watch.choose(list(kinds))
    await watch.settle()
    assert watch.kinds == list(kinds)
    return watch


async def _beat(watch):
    """The kinds that a beat tells as changed."""
    watch.beat(1)
    return (await watch.settle())[1]


async def test_a_window_that_took_over_a_reading_hears_of_what_came_after_it(
    node, monkeypatch
):
    opened, readings = OpenList(), []

    async def rows():
        readings.append(node.name)
        return [{"id": "g1", "title": node.name}]

    async def read(caller, _):
        await opened.refresh(rows, within=caller.within)
        return opened.mark

    monkeypatch.setattr(changes, "KINDS", {"open": Kind(read, of=(RUNS,))})
    first, second = await _window("open"), await _window("open")

    monkeypatch.setattr(changes, "SHARED_SECONDS", 0)
    node.call_it("Tama")
    assert await _beat(first) == ["open"]
    # The beat of the second one comes soon after it.
    monkeypatch.setattr(changes, "SHARED_SECONDS", 1000)
    node.call_it("Kuro")
    assert await _beat(second) == ["open"]
    assert readings[-1] == "Tama"

    # On their next beats that reading is too old to be taken over.
    monkeypatch.setattr(changes, "SHARED_SECONDS", 0)
    assert await _beat(first) == ["open"] and await _beat(second) == ["open"]
    assert readings[-1] == "Kuro"

    # Nothing moves any more, and nothing is read.
    done = len(readings)
    assert await _beat(first) == await _beat(second) == []
    assert len(readings) == done


async def test_what_a_node_said_last_does_not_stand_for_how_it_is_now(
    node, monkeypatch
):
    async def read(_caller, _):
        return await live_facts(node)

    kinds = {name: Kind(read, of=(RUNS,)) for name in ("open", "projects")}
    monkeypatch.setattr(changes, "KINDS", kinds)
    page = await _window(*kinds)
    assert await _beat(page) == []

    # It works on something and does not answer in time.
    node.there.clear()
    node.call_it("Tama")
    assert await _beat(page) == []
    node.there.set()
    await asyncio.sleep(0)
    assert await _beat(page) == list(kinds)

    # Both lists had the answer to one question, and at rest nobody asks.
    asked = node.asked
    assert await _beat(page) == [] and node.asked == asked


async def test_what_stands_in_for_a_silent_node_is_read_again(node, monkeypatch):
    async def now():
        return node.name

    async def from_file():
        return "Mika"

    async def read(_caller, _):
        return await unless_held_up(node.directory, now, from_file)

    monkeypatch.setattr(changes, "KINDS", {"open": Kind(read, of=(RUNS,))})
    page = await _window("open")
    node.directory.is_silent = lambda: True
    node.call_it("Tama")
    assert await _beat(page) == []
    node.directory.is_silent = lambda: False
    assert await _beat(page) == ["open"]
