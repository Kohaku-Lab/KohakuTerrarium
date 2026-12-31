"""The list of open conversations: those that run and those that wait to go on."""

import asyncio
import builtins
import io
import os
import random
from collections import Counter
from contextvars import ContextVar
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from kohakuterrarium.api.caller.session_folders import SessionFolders
from kohakuterrarium.api.deps import get_service, resolve_request_session_dir
from kohakuterrarium.api.routes.persistence.lists import open_sessions
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.core.jobs.job import JobState, JobStatus, JobType
from kohakuterrarium.laboratory._internal.host import HostEngine
from kohakuterrarium.laboratory._internal.transport.inproc import InProcTransport
from kohakuterrarium.laboratory.config import HostConfig
from kohakuterrarium.llm.profiles.resolve import set_default_model
from kohakuterrarium.session.files import session_key
from kohakuterrarium.session.readonly.view import SessionReadView
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.vault.held import writes
from kohakuterrarium.studio.persistence.live import live_facts
from kohakuterrarium.studio.persistence.session_index import (
    close_session_index,
)
from kohakuterrarium.studio.sessions import lifecycle
from kohakuterrarium.studio.sessions.live.tracking import kept_files, release
from kohakuterrarium.terrarium.creature.host import Creature
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.graph.topology import (
    add_creature,
    create_graph,
    remove_creature,
)
from kohakuterrarium.terrarium.guest.seat import take_seat
from kohakuterrarium.terrarium.multi_node.away.absent import know_away
from kohakuterrarium.terrarium.multi_node.away.removed_creatures import (
    RemovedCreature,
)
from kohakuterrarium.terrarium.multi_node.record import HostRecord, record_of
from kohakuterrarium.terrarium.multi_node.service import MultiNodeTerrariumService
from kohakuterrarium.terrarium.service.dto import CreatureInfo
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.terrarium.session.joined_name import write_name
from kohakuterrarium.testing.terrarium import TestTerrariumBuilder
from tests.helpers.system.meanwhile import meanwhile


def _saved_store(
    path,
    *,
    session_id: str,
    status: str = "paused",
    conversation_open: bool | None,
    config_type: str = "agent",
    terrarium_name: str | None = None,
    conversation_id: str | None = None,
):
    store = SessionStore(path)
    store.init_meta(
        session_id,
        config_type,
        "/cfg",
        str(path.parent),
        ["root", "worker"] if config_type == "terrarium" else ["alice"],
        terrarium_name=terrarium_name,
    )
    store.update_status(status)
    if conversation_id is not None:
        store.meta["conversation_id"] = conversation_id
    if conversation_open is None:
        store.meta.delete("conversation_open")
    else:
        store.set_conversation_open(conversation_open)
    store.close(update_status=False)


def _last_active(path) -> str:
    store = SessionStore.open_readonly(path)
    try:
        return store.load_meta()["last_active"]
    finally:
        store.close(update_status=False)


# Not set in the tasks an engine runs in the background.
counting = ContextVar("counting", default=False)


@pytest.fixture
def looks(monkeypatch):
    """Counts what the caller asks the disk while its ``counting`` is set."""
    # The list looks at each session that a Gems of this process keeps, of other tests too.
    for path, _by in kept_files():
        release(str(path))
    counts = Counter()
    # Once a second at most an open session looks whether its file is still the same; how
    # many do so in one reading depends on when they were opened.
    monkeypatch.setattr(writes, "_LOOK_SECONDS", 600)

    def counted(owner, name, label=None):
        real = getattr(owner, name)

        def call(*args, **kwargs):
            if counting.get():
                counts[label or name] += 1
            return real(*args, **kwargs)

        monkeypatch.setattr(owner, name, call)

    for name in ("stat", "scandir", "mkdir", "open"):
        counted(os, name)
    for name in ("isdir", "exists", "realpath"):
        counted(os.path, name)
    counted(builtins, "open", "read")
    counted(io, "open", "read")
    counted(SessionReadView, "__init__", "session file")
    return counts


async def _running(tmp_path, count):
    """An engine with ``count`` running sessions, none with a model."""
    engine = Terrarium(session_dir=tmp_path / "sessions")
    for number in range(count):
        await engine.add_creature(
            AgentConfig(name=f"a{number}", system_prompt="x"), pwd=str(tmp_path)
        )
    return engine


