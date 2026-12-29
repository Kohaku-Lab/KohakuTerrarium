"""A list that was read before its marks were made is read again on the next beat."""

import asyncio
import json
import math
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import WebSocket

from kohakuterrarium.api.asked import Asked
from kohakuterrarium.api.auth.config import AuthConfig
from kohakuterrarium.api.deps import set_service
from kohakuterrarium.api.routes.persistence.lists.open_list import OpenList
from kohakuterrarium.api.ws import changes
from kohakuterrarium.api.ws.changes import Caller, Kind, Watch
from kohakuterrarium.api.ws.sources import PREFS, PROJECTS, RUNS
from kohakuterrarium.session.store.lifecycle.lock import is_open_elsewhere
from kohakuterrarium.studio.identity.ui_prefs import load_prefs, ui_prefs_path
from kohakuterrarium.studio.persistence.live import live_facts
from kohakuterrarium.studio.persistence.projects import projects_path, session_marks
from kohakuterrarium.terrarium.multi_node.own.directory import OwnDirectory
from kohakuterrarium.terrarium.multi_node.own.held_up import unless_held_up
from kohakuterrarium.utils.file import atomic
from kohakuterrarium.utils.timing.found_at import found_at, moment, reading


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


async def test_a_silent_node_that_answers_after_all_is_heard(node):
    """A process that has just started is silent while it loads what it is asked for, and
    so is one for a server that was held up itself; nothing is known that stands in."""

    async def now():
        return node.name

    async def nothing():
        return None

    node.directory.is_silent = lambda: True
    assert await unless_held_up(node.directory, now, nothing) == node.name


@pytest.mark.parametrize(
    "source, path_of, read, before, after",
    [
        (
            PROJECTS,
            projects_path,
            lambda: session_marks(strict=False).to_public(),
            {"projects": [], "sessions": {"a": {"pinned": True}}},
            {"projects": [], "sessions": {"b": {"pinned": True}}},
        ),
        (PREFS, ui_prefs_path, load_prefs, {"theme": "dark"}, {"theme": "light"}),
    ],
    ids=["projects", "prefs"],
)
async def test_a_list_shows_what_a_held_file_said_last_and_is_read_again(
    node, monkeypatch, source, path_of, read, before, after
):
    """What it said last is no news, and not taken for what it says now."""
    file, held, readings = path_of(), False, []
    open_file = Path.open

    def open_if_free(path, *args, **kwargs):
        if held and path == file:
            raise PermissionError(13, "another program has it", str(path))
        return open_file(path, *args, **kwargs)

    async def read_it(_caller, _):
        readings.append(read())
        return readings[-1]

    monkeypatch.setattr(atomic, "PATIENCE_SECONDS", 0)
    monkeypatch.setattr(changes, "SETTLE_SECONDS", 20)
    monkeypatch.setattr(Path, "open", open_if_free)
    monkeypatch.setattr(changes, "KINDS", {"list": Kind(read_it, of=(source,))})
    page = await _window("list")
    # A file that is not there is no reason to read again.
    assert await _beat(page) == [] and len(readings) == 1

    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(json.dumps(before), "utf-8")
    assert await _beat(page) == ["list"]
    file.write_text(json.dumps(after | {"longer": "than before"}), "utf-8")
    held = True
    assert await _beat(page) == [] and readings[-1] == readings[-2]
    held = False
    assert await _beat(page) == ["list"]
    assert readings[-1] == read() != readings[-2]
    done = len(readings)
    assert await _beat(page) == [] and len(readings) == done


async def test_a_list_that_lacks_a_file_is_read_again_when_that_is_worth_it(
    node, monkeypatch
):
    worth_it, done = math.inf, []
    opened = OpenList()

    async def rows():
        done.append(1)
        found_at(math.inf, again_at=worth_it)
        return []

    async def read(_caller, _):
        await opened.refresh(rows)

    monkeypatch.setattr(changes, "KINDS", {"open": Kind(read, of=(PREFS,))})
    for worth_it, readings in ((moment() + 1000, 1), (moment(), 2)):
        done.clear()
        page = await _window("open")
        await _beat(page)
        assert len(done) == readings


async def test_what_a_node_could_not_read_of_a_session_is_asked_again(node):
    async def answer(_operation, *, node):
        return {"g1": {"path": "a", "meta": {}, "unread": unread}}

    node.node_call = answer
    for unread in (True, False):
        with reading() as this:
            await live_facts(node)
        assert (this.again_at < math.inf) == unread


def test_a_lock_that_cannot_be_asked_is_no_answer(tmp_path, monkeypatch):
    monkeypatch.setattr(atomic, "PATIENCE_SECONDS", 0)
    (tmp_path / "a.kohakutr.lock").mkdir()
    seen = []
    for name in ("a.kohakutr", "b.kohakutr"):
        with reading() as this:
            assert not is_open_elsewhere(tmp_path / name)
        seen.append(this.again_at < math.inf)
    assert seen == [True, False]
