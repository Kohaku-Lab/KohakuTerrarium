"""Unit tests for :mod:`kohakuterrarium.api.routes.persistence.viewer`."""

import asyncio
import json
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from kohakuvault import KVault
from fastapi.testclient import TestClient

import kohakuterrarium.session.readonly.live as live_reads
import kohakuterrarium.session.vault.io as vault_io
import kohakuterrarium.studio.persistence.viewer.diff as diff_mod
import kohakuterrarium.studio.persistence.viewer.views as views_mod
from kohakuterrarium.api import session_folders as folders_mod
from kohakuterrarium.session.readonly.live import LiveReadView
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routes.persistence import subagents as subagents_mod
from kohakuterrarium.api.routes.persistence import viewer as viewer_mod
from kohakuterrarium.errors import InvalidRequestError, UnansweredError
from kohakuterrarium.studio.persistence.live import Elsewhere
from kohakuterrarium.studio.persistence.viewer.views import View
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from tests.helpers.loop_witness import LoopWitness


def _live(**stores) -> LocalTerrariumService:
    """An engine whose graphs write to ``stores``."""
    engine = Terrarium()
    engine._session_stores = stores
    return LocalTerrariumService(engine)


def _show(monkeypatch, view, build) -> None:
    """Let ``build`` make the named view."""
    monkeypatch.setitem(views_mod.VIEWS, view, View(build))


def _app() -> FastAPI:
    app = FastAPI()
    app.include_router(viewer_mod.router, prefix="/sessions")
    app.include_router(subagents_mod.router, prefix="/sessions")
    return app


@pytest.fixture
def _patch_resolve(monkeypatch, tmp_path):
    """Patch the path resolver, so that these tests need no session file."""

    def install(*, resolve_returns=tmp_path / "s.kohakutr"):
        monkeypatch.setattr(
            folders_mod, "resolve_session_path", lambda n, *_a, **_k: resolve_returns
        )

    return install


# ── tree ───────────────────────────────────────────────────────


class TestTree:
    def test_session_missing(self, monkeypatch):
        monkeypatch.setattr(
            folders_mod, "resolve_session_path", lambda n, *_a, **_k: None
        )
        client = TestClient(_app())
        resp = client.get("/sessions/ghost/tree")
        assert resp.status_code == 404

    def test_success(self, monkeypatch, _patch_resolve):
        _patch_resolve()
        monkeypatch.setattr(
            viewer_mod,
            "read_view",
            lambda path, view, args: {"nodes": ["n1"], "edges": ["e1"]},
        )
        client = TestClient(_app())
        resp = client.get("/sessions/sess/tree")
        assert resp.status_code == 200
        # Route returns the builder payload verbatim.
        assert resp.json() == {"nodes": ["n1"], "edges": ["e1"]}


# ── summary ────────────────────────────────────────────────────


def _real_session(tmp_path) -> Path:
    """Build a minimal real session file so _run_with_store + the
    per-endpoint ``_build`` closures actually execute."""
    path = tmp_path / "alice.kohakutr"
    s = SessionStore(str(path))
    try:
        s.init_meta("alice", "agent", "/p", "/w", ["alice"])
    finally:
        s.close()
    return path


class TestSummary:
    def test_success(self, monkeypatch, _patch_resolve):
        _patch_resolve()
        monkeypatch.setattr(
            viewer_mod,
            "read_view",
            lambda path, view, args: {"session_name": "x", "turns": 7},
        )
        client = TestClient(_app())
        resp = client.get("/sessions/sess/summary")
        assert resp.status_code == 200
        assert resp.json() == {"session_name": "x", "turns": 7}

    def test_build_closure_runs_against_real_store(self, monkeypatch, tmp_path):
        # Don't stub _run_with_store — let it open the real session and
        # invoke the endpoint's ``_build`` closure, which forwards
        # (store, canonical, agent) to build_summary_payload.
        path = _real_session(tmp_path)
        monkeypatch.setattr(
            folders_mod, "resolve_session_path", lambda n, *_a, **_k: path
        )
        captured = {}

        def _fake_build(store, canonical, agent):
            captured["canonical"] = canonical
            captured["agent"] = agent
            return {"session_name": canonical}

        _show(monkeypatch, "summary", _fake_build)
        resp = TestClient(_app()).get("/sessions/alice/summary?agent=alice")
        assert resp.status_code == 200
        assert resp.json() == {"session_name": "alice"}
        # The closure passed the normalized stem + the agent query param.
        assert captured["canonical"] == "alice"
        assert captured["agent"] == "alice"