async def _looks_of_one_reading(tmp_path, looks, count):
    engine = await _running(tmp_path, count)
    service = LocalTerrariumService(engine)
    folder = tmp_path / "sessions"

    async def read():
        return open_sessions.build_open_rows_with_projects(
            service, SessionFolders(folder), await live_facts(service)
        )

    try:
        assert len(await read()) == count
        looks.clear()
        token = counting.set(True)
        await read()
        counting.reset(token)
        return dict(looks)
    finally:
        close_session_index()
        await engine.shutdown()


async def test_reading_the_list_costs_the_same_for_one_running_session_and_for_many(
    tmp_path, looks
):
    (tmp_path / "one").mkdir()
    (tmp_path / "many").mkdir()
    one = await _looks_of_one_reading(tmp_path / "one", looks, 1)
    many = await _looks_of_one_reading(tmp_path / "many", looks, 8)
    assert many == one
    assert "session file" not in many
    assert sum(many.values()) <= 60, many


async def test_a_model_chosen_by_another_process_is_in_the_next_reading(tmp_path):
    engine = await _running(tmp_path, 2)
    service = LocalTerrariumService(engine)

    async def names():
        rows = open_sessions.build_open_session_rows(
            service, tmp_path / "sessions", await live_facts(service)
        )
        return {creature["llm_name"] for row in rows for creature in row["creatures"]}

    try:
        assert await names() == {""}
        set_default_model("openrouter/mimo-v2.6-pro")
        assert await names() == {"openrouter/mimo-v2.6-pro"}
    finally:
        close_session_index()
        await engine.shutdown()


# Where KT looks at what runs.
LIVE = ("api", "core", "external", "modules", "studio", "terrarium")


def _here(engine, guest):
    """What comes and goes in a session of this computer, and whether it is there now."""
    graph, agent = engine.get_graph(guest.graph_id), engine.list_creatures()[0].agent
    channels = engine._environments[graph.graph_id].shared_channels
    jobs, state, who = agent.executor.job_store, engine._topology, guest.creature_id
    agent.registry.set_tool_enabled("edit", False)

    def member(there):
        if there:
            add_creature(state, who, graph_id=graph.graph_id, guest=True)
            engine._creatures[who] = guest
        else:
            del engine._creatures[who]
            remove_creature(state, who, split=False)

    def session(there):
        create_graph(state, "new") if there else state.graphs.pop("new")

    def job(there):
        if there:
            jobs.register(JobStatus("job", JobType.TOOL, "bash", JobState.DONE))
        else:
            jobs.forget("job")

    def channel(there):
        channels.get_or_create("news") if there else channels.remove("news")

    def tool(there):
        agent.registry.set_tool_enabled("bash", not there)

    now_there = {member: True}
    return now_there | dict.fromkeys((session, job, channel, tool), False)


def _elsewhere(service, graph_id):
    """What comes and goes with other machines, and whether it is there now."""
    record, notes = record_of(service), record_of(service).removed_creatures
    far = CreatureInfo("digger", "digger", "z-far", True, True, None, (), ())
    link = frozenset({("_host", graph_id), ("quarry", "z-far")})
    lifecycle.meta_for(service)["y-ridge"] = {"on_node": "ridge", "name": "climber"}

    def note(name):
        return RemovedCreature(name, frozenset(), name, "quarry", "p", f"z-{name}")

    def team(there):
        if there:
            know_away(service, "quarry", 1.0, "p", {"z-far": [far]}, {link: 1})
        else:
            record.forget(["z-far"])
            del record.left["quarry"], record.creatures["quarry"]

    def machine(there):
        if there:
            service._remotes["ridge"] = service.local
        else:
            del service._remotes["ridge"]

    def removal(there):
        notes.add(note("imp")) if there else notes.forget(["z-imp"])

    notes.add(note("elf"))
    machine(True), team(True)
    return {machine: True, team: True, removal: False}


