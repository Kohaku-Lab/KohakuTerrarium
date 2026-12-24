"""Unit tests for the open-conversation aggregation endpoint."""

import asyncio
import builtins
import io
import os
import threading
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextvars import ContextVar
from types import SimpleNamespace

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from kohakuterrarium.api.deps import get_service, resolve_request_session_dir
from kohakuterrarium.api.routes.persistence import open_sessions, saved
from kohakuterrarium.api.session_folders import SessionFolders
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.llm.profiles.resolve import set_default_model
from kohakuterrarium.session.files import session_key
from kohakuterrarium.session.readonly.view import SessionReadView
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.persistence.live import live_facts
from kohakuterrarium.studio.persistence.session_index import (
    close_session_index,
    get_session_index_default,
    reconcile as reconcile_mod,
)
from kohakuterrarium.studio.sessions import lifecycle
from kohakuterrarium.terrarium.creature.host import Creature
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.testing.terrarium import TestTerrariumBuilder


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


# Not set in the tasks an engine runs in the background.
counting = ContextVar("counting", default=False)


@pytest.fixture
def looks(monkeypatch):
    """Counts what the caller asks the disk while its ``counting`` is set."""
    counts = Counter()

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

    def test_live_row_disappearing_during_snapshot_is_skipped(self, monkeypatch):
        listing = SimpleNamespace(session_id="stopping")
        monkeypatch.setattr(
            open_sessions.lifecycle, "list_sessions", lambda service: [listing]
        )

        def _stopped(service, session_id):
            raise KeyError(session_id)

        monkeypatch.setattr(open_sessions.lifecycle, "get_session", _stopped)
        assert open_sessions._live_rows(SimpleNamespace(), {}) == ([], set(), set())

    def test_folded_live_cluster_suppresses_every_member_mirror(
        self, tmp_path, monkeypatch
    ):
        class _Service:
            pass

        service = _Service()
        primary_path = tmp_path / "primary.kohakutr"
        peer_path = tmp_path / "peer.kohakutr"
        listing = SimpleNamespace(session_id="primary", node_id="worker-1")
        session = SimpleNamespace(
            has_root=False,
            creatures=[{"name": "alpha"}, {"name": "bravo"}],
            name="cluster",
            pwd="",
            created_at="now",
        )
        registry = {
            "primary": {
                "remote_session_path": str(primary_path),
                "conversation_id": "conversation-primary",
            },
            "peer": {
                "remote_session_path": str(peer_path),
                "conversation_id": "conversation-peer",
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
        monkeypatch.setattr(
            open_sessions.lifecycle, "meta_for", lambda _service: registry
        )
        monkeypatch.setattr(
            open_sessions,
            "cluster_groups",
            lambda _service: {"primary": {"primary", "peer"}},
        )

        rows, live_paths, conversation_ids = open_sessions._live_rows(service, {})

        assert len(rows) == 1
        assert live_paths == {
            session_key(primary_path),
            session_key(peer_path),
        }
        assert conversation_ids == {
            "conversation-primary",
            "conversation-peer",
        }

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
            assert by_runtime[session_id]["type"] == "terrarium"
            assert by_runtime[session_id]["last_active"] == "2026-01-02T03:04:05+00:00"
            assert by_runtime[bob_session_id]["id"] == bob_session_id
            assert by_runtime[bob_session_id]["saved_name"] is None
            assert by_runtime[bob_session_id]["config_name"] == "Unsaved chat"
        finally:
            close_session_index()
            engine._session_stores.pop(session_id, None)
            lifecycle.stores_for(service).pop(session_id, None)
            store.close(update_status=False)
            await engine.shutdown()

    def test_route_returns_direct_array_from_request_scoped_directory(self, tmp_path):
        service = LocalTerrariumService(Terrarium())
        _saved_store(
            tmp_path / "open.kohakutr",
            session_id="open",
            conversation_open=True,
        )
        app = FastAPI()
        app.dependency_overrides[get_service] = lambda: service
        app.dependency_overrides[resolve_request_session_dir] = lambda: tmp_path
        app.include_router(open_sessions.router, prefix="/sessions")

        try:
            response = TestClient(app).get("/sessions/open")
            assert response.status_code == 200
            assert isinstance(response.json(), list)
            assert response.json()[0]["saved_name"] == "open"
        finally:
            close_session_index()

    def test_open_and_saved_refresh_share_one_scan(self, tmp_path, monkeypatch):
        service = LocalTerrariumService(Terrarium())
        path = tmp_path / "shared.kohakutr"
        _saved_store(path, session_id="shared", conversation_open=True)
        index = get_session_index_default(tmp_path)
        store = SessionStore(path)
        store.append_event("alice", "user_input", {"content": "fresh"})
        store.close(update_status=False)
        entered = threading.Event()
        overlap = threading.Event()
        release = threading.Event()
        lock = threading.Lock()
        active = 0
        original_read = reconcile_mod.read_entry_from_disk

        def gated_read(path):
            nonlocal active
            with lock:
                active += 1
                if active > 1:
                    overlap.set()
            entered.set()
            try:
                assert release.wait(5)
                return original_read(path)
            finally:
                with lock:
                    active -= 1

        monkeypatch.setattr(reconcile_mod, "read_entry_from_disk", gated_read)
        try:
            with ThreadPoolExecutor(max_workers=2) as pool:
                first = pool.submit(
                    saved._reconcile_guarded, tmp_path, index, full_rescan=True
                )
                try:
                    assert entered.wait(2)
                    second = pool.submit(
                        open_sessions.build_open_session_rows, service, tmp_path, {}
                    )
                    assert not overlap.wait(
                        0.3
                    ), "open-list bypassed the active saved scan"
                finally:
                    release.set()
                first.result(timeout=5)
                rows = second.result(timeout=5)
            assert rows[0]["saved_name"] == "shared"
            assert index.get("shared.kohakutr")["preview"] == "fresh"
        finally:
            release.set()
            close_session_index()

    def test_repeated_reads_reconcile_external_session_changes(self, tmp_path):
        service = LocalTerrariumService(Terrarium())
        app = FastAPI()
        app.dependency_overrides[get_service] = lambda: service
        app.dependency_overrides[resolve_request_session_dir] = lambda: tmp_path
        app.include_router(open_sessions.router, prefix="/sessions")

        try:
            client = TestClient(app)
            assert client.get("/sessions/open").json() == []

            _saved_store(
                tmp_path / "external.kohakutr",
                session_id="external",
                conversation_open=True,
            )

            response = client.get("/sessions/open")
            assert response.status_code == 200
            assert [row["saved_name"] for row in response.json()] == ["external"]
        finally:
            close_session_index()

    def test_end_route_closes_dormant_marker_without_resuming(self, tmp_path):
        path = tmp_path / "dormant.kohakutr"
        _saved_store(
            path,
            session_id="dormant",
            conversation_open=True,
            conversation_id="conversation-dormant",
        )
        service = LocalTerrariumService(Terrarium())
        app = FastAPI()
        app.dependency_overrides[get_service] = lambda: service
        app.dependency_overrides[resolve_request_session_dir] = lambda: tmp_path
        app.include_router(open_sessions.router, prefix="/sessions")

        try:
            client = TestClient(app)
            response = client.post("/sessions/open/conversation-dormant/end")
            assert response.status_code == 200
            assert response.json() == {
                "status": "ended",
                "conversation_id": "conversation-dormant",
                "waiting": [],
            }
            store = SessionStore.open_readonly(path)
            try:
                assert bool(store.meta["conversation_open"]) is False
                assert store.meta["status"] == "completed"
            finally:
                store.close(update_status=False)
            assert client.get("/sessions/open").json() == []
        finally:
            close_session_index()

    def test_end_route_closes_every_saved_cluster_member(self, tmp_path):
        conversation_id = "conversation-cluster"
        members = [
            {"sid": "alpha", "on_node": "worker-1"},
            {"sid": "bravo", "on_node": "worker-2"},
        ]
        paths = [tmp_path / "alpha.kohakutr", tmp_path / "bravo.kohakutr"]
        for sid, path in zip(("alpha", "bravo"), paths, strict=True):
            _saved_store(
                path,
                session_id=sid,
                conversation_open=True,
                conversation_id=conversation_id,
            )
            store = SessionStore(path)
            store.meta["cluster_members"] = members
            store.close(update_status=False)

        service = LocalTerrariumService(Terrarium())
        app = FastAPI()
        app.dependency_overrides[get_service] = lambda: service
        app.dependency_overrides[resolve_request_session_dir] = lambda: tmp_path
        app.include_router(open_sessions.router, prefix="/sessions")

        try:
            client = TestClient(app)
            response = client.post(f"/sessions/open/{conversation_id}/end")
            assert response.status_code == 200
            for path in paths:
                store = SessionStore.open_readonly(path)
                try:
                    assert bool(store.meta["conversation_open"]) is False
                    assert store.meta["status"] == "completed"
                finally:
                    store.close(update_status=False)
            assert client.get("/sessions/open").json() == []
        finally:
            close_session_index()

    async def test_end_route_accepts_unsaved_live_row_id(self, tmp_path, monkeypatch):
        service = LocalTerrariumService(Terrarium())
        row = {
            "id": "runtime-only",
            "conversation_id": None,
            "runtime_id": "runtime-only",
            "saved_name": None,
        }
        monkeypatch.setattr(
            open_sessions,
            "build_open_session_rows",
            lambda _service, _session_dir, _facts: [row],
        )
        ended: list[str] = []

        async def _end_session(_service, runtime_id):
            ended.append(runtime_id)
            return []

        monkeypatch.setattr(open_sessions.lifecycle, "end_session", _end_session)

        response = await open_sessions.end_open_conversation(
            "runtime-only",
            service=service,
            session_dir=tmp_path,
        )

        assert response == {
            "status": "ended",
            "conversation_id": "runtime-only",
            "waiting": [],
        }
        assert ended == ["runtime-only"]

    async def test_end_rejects_conflicting_inflight_resume(self, tmp_path, monkeypatch):
        path = tmp_path / "dormant.kohakutr"
        _saved_store(
            path,
            session_id="dormant",
            conversation_open=True,
            conversation_id="conversation-dormant",
        )
        service = LocalTerrariumService(Terrarium())
        row = {
            "conversation_id": "conversation-dormant",
            "runtime_id": None,
            "saved_name": "dormant",
        }
        monkeypatch.setattr(
            open_sessions,
            "build_open_session_rows",
            lambda _service, _session_dir, _facts: [row],
        )
        started = asyncio.Event()
        release = asyncio.Event()

        async def _resume():
            started.set()
            await release.wait()
            return "resumed"

        task = asyncio.create_task(
            open_sessions.resume_coordinator.run(
                open_sessions.session_coordination_key(path, tmp_path),
                _resume,
                intent="resume:_host",
            )
        )
        await started.wait()
        try:
            with pytest.raises(HTTPException) as exc:
                await open_sessions.end_open_conversation(
                    "conversation-dormant",
                    service=service,
                    session_dir=tmp_path,
                )
            assert exc.value.status_code == 409
        finally:
            release.set()
            assert await task == "resumed"
            close_session_index()