# ── persisted sub-agent conversations ───────────────────────────


class TestPersistedSubagents:
    def test_saved_conversation_reads_exact_job(self, monkeypatch, tmp_path):
        path = tmp_path / "subagents.kohakutr"
        store = SessionStore(str(path))
        store.init_meta("subagents", "agent", "/p", "/w", ["parent"])
        store.save_subagent(
            "parent",
            "explore",
            0,
            {
                "job_id": "agent_explore_11111111",
                "task": "first",
                "success": True,
            },
            conv_json='{"messages":[{"role":"assistant","content":"first answer"}]}',
        )
        store.close()
        monkeypatch.setattr(
            folders_mod, "resolve_session_path", lambda n, *_a, **_k: path
        )

        client = TestClient(_app())
        response = client.get(
            "/sessions/subagents/subagents/conversation",
            params={
                "parent": "parent",
                "name": "explore",
                "job_id": "agent_explore_11111111",
            },
        )
        assert response.status_code == 200
        assert response.json()["job_id"] == "agent_explore_11111111"
        assert response.json()["messages"][-1]["content"] == "first answer"

    def test_cluster_legacy_ambiguity_is_not_hidden_by_one_unique_member(
        self, monkeypatch, tmp_path
    ):
        unique_path = tmp_path / "unique.kohakutr"
        unique = SessionStore(str(unique_path))
        unique.init_meta("unique", "agent", "/p", "/w", ["parent"])
        unique.save_subagent(
            "parent",
            "explore",
            0,
            {"task": "unique legacy"},
            conv_json='{"messages":[{"role":"assistant","content":"unique"}]}',
        )
        unique.close()

        ambiguous_path = tmp_path / "ambiguous.kohakutr"
        ambiguous = SessionStore(str(ambiguous_path))
        ambiguous.init_meta("ambiguous", "agent", "/p", "/w", ["parent"])
        for run in (0, 1):
            ambiguous.save_subagent(
                "parent",
                "explore",
                run,
                {"task": f"ambiguous {run}"},
                conv_json=(
                    '{"messages":[{"role":"assistant","content":"ambiguous %d"}]}' % run
                ),
            )
        ambiguous.close()

        async def _members(session_name, service, folders):
            return [("unique", unique_path), ("ambiguous", ambiguous_path)]

        monkeypatch.setattr(subagents_mod, "member_files_or_404", _members)

        response = TestClient(_app()).get(
            "/sessions/cluster/subagents/conversation",
            params={
                "parent": "parent",
                "name": "explore",
                "job_id": "agent_explore_11111111",
            },
        )
        assert response.status_code == 409

    @pytest.mark.parametrize("connected", [True, False], ids=["silent", "away"])
    @pytest.mark.parametrize("has_run", [True, False])
    def test_a_machine_that_cannot_say_hides_no_run_of_its_team(
        self, monkeypatch, tmp_path, connected, has_run
    ):
        paths = {}
        for name in ("at_desk", "here"):
            paths[name] = tmp_path / f"{name}.kohakutr"
            store = SessionStore(str(paths[name]))
            store.init_meta(name, "agent", "/p", "/w", ["parent"])
            if name == "here" and has_run:
                store.save_subagent(
                    "parent",
                    "explore",
                    0,
                    {"job_id": "agent_explore_11111111"},
                    conv_json='{"messages":[{"role":"assistant","content":"done"}]}',
                )
            store.close()

        async def _members(session_name, service, folders):
            return list(paths.items())

        class _Silent:
            async def node_call(self, *args, **kwargs):
                raise UnansweredError("no answer", code="slow", machine="desk")

        def _elsewhere(service, path):
            at_desk = path == paths["at_desk"]
            return Elsewhere("desk", "graph_1", connected) if at_desk else None

        monkeypatch.setattr(subagents_mod, "member_files_or_404", _members)
        monkeypatch.setattr(subagents_mod, "written_elsewhere", _elsewhere)
        app = _app()
        app.dependency_overrides[get_service] = _Silent
        answer = TestClient(app, raise_server_exceptions=False).get(
            "/sessions/team/subagents/conversation",
            params={"parent": "parent", "job_id": "agent_explore_11111111"},
        )
        if has_run:
            assert answer.json()["messages"][-1]["content"] == "done"
        elif connected:
            assert answer.status_code == 500  # The app turns the error into its words.
        else:
            assert (answer.status_code, "desk" in answer.text) == (404, True)

    def test_cluster_duplicate_exact_conflict_is_not_hidden_by_unique_exact_member(
        self, monkeypatch, tmp_path
    ):
        unique_path = tmp_path / "unique-exact.kohakutr"
        unique = SessionStore(str(unique_path))
        unique.init_meta("unique-exact", "agent", "/p", "/w", ["parent"])
        unique.save_subagent(
            "parent",
            "explore",
            0,
            {"job_id": "agent_explore_11111111", "task": "unique"},
            conv_json='{"messages":[{"role":"assistant","content":"unique"}]}',
        )
        unique.close()

        duplicate_path = tmp_path / "duplicate-exact.kohakutr"
        duplicate = SessionStore(str(duplicate_path))
        duplicate.init_meta("duplicate-exact", "terrarium", "/p", "/w", ["a", "b"])
        for parent in ("a", "b"):
            duplicate.save_subagent(
                parent,
                "explore",
                0,
                {"job_id": "agent_explore_11111111", "task": parent},
                conv_json=(
                    '{"messages":[{"role":"assistant","content":"%s"}]}' % parent
                ),
            )
        duplicate.close()

        async def _members(session_name, service, folders):
            return [("unique", unique_path), ("duplicate", duplicate_path)]

        monkeypatch.setattr(subagents_mod, "member_files_or_404", _members)
        response = TestClient(_app()).get(
            "/sessions/cluster/subagents/conversation",
            params={
                "parent": "parent",
                "name": "explore",
                "job_id": "agent_explore_11111111",
            },
        )
        assert response.status_code == 409

    def test_ambiguous_legacy_conversation_returns_conflict(
        self, monkeypatch, tmp_path
    ):
        path = tmp_path / "legacy-subagents.kohakutr"
        store = SessionStore(str(path))
        store.init_meta("legacy", "agent", "/p", "/w", ["parent"])
        for run in (0, 1):
            store.save_subagent(
                "parent",
                "explore",
                run,
                {"task": f"legacy {run}"},
                conv_json=(
                    '{"messages":[{"role":"assistant","content":"legacy %d"}]}' % run
                ),
            )
        store.close()
        monkeypatch.setattr(
            folders_mod, "resolve_session_path", lambda n, *_a, **_k: path
        )

        response = TestClient(_app()).get(
            "/sessions/legacy/subagents/conversation",
            params={
                "parent": "parent",
                "name": "explore",
                "job_id": "agent_explore_11111111",
            },
        )
        assert response.status_code == 409