@pytest.mark.parametrize("machines", [1, 3])
async def test_the_list_comes_whatever_changes_while_a_thread_reads_it(
    tmp_path, machines
):
    """Else it would be a 500 whenever something comes or goes just then: a creature,
    a session, a job, a channel, a machine."""
    engine = await _running(tmp_path, 1)
    graph_id = engine.list_graphs()[0].graph_id
    guest = await take_seat(engine, graph_id, guest_id="guest", name="claude")
    service, changes = LocalTerrariumService(engine), _here(engine, guest)
    if machines > 1:
        host = HostEngine(HostConfig(), InProcTransport())
        service = MultiNodeTerrariumService(host=host, engine=engine)
        changes |= _elsewhere(service, graph_id)
    folders, facts = SessionFolders(tmp_path / "sessions"), await live_facts(service)
    chance = random.Random(1)

    def read_while(one, there):
        """Read the list while ``one`` changes at every other step, as chance has it."""
        now = there

        def change():
            nonlocal now
            if chance.random() < 0.5:
                now = not now
                one(now)

        with meanwhile(change, *LIVE):
            rows = open_sessions.build_open_rows_with_projects(service, folders, facts)
        if now != there:
            one(there)
        assert graph_id in {row["runtime_id"] for row in rows}

    try:
        for one, there in list(changes.items()) * 10:
            read_while(one, there)
    finally:
        close_session_index()
        await engine.shutdown()


async def test_a_session_that_comes_back_is_never_listed_twice(tmp_path, monkeypatch):
    """Whenever the facts were asked for, and whenever the list is made of them."""
    folder = tmp_path / "sessions"
    engine = await _running(tmp_path, 1)
    await engine.shutdown()
    (saved_file,) = folder.glob("*.kohakutr")
    saved_file = saved_file.rename(folder / "of_another_name.kohakutr")
    engine = Terrarium(session_dir=folder)
    service = LocalTerrariumService(engine)
    started, go_on = asyncio.Event(), asyncio.Event()
    start = Creature.start

    async def start_and_wait(creature):
        await start(creature)
        started.set()
        await go_on.wait()

    monkeypatch.setattr(Creature, "start", start_and_wait)

    def names(facts):
        rows = open_sessions.build_open_session_rows(service, folder, facts)
        return [row["saved_name"] for row in rows]

    once = ["of_another_name"]
    try:
        before = await live_facts(service)
        assert names(before) == once
        coming = asyncio.create_task(engine.adopt_session(saved_file))
        await started.wait()
        between = await live_facts(service)
        assert (names(before), names(between)) == (once, once)
        go_on.set()
        await coming
        assert (names(before), names(between)) == (once, once)
        (row,) = open_sessions.build_open_session_rows(
            service, folder, await live_facts(service)
        )
        assert (row["saved_name"], row["is_live"]) == ("of_another_name", True)
    finally:
        go_on.set()
        close_session_index()
        await engine.shutdown()


