"""A stop that fails half way leaves a session that is open and can be stopped again."""

import asyncio

import pytest

from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.node.sessions import stopping
from kohakuterrarium.studio.persistence.session_index import (
    close_session_index,
    open_session_index,
)
from kohakuterrarium.studio.sessions import index_hooks, lifecycle
from kohakuterrarium.studio.sessions.stop import remote as stop
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.testing.terrarium import TestTerrariumBuilder

# Whether the conversation is open, and the status.
RUNS, PAUSED, ENDED = (True, "running"), (True, "paused"), (False, "completed")


def _save(path, session_id):
    store = SessionStore(path)
    store.init_meta(session_id, "agent", "/cfg", str(path.parent), ["alice"])
    return store


def _mark(path):
    store = SessionStore.open_readonly(path)
    try:
        return bool(store.meta["conversation_open"]), store.meta["status"]
    finally:
        store.close(update_status=False)


@pytest.fixture
async def here(tmp_path):
    """A session of this computer, its id, its file and the copy it was resumed from."""
    engine = await TestTerrariumBuilder().with_creature("alice").build()
    service = LocalTerrariumService(engine)
    session_id = engine.get_creature("alice").graph_id
    live, copy = tmp_path / "live.kohakutr", tmp_path / "copy.kohakutr"
    store = _save(live, session_id)
    engine._session_stores[session_id] = store
    lifecycle.stores_for(service)[session_id] = store
    _save(copy, session_id).close(update_status=False)
    known = {"name": "alice", "resumed_from": str(copy)}
    lifecycle.meta_for(service)[session_id] = known
    index_hooks.attach(session_id, store)
    yield service, session_id, (live, copy)
    await engine.shutdown()
    index_hooks.detach(session_id)
    close_session_index()


@pytest.mark.parametrize("ends, mark", [(False, PAUSED), (True, ENDED)])
async def test_every_file_says_how_the_session_stopped(here, ends, mark):
    service, session_id, files = here
    await stopping.stop_session(service, session_id=session_id, end_conversation=ends)
    assert [_mark(file) for file in files] == [mark, mark]
    listed = open_session_index(files[0].parent).get(files[0].name)
    assert (listed["conversation_open"], listed["status"]) == mark


@pytest.mark.parametrize("error", [RuntimeError, asyncio.CancelledError])
async def test_no_file_says_ended_when_the_end_fails(here, monkeypatch, error):
    service, session_id, files = here

    async def fail(*_args):
        raise error("teardown failed")

    monkeypatch.setattr(stopping, "unload_session_graph", fail)
    with pytest.raises(error, match="teardown failed"):
        await stopping.stop_session(
            service, session_id=session_id, end_conversation=True
        )
    assert [_mark(file) for file in files] == [RUNS, RUNS]
    assert session_id in lifecycle.meta_for(service)


class _Workers:
    """A service whose sessions run on two workers, which hold their files.

    ``fails`` has the error of a request by its kind and worker. Nobody can read what
    creatures run there.
    """

    local = None

    def __init__(self, *teams):
        self._host = self
        self._cluster_links = {frozenset(team) for team in teams}
        self.fails = {}
        self.connected = ("worker-1", "worker-2")
        self.running = {sid for team in teams for _node, sid in team}
        self.marks = dict.fromkeys(self.running, RUNS)
        self.known = {
            sid: {
                "on_node": node,
                "creature_ids": [f"{sid}-1"],
                "remote_session_path": sid,
            }
            for team in teams
            for node, sid in team
        }

    def connected_nodes(self):
        return self.connected

    async def list_creatures(self, **_which):
        raise RuntimeError("the workers do not list their creatures")

    async def request(self, *, to_node, type, body, **_options):
        if error := self.fails.get((type, to_node)):
            raise error
        if type == "set_lifecycle":
            mark = body["conversation_open"], body["status"]
            self.marks[body["session_path"]] = mark
        else:
            self.running.discard(body["graph_id"])
        return {"ok": True}

    async def end(self, session_id, mirror_dir):
        await stop.stop_session(
            self,
            session_id,
            meta=self.known,
            mirror_dir=mirror_dir,
            end_conversation=True,
        )


TEAM = (("worker-1", "a"), ("worker-2", "b"))
OTHER = (("worker-1", "c"), ("worker-2", "d"))


async def test_the_copy_here_says_that_the_session_of_a_worker_ended(tmp_path):
    service = _Workers((("worker-1", "a"),))
    copy = tmp_path / "a.kohakutr"
    _save(copy, "a").close(update_status=False)
    await service.end("a", tmp_path)
    assert (_mark(copy), service.marks["a"]) == (ENDED, ENDED)
    assert not service.running and not service.known


async def test_a_session_whose_machine_is_away_is_not_said_to_have_stopped(tmp_path):
    service = _Workers((("worker-1", "a"),))
    service.connected = ("worker-2",)
    with pytest.raises(KeyError, match="worker-1"):
        await service.end("a", tmp_path)
    assert service.running == set(service.known) == {"a"}


async def test_a_team_runs_on_whole_when_one_file_cannot_be_marked(tmp_path):
    service = _Workers(TEAM)
    service.fails["set_lifecycle", "worker-2"] = RuntimeError("no room")
    with pytest.raises(RuntimeError, match="no room"):
        await service.end("a", tmp_path)
    assert service.marks == {"a": RUNS, "b": RUNS}
    assert service.running == set(service.known) == {"a", "b"}


@pytest.mark.parametrize("error", [RuntimeError, asyncio.CancelledError])
async def test_a_team_that_stopped_in_part_is_known_until_the_next_try(tmp_path, error):
    """The answer may be lost and not the work, so the files go on saying it ended."""
    stopped, other = frozenset(TEAM), frozenset(OTHER)
    service = _Workers(TEAM, OTHER)
    service._cluster_link_refs = {stopped: 2, other: 1}
    service._cross_subs = {
        ("worker-2", "worker-1", "a", "chat"): frozenset({"b"}),
        ("worker-2", "worker-1", "c", "chat"): frozenset({"d"}),
    }
    service.fails["unload", "worker-2"] = error("worker-2 is gone")
    with pytest.raises(error, match="worker-2 is gone"):
        await service.end("b", tmp_path)
    assert service.marks == {"a": ENDED, "b": ENDED, "c": RUNS, "d": RUNS}
    assert {"a", "b"} <= service.known.keys()
    assert service._cluster_links == {stopped, other}

    service.fails.clear()
    await service.end("b", tmp_path)
    assert service.running == set(service.known) == {"c", "d"}
    assert service._cluster_links == {other}
    assert service._cluster_link_refs == {other: 1}
    assert service._cross_subs == {("worker-2", "worker-1", "c", "chat"): {"d"}}


@pytest.mark.parametrize(
    "known",
    [
        {},
        {"on_node": ""},
        {"on_node": "", "creature_ids": ["b-1"]},
        {"on_node": "worker-2"},
    ],
)
async def test_a_member_that_cannot_be_stopped_is_told_before_any_other_stops(
    tmp_path, known
):
    service = _Workers(TEAM)
    service.known["b"] = known
    with pytest.raises(RuntimeError, match="'?b'?"):
        await service.end("a", tmp_path)
    assert service.marks == {"a": RUNS, "b": RUNS} and service.running == {"a", "b"}