# ── live-session resolution (graph_id ≠ on-disk file stem) ──────


class TestLiveSessionResolution:
    def test_viewer_and_history_resolve_a_live_graph_id(self, monkeypatch, tmp_path):
        # A live session is addressed by its graph_id, but its autosession
        # file is named by creature_id — so on-disk name resolution misses
        # it. The routes must resolve it from the engine's attached store.
        from kohakuterrarium.api.routes.persistence import history as history_mod

        graph_id = "graph_abcdef123456"
        # Deliberately creature_id-named, NOT the graph_id.
        store_path = tmp_path / "alice_3f2a9c11.kohakutr"
        store = SessionStore(str(store_path))
        store.init_meta("alice", "agent", "/p", "/w", ["alice"])
        store.append_event(
            "alice",
            "turn_token_usage",
            {"prompt_tokens": 10, "completion_tokens": 4},
            turn_index=1,
        )
        store.checkpoint()  # flush + WAL checkpoint so the read store sees it

        service = _live(**{graph_id: store})

        # On-disk name resolution must MISS the graph_id, proving the live
        # lookup is what resolves it.
        monkeypatch.setattr(
            folders_mod, "resolve_session_path", lambda n, *_a, **_k: None
        )
        monkeypatch.setattr(
            folders_mod, "resolve_session_path", lambda n, *_a, **_k: None
        )

        app = FastAPI()
        app.include_router(viewer_mod.router, prefix="/sessions")
        app.include_router(history_mod.router, prefix="/sessions")
        app.dependency_overrides[get_service] = lambda: service
        client = TestClient(app)
        try:
            # Viewer tab (Overview summary) — 200 + real data, not 404.
            summary = client.get(f"/sessions/{graph_id}/summary")
            assert summary.status_code == 200
            assert "alice" in summary.json()["agents"]

            # History index (Overview metadata) — 200, not 404.
            history = client.get(f"/sessions/{graph_id}/history")
            assert history.status_code == 200

            # A genuinely-unknown id still 404s (falls through to on-disk).
            missing = client.get("/sessions/graph_ghost/summary")
            assert missing.status_code == 404
        finally:
            store.close()

    def test_live_viewer_reuses_the_attached_store(self, monkeypatch, tmp_path):
        # THE CI bug (POSIX): a second SessionStore open of the live,
        # actively-written file fails with SQLITE_IOERR. While the
        # session is live, every viewer read — addressed by graph_id OR
        # by the store's file stem — must reuse the engine's open store,
        # so constructing a new store is bombed.
        store_path = tmp_path / "alice_3f2a9c11.kohakutr"
        store = SessionStore(str(store_path))
        store.init_meta("alice", "agent", "/p", "/w", ["alice"])
        store.checkpoint()
        service = _live(graph_live=store)

        def _bomb(*a, **k):
            raise AssertionError("live viewer read must not reopen the session file")

        monkeypatch.setattr(views_mod, "SessionStore", _bomb)
        monkeypatch.setattr(
            folders_mod, "resolve_session_path", lambda n, *_a, **_k: None
        )
        monkeypatch.setattr(diff_mod, "SessionStore", _bomb)

        app = FastAPI()
        app.include_router(viewer_mod.router, prefix="/sessions")
        app.dependency_overrides[get_service] = lambda: service
        client = TestClient(app)
        try:
            for name in ("graph_live", "alice_3f2a9c11"):
                for noun in ("summary", "tree", "turns", "events"):
                    resp = client.get(f"/sessions/{name}/{noun}")
                    assert resp.status_code == 200, (name, noun, resp.text)
                export = client.get(f"/sessions/{name}/export")
                assert export.status_code == 200, (name, export.text)
                # Self-diff while live: both sides reuse the open store.
                diff = client.get(f"/sessions/{name}/diff", params={"other": name})
                assert diff.status_code == 200, (name, diff.text)
                assert diff.json()["identical"] is True
        finally:
            store.close()

    async def test_live_viewer_builder_does_not_block_event_loop(
        self, monkeypatch, tmp_path
    ):
        store_path = tmp_path / "alice_live_view.kohakutr"
        store = SessionStore(str(store_path))
        store.init_meta("alice", "agent", "/p", "/w", ["alice"])
        store.checkpoint()
        service = _live(graph_live=store)

        witness = LoopWitness(asyncio.get_running_loop())

        def observed_summary(*_a, **_k):
            witness.observe()
            return {"agents": ["alice"]}

        _show(monkeypatch, "summary", observed_summary)
        monkeypatch.setattr(
            folders_mod, "resolve_session_path", lambda n, *_a, **_k: store_path
        )
        app = FastAPI()
        app.include_router(viewer_mod.router, prefix="/sessions")
        app.dependency_overrides[get_service] = lambda: service
        try:
            transport = ASGITransport(app=app)
            async with AsyncClient(
                transport=transport, base_url="http://test"
            ) as client:
                resp = await client.get("/sessions/graph_live/summary")
            assert resp.status_code == 200, resp.text
            assert witness.never_blocked, "live viewer builder blocked the loop"
        finally:
            store.close()


