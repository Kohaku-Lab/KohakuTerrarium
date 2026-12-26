"""What is read of a session, saved or running, alone or of a team on several machines."""

import asyncio
import json
import threading
import time
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from httpx import ASGITransport, AsyncClient
from kohakuvault import KVault

import kohakuterrarium.session.readonly.live as live_reads
import kohakuterrarium.session.vault.io as vault_io
import kohakuterrarium.studio.persistence.viewer.views as views_mod
from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routes.persistence import fork, history
from kohakuterrarium.api.routes.persistence.viewer import subagents as subagents_mod
from kohakuterrarium.api.routes.persistence.viewer import viewer as viewer_mod
from kohakuterrarium.errors import UnansweredError
from kohakuterrarium.laboratory._internal.host import HostEngine
from kohakuterrarium.laboratory._internal.transport.inproc import InProcTransport
from kohakuterrarium.laboratory.config import HostConfig
from kohakuterrarium.session.readonly.live import LiveReadView
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.events.flush import EventFlushPipeline
from kohakuterrarium.studio.node.sessions import reading
from kohakuterrarium.studio.persistence.live import Elsewhere
from kohakuterrarium.studio.persistence.viewer.views import View
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.multi_node.service import MultiNodeTerrariumService
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.testing.terrarium import TestTerrariumBuilder

from kohakuterrarium.core.loop.calls import ModelCall
from tests.helpers.machines.node_link import node_under_test

JOB = "agent_explore_11111111"


def _live(**stores) -> LocalTerrariumService:
    """An engine whose graphs write to ``stores``."""
    engine = Terrarium()
    engine._session_stores = stores
    return LocalTerrariumService(engine)


def _app(service=None) -> FastAPI:
    app = FastAPI()
    for module in (viewer_mod, subagents_mod, history, fork):
        app.include_router(module.router, prefix="/sessions")
    app.dependency_overrides[get_service] = lambda: service
    return app


def _store(path, *agents: str) -> SessionStore:
    store = SessionStore(path)
    agents = list(agents or ("alice",))
    store.init_meta(path.name.split(".")[0], "agent", "/p", "/w", agents)
    return store


@pytest.fixture
def folder(tmp_path, monkeypatch):
    """The folder of the sessions."""
    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path))
    return tmp_path


@pytest.fixture
async def team(folder):
    """``team.part(sid, *agents)`` is the copy, here, of the part of one machine."""
    (folder / "mirror").mkdir()
    machines = {"graph_a": "w1", "graph_b": "w2"}
    members = [{"sid": sid, "on_node": node} for sid, node in machines.items()]

    def part(sid, *agents):
        store = _store(folder / "mirror" / f"{sid}.kohakutr", *agents)
        store.meta["cluster_members"] = members
        return store

    host = HostEngine(HostConfig(), InProcTransport())
    client = TestClient(_app(MultiNodeTerrariumService(host=host)))
    yield SimpleNamespace(part=part, client=client)
    await host.stop()


def _run(store, parent: str, run: int, said: str, job: str | None = JOB) -> None:
    """Save what a sub-agent said; without ``job`` as an old KT did."""
    meta = {"task": "t", "success": True} | ({"job_id": job} if job else {})
    store.save_subagent(
        parent, "explore", run, meta, [{"role": "assistant", "content": said}]
    )


def _asked(client, session: str):
    about = {"parent": "parent", "name": "explore", "job_id": JOB}
    return client.get(f"/sessions/{session}/subagents/conversation", params=about)


@pytest.mark.parametrize(
    "runs, status",
    [([("parent", JOB)], 200), ([("parent", None), ("parent", None)], 409)],
    ids=["its job", "two that may be it"],
)
def test_the_conversation_of_a_saved_subagent(folder, runs, status):
    store = _store(folder / "s.kohakutr", "parent")
    for number, (parent, job) in enumerate(runs):
        _run(store, parent, number, f"answer {number}", job)
    store.close()
    answer = _asked(TestClient(_app()), "s")
    assert answer.status_code == status
    if status == 200:
        assert answer.json()["messages"][-1]["content"] == "answer 0"


