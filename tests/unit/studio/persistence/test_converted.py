"""What was noted under a session's old file still means it after the conversion."""

from pathlib import Path

import pytest

from kohakuterrarium.session.store.lifecycle.version import FORMAT_VERSION
from kohakuterrarium.studio.node.sessions.open_store import open_store_entry
from kohakuterrarium.studio.persistence.resume.resume import resume_session
from kohakuterrarium.studio.persistence.resume.running import (
    running_session,
    where_running,
)
from kohakuterrarium.studio.persistence.session_index import (
    close_session_index,
    get_session_index_default,
)
from kohakuterrarium.studio.sessions import lifecycle
from kohakuterrarium.studio.sessions.live import live_sessions
from kohakuterrarium.studio.sessions.live.tracking import keep, mark_live, release
from kohakuterrarium.studio.sessions.registry import (
    register_session_meta,
    release_stale_store,
)
from kohakuterrarium.studio.sessions.stop.marks import host_copies

from tests.helpers.managers.gem_life import MONDAY, new_life
from tests.helpers.sessions.old_sessions import start_in_old_format


@pytest.fixture
async def life(tmp_path, monkeypatch):
    life, _ = new_life(tmp_path, monkeypatch, MONDAY)
    await life.begin()
    yield life
    await life.end()
    close_session_index()


@pytest.fixture
async def converted(life, monkeypatch):
    """The old file of a session that has gone on in a new one, and its id."""
    with monkeypatch.context() as older:
        start_in_old_format(older)
        creature = await life.creature("helper", "Mine")
    old = Path(life.engine._session_stores[creature.graph_id].path)
    await lifecycle.stop_session(life.service, creature.graph_id)
    get_session_index_default(old.parent)
    session = await resume_session(life.service, old)
    store = life.engine._session_stores[session.session_id]
    assert store.path == f"{old}-v{FORMAT_VERSION}" and old.exists()
    return old, session.session_id


async def test_the_old_file_finds_the_running_session(life, converted):
    old, session_id = converted
    assert (await running_session(life.service, old)).session_id == session_id
    found = await resume_session(life.service, old)
    assert found.session_id == session_id
    assert open_store_entry(life.engine, life.file_of(_creature(life)))[0] == session_id


async def test_the_list_shows_it_once_as_it_is_now(life, converted):
    old, _ = converted
    shown = get_session_index_default(old.parent).matching()
    rows = [(row["filename"], row["format_version"]) for row in shown]
    assert rows == [(f"{old.name}-v{FORMAT_VERSION}", FORMAT_VERSION)]


async def test_a_worker_is_found_by_the_file_it_was_resumed_from(
    life, converted, monkeypatch
):
    old, session_id = converted
    running = "kohakuterrarium.studio.persistence.resume.running"
    monkeypatch.setattr(f"{running}.running_here", lambda service, path: None)
    monkeypatch.setattr(f"{running}.graph_homes", lambda service: {session_id: "w1"})
    monkeypatch.setattr(life.service, "connected_nodes", lambda: ("w1",), raising=False)
    register_session_meta(life.service, session_id, {"resumed_from": str(old)})
    new = Path(f"{old}-v{FORMAT_VERSION}")
    assert await where_running(life.service, new) == (session_id, "w1")
    other = old.with_name("other.kohakutr")
    assert await where_running(life.service, other) is None


async def test_only_the_file_in_use_is_marked_at_a_stop(life, converted):
    old, session_id = converted
    meta = {session_id: {"resumed_from": str(old)}}
    mirror, new = old.parent / "mirror", Path(f"{old}-v{FORMAT_VERSION}")
    assert host_copies([session_id], meta, mirror) == [new]
    store = life.engine._session_stores[session_id]
    assert host_copies([session_id], meta, mirror, live_store=store) == []


async def test_who_keeps_the_old_file_keeps_the_session(life, converted):
    old, session_id = converted
    store = life.engine._session_stores[session_id]
    paths = [row["path"] for row in live_sessions().rows()]
    assert paths == [store.path]
    keep(str(old), {"kind": "test"})
    assert live_sessions().rows() == []
    assert mark_live(life.engine, session_id, store) is None
    release(str(old))
    assert mark_live(life.engine, session_id, store) is not None


async def test_a_store_left_open_is_closed_by_the_old_file(life, converted):
    old, session_id = converted
    store = life.engine._session_stores[session_id]
    release_stale_store(life.engine, old.with_name("other.kohakutr"))
    assert not store._closed
    await life.engine.stop(_creature(life).creature_id)
    release_stale_store(life.engine, old)
    assert store._closed


def _creature(life):
    return life.engine.list_creatures()[0]