@pytest.mark.parametrize("stopped", [False, True])
@pytest.mark.parametrize(
    "route", ["summary", "turns", "timeline", "events", "export?format=jsonl"]
)
async def test_whole_log_reads_of_a_live_session_let_its_writes_through(
    tmp_path, monkeypatch, route, stopped
):
    """A write queued during the read runs before the read ends.

    A session that stops during the read is answered from its saved file.
    """
    path = tmp_path / "graph_live.kohakutr"
    store = SessionStore(path)
    store.init_meta("graph_live", "agent", "/p", "/w", ["alice"])
    for turn in range(1, 30):
        store.append_event(
            "alice", "user_message", {"content": f"q{turn}"}, turn_index=turn
        )
        store.append_event(
            "alice", "token_usage", {"prompt_tokens": turn}, turn_index=turn
        )
    order = []
    read_slice = LiveReadView._read_slice

    def observed(view, *where):
        order.append("slice")
        if len(order) == 1:
            if stopped:
                threading.Thread(target=store.close).start()
                assert _closing(store).wait(5)
            else:
                store.submit(order.append, "write")
        return read_slice(view, *where)

    monkeypatch.setattr(LiveReadView, "_read_slice", observed)
    monkeypatch.setattr(live_reads, "SLICE_SECONDS", 0)
    monkeypatch.setattr(live_reads, "READ_CHUNK", 4)
    monkeypatch.setattr(folders_mod, "resolve_session_path", lambda n, *_a, **_k: path)
    app = _app()
    service = _live(graph_live=store)
    app.dependency_overrides[get_service] = lambda: service
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.get(f"/sessions/graph_live/{route}")
        assert resp.status_code == 200, resp.text
        if stopped:
            assert order == ["slice"]
        else:
            assert order[:3] == ["slice", "write", "slice"]
        if route.startswith("export"):
            assert "q29" in resp.text
        elif route == "events":
            assert resp.json()["count"] == 58
        elif route == "summary":
            assert resp.json()["totals"]["tokens"]["prompt"] == sum(range(1, 30))
        elif route == "turns":
            assert len(resp.json()["turns"]) == 29
    finally:
        await asyncio.to_thread(store.close)