@pytest.mark.parametrize(
    "other",
    [[("parent", None), ("parent", None)], [("a", JOB), ("b", JOB)]],
    ids=["two without a job", "two with the same job"],
)
def test_a_run_of_one_machine_does_not_hide_that_another_has_two(team, other):
    one = team.part("graph_a", "parent")
    _run(one, "parent", 0, "unique", other[0][1])
    one.close()
    two = team.part("graph_b", "parent", "a", "b")
    for number, (parent, job) in enumerate(other):
        _run(two, parent, number, f"{number}", job)
    two.close()
    assert _asked(team.client, "graph_a").status_code == 409


@pytest.mark.parametrize("connected", [True, False], ids=["silent", "away"])
@pytest.mark.parametrize("has_run", [True, False])
def test_a_machine_that_cannot_say_hides_no_run_of_its_team(
    monkeypatch, tmp_path, connected, has_run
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
                messages=[{"role": "assistant", "content": "done"}],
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
    app = _app(_Silent())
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


def test_a_run_that_two_machines_have_is_not_guessed(team):
    for sid in ("graph_a", "graph_b"):
        store = team.part(sid, "parent")
        _run(store, "parent", 0, f"of {sid}")
        store.close()
    assert _asked(team.client, "graph_a").status_code == 409


def test_a_look_at_a_saved_session_changes_nothing_in_it(folder):
    """One that was cut off still counts as running, and keeps its time."""
    path = folder / "s.kohakutr"
    store = _store(path)
    store.append_event("alice", "user_message", {"content": "hi"}, turn_index=1)
    store.close(update_status=False)
    before = read_session_meta(path)
    assert before["status"] == "running"
    client = TestClient(_app())
    nouns = ["summary", "tree", "turns", "events", "timeline", "exchanges", "export"]
    for noun in (*nouns, "history", "history/alice", "diff?other=s"):
        assert client.get(f"/sessions/s/{noun}").status_code == 200, noun
    assert read_session_meta(path) == before


@pytest.mark.parametrize("noun, rows", [("turns", "turns"), ("events", "events")])
def test_a_page_has_at_least_one_row_and_at_most_a_thousand(folder, noun, rows):
    store = _store(folder / "s.kohakutr")
    for turn in range(1, 1004):
        store.append_event("alice", "user_message", {"content": "q"}, turn_index=turn)
    store.close()
    client = TestClient(_app())
    for asked, given in (("limit=0", 1), ("limit=-5", 1), ("limit=9999", 1000)):
        page = client.get(f"/sessions/s/{noun}?{asked}").json()
        assert len(page[rows]) == given, asked
    if noun == "turns":
        page = client.get("/sessions/s/turns?limit=1&offset=-2").json()
        assert page["turns"][0]["turn_index"] == 1


def test_an_export_is_a_file_of_its_kind(folder):
    store = _store(folder / "s.kohakutr")
    store.append_event("alice", "user_message", {"content": "hi"}, turn_index=1)
    store.close()
    client = TestClient(_app())
    for asked, name, kind in (
        ("", "s.md", "text/markdown"),
        ("?format=HTML", "s.html", "text/html"),
        ("?format=JSONL", "s.jsonl", "application/"),
    ):
        answer = client.get(f"/sessions/s/export{asked}")
        assert answer.headers["content-type"].startswith(kind)
        assert answer.headers["content-disposition"].endswith(f"''{name}")
        assert "hi" in answer.text


def test_a_page_of_the_turns_of_a_team_is_cut_after_they_are_joined(team):
    """A turn number that both machines have is one row."""
    for sid, agent, turns in (("graph_a", "a", (1, 13)), ("graph_b", "b", (10, 26))):
        store = team.part(sid, agent)
        for turn in range(*turns):
            tokens = {"prompt_tokens": 1}
            store.append_event(agent, "token_usage", tokens, turn_index=turn)
        store.close()
    url = "/sessions/graph_b/turns?aggregate=true&limit=10&offset=8"
    page = team.client.get(url).json()
    assert (page["offset"], page["total"]) == (8, 25)
    turns = {row["turn_index"]: row["tokens_in"] for row in page["turns"]}
    assert turns == {turn: 2 if 10 <= turn < 13 else 1 for turn in range(9, 19)}


@pytest.mark.parametrize(
    "url",
    ["alice?paged=false", "alice?limit=0", "root?paged=false&limit=5"],
)
@pytest.mark.parametrize("live", [False, True])
def test_a_history_without_an_end_is_refused(folder, url, live):
    store = _store(folder / "s.kohakutr")
    if not live:
        store.close()
    client = TestClient(_app(_live(graph=store) if live else None))
    answer = client.get(f"/sessions/s/history/{url}")
    store.close()
    assert answer.status_code == 400
    assert "paged" in answer.text or "limit" in answer.text


async def test_a_running_session_is_read_from_its_own_store_off_the_loop(
    folder, monkeypatch
):
    """Opened a second time its file fails on Linux; read on the loop, all wait."""
    store = _store(folder / "alice_3f2a9c11.kohakutr")
    store.append_event("alice", "user_message", {"content": "hi"}, turn_index=1)
    store.checkpoint()
    opened, readers = [], set()
    init, read = SessionStore.__init__, KVault.get_many

    def opens(self, path, *args, **kwargs):
        opened.append(str(path))
        return init(self, path, *args, **kwargs)

    def reads(table, *args, **kwargs):
        readers.add(threading.get_ident())
        return read(table, *args, **kwargs)

    monkeypatch.setattr(SessionStore, "__init__", opens)
    monkeypatch.setattr(KVault, "get_many", reads)
    transport = ASGITransport(app=_app(_live(graph_live=store)))
    nouns = ["summary", "tree", "turns", "events", "timeline", "exchanges", "export"]
    nouns += ["history", "history/alice"]
    try:
        async with AsyncClient(transport=transport, base_url="http://t") as client:
            for name in ("graph_live", "alice_3f2a9c11"):
                for noun in (*nouns, f"diff?other={name}"):
                    answer = await client.get(f"/sessions/{name}/{noun}")
                    assert answer.status_code == 200, (noun, answer.text)
                assert answer.json()["identical"]
                body = {"at_event_id": 1, "name": f"fork-of-{name}"}
                made = await client.post(f"/sessions/{name}/fork", json=body)
                assert made.status_code == 201, made.text
                assert made.json()["fork_point"] == 1
            gone = await client.get("/sessions/graph_ghost/summary")
            assert gone.status_code == 404
    finally:
        await asyncio.to_thread(store.close)
    assert str(store.path) not in opened
    assert readers and threading.get_ident() not in readers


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
    read_slice, flush = LiveReadView._read_slice, EventFlushPipeline.flush

    def slowly(pipeline):
        time.sleep(0.3)
        flush(pipeline)

    def observed(view, *where):
        order.append("slice")
        if len(order) == 1:
            if stopped:
                monkeypatch.setattr(EventFlushPipeline, "flush", slowly)
                threading.Thread(target=store.close).start()
                assert _closing(store).wait(5)
            else:
                store.submit(order.append, "write")
        return read_slice(view, *where)

    monkeypatch.setattr(LiveReadView, "_read_slice", observed)
    monkeypatch.setattr(live_reads, "SLICE_SECONDS", 0)
    monkeypatch.setattr(live_reads, "READ_CHUNK", 4)
    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path))
    app = _app(_live(graph_live=store))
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


@pytest.mark.parametrize("way", ("local", "linked"))
async def test_a_page_of_a_running_session_knows_its_running_jobs(
    monkeypatch, tmp_path, way
):
    """A sub-agent still at work is not shown as interrupted."""
    engine = await TestTerrariumBuilder().with_creature("root").build()
    root = engine.get_creature("root")
    root.agent.model_calls["job_abc"] = ModelCall(
        "job_abc", "subagent", "explore", None
    )
    store = _store(tmp_path / "live.kohakutr")
    engine._session_stores = {root.graph_id: store}
    captured = {}

    def fake_page(store, **kwargs):
        captured.update(kwargs, path=store.path)
        return {"target": kwargs["target"], "events": []}

    monkeypatch.setattr(reading, "history_page_from_store", fake_page)
    async with node_under_test(engine, way) as node:
        page = await node.service.node_call(
            "sessions.history_page",
            {"name": root.graph_id, "target": "root", "limit": 5},
        )
    assert page == {"target": "root", "events": []}
    assert captured["live_job_ids"] == {"job_abc"}
    assert captured["path"] == store.path
    assert (captured["session_name"], captured["limit"]) == ("live", 5)