class TestOpenSessions:
    def test_saved_rows_require_explicit_open_marker_and_nonterminal_status(
        self, tmp_path
    ):
        service = LocalTerrariumService(Terrarium())
        _saved_store(
            tmp_path / "legacy.kohakutr",
            session_id="legacy",
            conversation_open=None,
        )
        _saved_store(
            tmp_path / "open-team.kohakutr",
            session_id="open-team",
            conversation_open=True,
            config_type="terrarium",
            terrarium_name="Pvpn",
        )
        _saved_store(
            tmp_path / "ended.kohakutr",
            session_id="ended",
            status="completed",
            conversation_open=True,
        )
        store = SessionStore(tmp_path / "open-team.kohakutr")
        store.meta["name"] = "Renamed team"
        store.close(update_status=False)

        try:
            rows = open_sessions.build_open_session_rows(service, tmp_path, {})
            assert len(rows) == 1
            assert rows[0]["id"] == rows[0]["conversation_id"]
            assert rows[0]["id"] != "open-team"
            assert rows[0]["saved_name"] == "open-team"
            assert rows[0]["config_name"] == "Pvpn"
            assert rows[0]["title"] == "Renamed team"
            assert rows[0]["type"] == "terrarium"
            assert rows[0]["is_live"] is False
        finally:
            close_session_index()

    def test_a_session_that_stops_meanwhile_is_left_out(self, tmp_path, monkeypatch):
        listing = SimpleNamespace(session_id="stopping")
        monkeypatch.setattr(
            open_sessions.lifecycle, "list_sessions", lambda service: [listing]
        )

        def _stopped(service, session_id):
            raise KeyError(session_id)

        monkeypatch.setattr(open_sessions.lifecycle, "get_session", _stopped)
        service = LocalTerrariumService(Terrarium())
        assert open_sessions.build_open_session_rows(service, tmp_path, {}) == []
        close_session_index()

    def test_folded_live_cluster_suppresses_every_member_mirror(
        self, tmp_path, monkeypatch
    ):
        class _Service:
            _cluster_links = {
                frozenset({("worker-1", "primary"), ("worker-2", "second")})
            }

            def connected_nodes(self):
                return {"worker-1", "worker-2"}

        service = _Service()
        primary_path = tmp_path / "primary.kohakutr"
        peer_path = tmp_path / "peer.kohakutr"
        listing = SimpleNamespace(session_id="primary", node_id="worker-2")
        session = SimpleNamespace(
            has_root=False,
            creatures=[{"name": "alpha"}, {"name": "bravo"}],
            name="cluster",
            pwd="/two",
            created_at="now",
        )
        registry = {
            "primary": {
                "remote_session_path": str(primary_path),
                "conversation_id": "conversation-primary",
                "on_node": "worker-1",
                "pwd": "/one",
                "created_at": "2026-01-02",
            },
            "second": {
                "remote_session_path": str(peer_path),
                "conversation_id": "conversation-peer",
                "on_node": "worker-2",
                "pwd": "/two",
                "created_at": "2026-01-01",
            },
        }
        monkeypatch.setattr(
            open_sessions.lifecycle, "list_sessions", lambda _service: [listing]
        )
        monkeypatch.setattr(
            open_sessions.lifecycle,
            "get_session",
            lambda _service, _session_id: session,
        )
        lifecycle.meta_for(service).update(registry)

        rows, live_paths, conversation_ids = open_sessions._live_rows(service, {})

        # Found by its first session, and in the place of the one that began first.
        [row] = rows
        assert (row["saved_name"], row["conversation_id"]) == (
            "primary",
            "conversation-primary",
        )
        assert (row["node_id"], row["pwd"]) == ("worker-2", "/two")
        assert live_paths == {
            session_key(primary_path),
            session_key(peer_path),
        }
        assert conversation_ids == {
            "conversation-primary",
            "conversation-peer",
        }

    def test_a_team_was_active_when_a_part_on_another_machine_was(
        self, tmp_path, monkeypatch
    ):
        """The list would tell a team by its part at home alone: its hour, and nobody away."""
        far = tmp_path / "mirror" / "far.kohakutr"
        far.parent.mkdir()
        _saved_store(far, session_id="far", conversation_open=True)
        service = SimpleNamespace(
            _cluster_links={frozenset({("_host", "home"), ("quarry", "far")})},
            mirror=SimpleNamespace(path_of=lambda sid: far.with_stem(sid)),
            connected_nodes=set,
            _record=HostRecord(away={"digger": ("quarry", "far")}),
        )
        long_ago = "2020-01-01T00:00:00+00:00"
        monkeypatch.setattr(
            lifecycle,
            "list_sessions",
            # A team is listed by its smallest id, also while that part is away.
            lambda _: [SimpleNamespace(session_id="far", node_id="_host")],
        )
        session = SimpleNamespace(
            has_root=False, creatures=[], name="", pwd="", created_at=long_ago
        )
        monkeypatch.setattr(lifecycle, "get_session", lambda *_: session)
        monkeypatch.setattr(open_sessions, "home_member", lambda *_: "home")
        rows = open_sessions.build_open_session_rows(
            service, tmp_path, {"home": {"meta": {"last_active": long_ago}}}
        )
        (running,) = [row for row in rows if row["is_live"]]
        assert running["last_active"] == _last_active(far)
        assert running["parts_away"] == ["quarry"]

    async def test_live_store_wins_over_its_saved_index_row(self, tmp_path):
        engine = await (
            TestTerrariumBuilder()
            .with_creature("alice")
            .with_creature("bob")
            .with_separate_graphs()
            .build()
        )
        service = LocalTerrariumService(engine)
        creature = engine.get_creature("alice")
        session_id = creature.graph_id
        path = tmp_path / "active.kohakutr"
        store = SessionStore(path)
        store.init_meta(session_id, "terrarium", "/cfg", str(tmp_path), ["alice"])
        store.meta["last_active"] = "2026-01-02T03:04:05+00:00"
        store.meta["summary"] = {"text": "Sorting the mail", "source": "llm"}
        store.append_event("alice", "user_input", {"content": "Sort my mail"})
        engine._session_stores[session_id] = store
        lifecycle.stores_for(service)[session_id] = store
        lifecycle.meta_for(service)[session_id] = {
            "name": "Active chat",
            "pwd": str(tmp_path),
        }
        bob_session_id = engine.get_creature("bob").graph_id
        lifecycle.meta_for(service)[bob_session_id] = {
            "name": "Unsaved chat",
            "pwd": str(tmp_path),
        }

        try:
            rows = open_sessions.build_open_session_rows(
                service, tmp_path, await live_facts(service)
            )
            assert len(rows) == 2
            by_runtime = {row["runtime_id"]: row for row in rows}
            assert by_runtime[session_id]["id"] == store.meta["conversation_id"]
            assert (
                by_runtime[session_id]["conversation_id"]
                == store.meta["conversation_id"]
            )
            assert by_runtime[session_id]["saved_name"] == "active"
            assert by_runtime[session_id]["config_name"] == "Active chat"
            assert by_runtime[session_id]["is_live"] is True
            assert by_runtime[session_id]["summary"] == "Sorting the mail"
            assert by_runtime[bob_session_id]["summary"] == ""
            assert by_runtime[session_id]["type"] == "terrarium"
            assert by_runtime[session_id]["last_active"] == "2026-01-02T03:04:05+00:00"
            assert by_runtime[bob_session_id]["id"] == bob_session_id
            assert by_runtime[bob_session_id]["saved_name"] is None
            assert by_runtime[bob_session_id]["config_name"] == "Unsaved chat"

            # Its file has another name than the graph, and tells what was said first.
            assert by_runtime[session_id]["preview"] == "Sort my mail"
            for title in ("Mail", ""):
                write_name(store.meta, title, chosen=bool(title))
                rows = open_sessions.build_open_session_rows(
                    service, tmp_path, await live_facts(service)
                )
                shown = {row["runtime_id"]: row["title"] for row in rows}
                assert shown[session_id] == title
        finally:
            close_session_index()
            engine._session_stores.pop(session_id, None)
            lifecycle.stores_for(service).pop(session_id, None)
            store.close(update_status=False)
            await engine.shutdown()