def _closing(store):
    """An event set once ``store`` has begun to close and takes no more work."""
    refused = threading.Event()

    def poll():
        while True:
            try:
                store.submit(int)
            except RuntimeError:
                refused.set()
                return
            time.sleep(0.005)

    threading.Thread(target=poll, daemon=True).start()
    return refused


@pytest.mark.parametrize("live", [False, True])
async def test_cancelled_event_page_retains_worker_store(tmp_path, monkeypatch, live):
    path = tmp_path / "cancel-page.kohakutr"
    store = SessionStore(path)
    store.init_meta("alice", "agent", "/p", "/w", ["alice"])
    for _ in range(5):
        store.append_event("alice", "x", {})
    store.flush()
    if not live:
        store.close(update_status=False)
    service = _live(**({"graph": store} if live else {}))
    loop = asyncio.get_running_loop()
    entered, closing, closed = asyncio.Event(), asyncio.Event(), asyncio.Event()
    release = threading.Event()
    owner, payloads, reads, order = [], [], [], []
    original_read, original_close = KVault.get_many, SessionStore.close

    def read(table, keys, *args, **kwargs):
        if owner and table is owner[0].events.raw.raw and not payloads:
            reads.append(threading.get_ident())
            assert not closed.is_set()
            if len(reads) == 1:
                loop.call_soon_threadsafe(entered.set)
                assert release.wait(5), "event read was not released"
        return original_read(table, keys, *args, **kwargs)

    def close(target, *args, **kwargs):
        if owner and target is owner[0]:
            loop.call_soon_threadsafe(closing.set)
            try:
                return original_close(target, *args, **kwargs)
            finally:
                order.append("closed")
                loop.call_soon_threadsafe(closed.set)
        return original_close(target, *args, **kwargs)

    def build(target, canonical, **args):
        owner.append(target)
        if live:
            assert target is store
        payload = views_mod.build_events_payload(
            target,
            canonical,
            **args,
        )
        payloads.append(payload)
        order.append("built")
        return payload

    def append():
        order.append("append")
        store.append_event("alice", "x", {"content": "after page"})

    monkeypatch.setattr(vault_io, "READ_CHUNK", 1)
    monkeypatch.setattr(KVault, "get_many", read)
    monkeypatch.setattr(SessionStore, "close", close)
    monkeypatch.setitem(views_mod.VIEWS, "events", View(build, whole_log=False))
    args = {
        "agent": "alice",
        "turn_index": None,
        "types": None,
        "from_ts": None,
        "to_ts": None,
        "limit": 2,
        "cursor": None,
    }
    folders = SimpleNamespace(find=lambda _name: path, exact=lambda _name: None)
    task = asyncio.create_task(
        viewer_mod.session_view(service, folders, "graph", "events", args)
    )
    close_task = None
    try:
        await asyncio.wait_for(entered.wait(), timeout=5)
        later = store.submit(append) if live else None
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert not release.is_set()
        assert not closed.is_set()
        assert payloads == []
        if live:
            assert not later.done()
            close_task = asyncio.create_task(
                asyncio.to_thread(store.close, update_status=False)
            )
            await asyncio.wait_for(closing.wait(), timeout=5)
            assert not closed.is_set()
        release.set()
        await asyncio.wait_for(closed.wait(), timeout=5)
        if close_task:
            await close_task
        assert order == (["built", "append", "closed"] if live else ["built", "closed"])
        assert len(reads) == 2
        assert len(set(reads)) == 1
        assert reads[0] != threading.get_ident()
        assert [row["event_id"] for row in payloads[0]["events"]] == [1, 2]
        assert payloads[0]["next_cursor"] == 2
        assert json.loads(json.dumps(payloads[0])) == payloads[0]
    finally:
        release.set()
        await asyncio.gather(task, return_exceptions=True)
        if close_task:
            await close_task
        elif live:
            await asyncio.to_thread(store.close, update_status=False)
        else:
            await asyncio.wait_for(closed.wait(), timeout=5)
    if live:
        reopened = SessionStore(path)
        try:
            assert reopened.get_events("alice")[-1]["content"] == "after page"
        finally:
            reopened.close(update_status=False)


# ── turns ──────────────────────────────────────────────────────


class TestTurns:
    def test_success(self, monkeypatch, _patch_resolve):
        _patch_resolve()
        monkeypatch.setattr(
            viewer_mod,
            "read_view",
            lambda path, view, args: {"turns": [{"index": 0}]},
        )
        client = TestClient(_app())
        resp = client.get("/sessions/sess/turns?limit=10&offset=0")
        assert resp.status_code == 200
        assert resp.json() == {"turns": [{"index": 0}]}

    def test_build_closure_clamps_limit_and_offset(self, monkeypatch, tmp_path):
        # The turns ``_build`` closure clamps limit to [1,1000] and
        # offset to >=0 before handing them to build_turns_payload.
        path = _real_session(tmp_path)
        monkeypatch.setattr(
            folders_mod, "resolve_session_path", lambda n, *_a, **_k: path
        )
        captured = {}

        def _fake_build(store, canonical, **kw):
            captured.update(kw)
            return {"turns": []}

        _show(monkeypatch, "turns", _fake_build)
        resp = TestClient(_app()).get("/sessions/alice/turns?limit=99999&offset=-5")
        assert resp.status_code == 200
        # limit clamped to the 1000 ceiling, offset floored at 0.
        assert captured["limit"] == 1000
        assert captured["offset"] == 0

    def test_cluster_applies_offset_after_member_merge(self, monkeypatch):
        async def _members(_session_name, _service, _folders):
            return [("member-a", Path("/a")), ("member-b", Path("/b"))]

        def _fake_view(path, view, args):
            turns = range(1, 1201) if path.name == "a" else range(1000, 2501)
            rows = [{"turn_index": turn, "tokens_in": 1} for turn in turns]
            page = rows[args["offset"] : args["offset"] + args["limit"]]
            return {"turns": page, "total": len(rows)}

        monkeypatch.setattr(viewer_mod, "member_files_or_404", _members)
        monkeypatch.setattr(viewer_mod, "read_view", _fake_view)

        resp = TestClient(_app()).get(
            "/sessions/cluster/turns?aggregate=true&limit=1000&offset=1000"
        )

        assert resp.status_code == 200
        body = resp.json()
        assert (body["offset"], body["total"]) == (1000, 2500)
        # A turn number that both machines have is one row.
        assert [row["turn_index"] for row in body["turns"]] == [*range(1001, 2001)]
        assert {row["tokens_in"] for row in body["turns"][:200]} == {2}
        assert {row["tokens_in"] for row in body["turns"][200:]} == {1}