@pytest.fixture
def ended(tmp_path):
    """``ended.end(id)`` asks to end a conversation, ``ended.rows()`` reads the list."""
    service = LocalTerrariumService(Terrarium())
    app = FastAPI()
    app.dependency_overrides[get_service] = lambda: service
    app.dependency_overrides[resolve_request_session_dir] = lambda: tmp_path
    app.include_router(open_sessions.router, prefix="/sessions")
    client = TestClient(app)
    yield SimpleNamespace(
        app=app,
        end=lambda talk: client.post(f"/sessions/open/{talk}/end"),
        rows=lambda: [r["saved_name"] for r in client.get("/sessions/open").json()],
    )
    close_session_index()


@pytest.mark.parametrize("parts", [("alone",), ("alpha", "bravo")])
def test_a_conversation_that_does_not_run_is_ended_in_all_its_files(
    tmp_path, ended, parts
):
    """The list reads what was written since it was last asked for."""
    assert ended.rows() == []
    for name in parts:
        path = tmp_path / f"{name}.kohakutr"
        _saved_store(
            path, session_id=name, conversation_open=True, conversation_id="talk"
        )
        if len(parts) > 1:
            store = SessionStore(path)
            team = [{"sid": sid, "on_node": f"of-{sid}"} for sid in parts]
            store.meta["cluster_members"] = team
            store.close(update_status=False)
    assert ended.rows()
    answer = ended.end("talk")
    assert answer.status_code == 200, answer.text
    assert answer.json()["waiting"] == []
    for name in parts:
        store = SessionStore.open_readonly(tmp_path / f"{name}.kohakutr")
        assert bool(store.meta["conversation_open"]) is False
        assert store.meta["status"] == "completed"
        store.close(update_status=False)
    assert ended.rows() == []