# ── export ─────────────────────────────────────────────────────


class TestExport:
    def test_default_md(self, monkeypatch, _patch_resolve):
        _patch_resolve()
        monkeypatch.setattr(
            viewer_mod,
            "read_view",
            lambda path, view, args: {
                "name": "s",
                "content_type": "text/markdown",
                "body": "# session",
            },
        )
        client = TestClient(_app())
        resp = client.get("/sessions/sess/export")
        assert resp.status_code == 200
        # Body + content-type come from the builder; filename uses the
        # normalized session stem with the .md extension.
        assert resp.text == "# session"
        assert resp.headers["content-type"].startswith("text/markdown")
        assert resp.headers["content-disposition"] == 'attachment; filename="s.md"'

    def test_html(self, monkeypatch, _patch_resolve):
        _patch_resolve()
        monkeypatch.setattr(
            viewer_mod,
            "read_view",
            lambda path, view, args: {
                "name": "s",
                "content_type": "text/html",
                "body": "<html></html>",
            },
        )
        client = TestClient(_app())
        resp = client.get("/sessions/sess/export?format=html")
        assert resp.status_code == 200
        assert resp.text == "<html></html>"
        assert resp.headers["content-type"].startswith("text/html")
        assert resp.headers["content-disposition"] == 'attachment; filename="s.html"'

    def test_build_closure_lowercases_format(self, monkeypatch, tmp_path):
        # The export ``_build`` closure forwards a lower-cased format
        # string to build_export.
        path = _real_session(tmp_path)
        monkeypatch.setattr(
            folders_mod, "resolve_session_path", lambda n, *_a, **_k: path
        )
        captured = {}

        def _fake_export(store, canonical, fmt, agent):
            captured["fmt"] = fmt
            return ("application/jsonl", b"{}")

        monkeypatch.setattr(views_mod, "build_export", _fake_export)
        resp = TestClient(_app()).get("/sessions/alice/export?format=JSONL")
        assert resp.status_code == 200
        assert captured["fmt"] == "jsonl"


# ── diff ───────────────────────────────────────────────────────


class TestDiff:
    def test_other_missing(self, monkeypatch, _patch_resolve):
        _patch_resolve()
        # First resolve succeeds; second is None.
        calls = []

        def fake_resolve(name, *_a, **_k):
            calls.append(name)
            if len(calls) == 1:
                return Path("/x/a.kohakutr")
            return None

        monkeypatch.setattr(folders_mod, "resolve_session_path", fake_resolve)
        client = TestClient(_app())
        resp = client.get("/sessions/sess/diff?other=ghost")
        assert resp.status_code == 404

    def test_success(self, monkeypatch, _patch_resolve):
        monkeypatch.setattr(
            folders_mod,
            "resolve_session_path",
            lambda n, *_a, **_k: Path(f"/x/{n}.kohakutr"),
        )
        captured = {}

        def fake_load(path, agent):
            captured[path.stem] = path
            return [{"role": "user", "content": path.stem}], path.stem, "alice"

        monkeypatch.setattr(diff_mod, "_load_messages", fake_load)
        client = TestClient(_app())
        resp = client.get("/sessions/a/diff?other=b")
        assert resp.status_code == 200
        assert resp.json()["identical"] is False
        # Both session names resolved to their paths and passed through.
        assert captured["a"] == Path("/x/a.kohakutr")
        assert captured["b"] == Path("/x/b.kohakutr")

    async def test_live_diff_does_not_block_event_loop(self, monkeypatch, tmp_path):
        store_path = tmp_path / "alice_live_diff.kohakutr"
        store = SessionStore(str(store_path))
        store.init_meta("alice", "agent", "/p", "/w", ["alice"])
        store.checkpoint()
        service = _live(graph_live=store)

        witness = LoopWitness(asyncio.get_running_loop())

        def observed_load(path, agent_arg, live=None):
            witness.observe()
            return [{"role": "user", "content": "hi"}], "graph_live", "alice"

        monkeypatch.setattr(diff_mod, "_load_messages", observed_load)
        app = FastAPI()
        app.include_router(viewer_mod.router, prefix="/sessions")
        app.dependency_overrides[get_service] = lambda: service
        try:
            transport = ASGITransport(app=app)
            async with AsyncClient(
                transport=transport, base_url="http://test"
            ) as client:
                resp = await client.get("/sessions/graph_live/diff?other=graph_live")
            assert resp.status_code == 200, resp.text
            body = resp.json()
            assert body["identical"] is True
            assert body["a"]["total_messages"] == 1
            assert witness.never_blocked, "live diff blocked the loop"
        finally:
            store.close()


# ── events ─────────────────────────────────────────────────────


class TestEvents:
    def test_success(self, monkeypatch, _patch_resolve):
        _patch_resolve()
        monkeypatch.setattr(
            viewer_mod,
            "read_view",
            lambda path, view, args: {"events": [{"type": "text"}]},
        )
        client = TestClient(_app())
        resp = client.get("/sessions/sess/events?limit=5")
        assert resp.status_code == 200
        assert resp.json() == {"events": [{"type": "text"}]}

    def test_build_closure_forwards_filters(self, monkeypatch, tmp_path):
        # The events ``_build`` closure forwards the type / turn / ts
        # filters and clamps limit to build_events_payload.
        path = _real_session(tmp_path)
        monkeypatch.setattr(
            folders_mod, "resolve_session_path", lambda n, *_a, **_k: path
        )
        captured = {}

        def _fake_build(store, canonical, **kw):
            captured.update(kw)
            return {"events": []}

        _show(monkeypatch, "events", _fake_build)
        resp = TestClient(_app()).get(
            "/sessions/alice/events?turn_index=3&types=text&limit=5000"
        )
        assert resp.status_code == 200
        assert captured["turn_index"] == 3
        assert captured["types"] == "text"
        # limit clamped to the 1000 ceiling.
        assert captured["limit"] == 1000


# ── timeline ───────────────────────────────────────────────────


class TestTimeline:
    def test_success(self, monkeypatch, _patch_resolve):
        _patch_resolve()
        monkeypatch.setattr(
            viewer_mod,
            "read_view",
            lambda path, view, args: {"spans": [{"eid": 1}], "count": 1},
        )
        client = TestClient(_app())
        resp = client.get("/sessions/sess/timeline?limit=100")
        assert resp.status_code == 200
        assert resp.json() == {"spans": [{"eid": 1}], "count": 1}

    def test_build_closure_clamps_limit(self, monkeypatch, tmp_path):
        # The timeline ``_build`` closure clamps limit to [1, 50000].
        path = _real_session(tmp_path)
        monkeypatch.setattr(
            folders_mod, "resolve_session_path", lambda n, *_a, **_k: path
        )
        captured = {}

        def _fake_build(store, canonical, **kw):
            captured.update(kw)
            return {"spans": []}

        _show(monkeypatch, "timeline", _fake_build)
        resp = TestClient(_app()).get("/sessions/alice/timeline?limit=999999")
        assert resp.status_code == 200
        assert captured["limit"] == 50000

    def test_real_store_roundtrip(self, monkeypatch, tmp_path):
        # End-to-end against a real session file: spans are projected.
        path = tmp_path / "alice.kohakutr"
        s = SessionStore(str(path))
        try:
            s.init_meta("alice", "agent", "/p", "/w", ["alice"])
            s.append_event("alice", "user_message", {"content": "hi"}, turn_index=1)
            s.flush()
        finally:
            s.close()
        monkeypatch.setattr(
            folders_mod, "resolve_session_path", lambda n, *_a, **_k: path
        )
        resp = TestClient(_app()).get("/sessions/alice/timeline")
        assert resp.status_code == 200
        body = resp.json()
        assert body["count"] == 1
        assert body["spans"][0]["type"] == "user_message"
        assert body["truncated"] is False


# ── read_view ──────────────────────────────────────────────────


def test_a_view_of_a_file_gets_its_name_and_leaves_it_closed(tmp_path, monkeypatch):
    path = _real_session(tmp_path)
    opened = {}

    def build(store, canonical):
        opened["store"] = store
        return {"name": canonical}

    _show(monkeypatch, "summary", build)
    assert views_mod.read_view(path, "summary", {}) == {"name": "alice"}
    assert opened["store"]._closed
    with pytest.raises(InvalidRequestError, match="unknown session view"):
        views_mod.read_view(path, "nothing", {})
