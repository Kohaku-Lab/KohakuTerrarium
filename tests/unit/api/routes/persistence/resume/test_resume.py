"""A session resumed on this computer: its folders, its progress and its failures."""

import asyncio
from collections.abc import Callable
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from httpx import ASGITransport, AsyncClient

from kohakuterrarium.api.app import create_app
from kohakuterrarium.api.deps import (
    get_present_service,
    get_service_factory,
    resolve_request_session_dir,
)
from kohakuterrarium.api.routes.persistence.resume import coordinator as coordinator_mod
from kohakuterrarium.api.routes.persistence.resume import here as here_mod
from kohakuterrarium.api.routes.persistence.resume import resume as resume_mod
from kohakuterrarium.bootstrap import agent_init as _agent_init
from kohakuterrarium.bootstrap import llm as _bootstrap_llm
from kohakuterrarium.core.config.load import AgentConfig
from kohakuterrarium.core.config.serde import pack_agent_config
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.sessions import lifecycle
from kohakuterrarium.terrarium.drive.config import DriveRuntimeConfig
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.graph.manifest import MANIFEST_KEY
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.testing.llm import ScriptedLLM
from kohakuterrarium.utils.progress import report_progress


@pytest.fixture(autouse=True)
def _folder(tmp_path, monkeypatch):
    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path))


def _no_engine():
    pytest.fail("an engine was started for it")


def _app(folder: Path, service=None, factory: Callable | None = None) -> FastAPI:
    app = FastAPI()
    app.state.lab_mode = "standalone"
    factory = factory or (lambda: service)
    app.dependency_overrides[get_service_factory] = lambda: factory
    app.dependency_overrides[resolve_request_session_dir] = lambda: folder
    app.include_router(resume_mod.router, prefix="/sessions")
    return app


def _write_workspace_session(path: Path, valid_pwd: Path, missing_pwd: Path) -> None:
    store = SessionStore(path)
    store.init_meta("saved", "terrarium", "", str(valid_pwd), ["alice", "bob"])
    store.meta[MANIFEST_KEY] = {
        "kind": "kohakuterrarium.live_graph",
        "version": 1,
        "revision": 4,
        "graph_id": "graph-saved",
        "creatures": [
            {
                "creature_id": creature_id,
                "name": name,
                "config_snapshot": pack_agent_config(AgentConfig(name=name)),
                "source_ref": f"@pack/{name}",
                "pwd": str(pwd),
                "is_privileged": name == "alice",
                "parent_creature_id": None,
            }
            for creature_id, name, pwd in (
                ("alice-id", "alice", valid_pwd),
                ("bob-id", "bob", missing_pwd),
            )
        ],
        "channels": [],
        "listen": [],
        "send": [],
    }
    store.close(update_status=False)


@pytest.mark.parametrize(
    "failure, status",
    [
        (None, 200),
        (ValueError("no such model"), 400),
        (FileNotFoundError("no recipe"), 404),
    ],
)
async def test_a_long_resume_tells_how_far_it_is_and_how_it_ended(
    tmp_path, monkeypatch, failure, status
):
    """Asked for again it is the same resume; who wants another folder gets its session."""
    _write_workspace_session(tmp_path / "big.kohakutr", tmp_path, tmp_path)
    monkeypatch.setattr(coordinator_mod, "GRACE_SECONDS", 0.05)
    release, resumes = asyncio.Event(), []
    resume = here_mod.studio_resume

    async def slow(service, path, **options):
        resumes.append(path.name)
        await asyncio.to_thread(report_progress, "migrating", 3, 9)
        await release.wait()
        if failure:
            raise failure
        return await resume(service, path, **options)

    monkeypatch.setattr(here_mod, "studio_resume", slow)
    engine = Terrarium()
    service = LocalTerrariumService(engine)
    app = _app(tmp_path, service)
    app.dependency_overrides[get_present_service] = lambda: service
    url = "/sessions/big/resume"
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        started = await client.post(url, params={"wait": "false"})
        assert started.status_code == 202, started.text
        running = started.json()
        read = {"operation": running["operation"]}
        while running["phase"] == "starting":
            running = (await client.post(url, params=read)).json()
        shown = [running[key] for key in ("status", "phase", "done", "total")]
        assert shown == ["running", "migrating", 3, 9]
        again = await client.post(url, params={"wait": "false"})
        assert again.json()["operation"] == running["operation"]
        if not failure:
            other = {"pwd": str(tmp_path / "other"), "missing_images": "error"}
            elsewhere = asyncio.create_task(client.post(url, json=other))
        assert (await client.post(url, params=read)).status_code == 202

        release.set()
        while (await client.post(url, params=read)).status_code == 202:
            await asyncio.sleep(0)
        # Its end can be read more than once.
        for _ in range(2):
            ended = await client.post(url, params=read)
            assert ended.status_code == status, ended.text
            if failure:
                assert str(failure) in ended.json()["detail"]
            else:
                [graph] = engine.list_graphs()
                assert ended.json()["instance_id"] == graph.graph_id
        if not failure:
            second = (await elsewhere).json()
            assert second["already_running"] is True
            assert second["instance_id"] == graph.graph_id
        assert len(resumes) == 1
        unknown = await client.post(url, params={"operation": "nope"})
        assert unknown.status_code == 404
    await engine.shutdown()


async def test_a_session_that_runs_is_the_answer_as_it_is(tmp_path):
    async with Terrarium(session_dir=str(tmp_path)) as engine:
        service = LocalTerrariumService(engine)
        session = await lifecycle.start_creature(
            service, config=AgentConfig(name="alice")
        )
        path = Path(engine._session_stores[session.session_id].path)
        app = _app(tmp_path, service)
        app.dependency_overrides[get_present_service] = lambda: service
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://kt") as http:
            # Another machine, folder or window asks for the same session.
            for body in ({}, {"pwd": str(tmp_path / "other")}, {"on_node": "w1"}):
                answer = await http.post(f"/sessions/{path.stem}/resume", json=body)
                assert answer.status_code == 200, answer.text
                told = answer.json()
                assert told["already_running"] is True
                assert told["instance_id"] == session.session_id
                assert (told["type"], told["on_node"]) == ("agent", "_host")
        assert engine.list_graphs()[0].graph_id == session.session_id
        assert len(engine.list_graphs()) == 1


def test_a_missing_folder_is_told_and_replaced_before_an_engine_starts(tmp_path):
    replacement = tmp_path / "replacement"
    replacement.mkdir()
    path = tmp_path / "saved.kohakutr"
    _write_workspace_session(path, tmp_path, tmp_path / "missing")
    client = TestClient(_app(tmp_path, factory=_no_engine))
    ask = "/sessions/saved/resume/preflight"
    told = client.post(ask).json()
    assert told["ready"] is False
    assert told["gaps"][0]["creature_ids"] == ["bob-id"]
    refused = client.post("/sessions/saved/resume")
    assert refused.status_code == 409
    assert refused.json()["detail"]["code"] == "unresolved"

    chosen = {"workspace_overrides": {"bob-id": str(replacement)}}
    told = client.post(ask, json=chosen).json()
    assert told["ready"] is True
    folders = {one["creature_id"]: one["saved_pwd"] for one in told["members"]}
    assert folders == {"alice-id": str(tmp_path), "bob-id": str(replacement)}
    # Asking changed nothing; one that was left half moved is not touched again.
    assert client.post(ask).json()["ready"] is False
    store = SessionStore(path)
    store.meta["workspace_resume_state"] = {"status": "partial_dirty"}
    store.close(update_status=False)
    dirty = client.post(ask)
    assert dirty.status_code == 409
    assert dirty.json()["detail"]["code"] == "stale_manifest"


def test_legacy_replacement_survives_resume_stop_preflight(monkeypatch, tmp_path):
    """A relocated legacy session upgrades once, then retains its identity."""
    old_pwd = tmp_path / "deleted-workspace"
    replacement = tmp_path / "relocated"
    replacement.mkdir()
    path = tmp_path / "saved.kohakutr"
    store = SessionStore(path)
    store.init_meta(
        "saved",
        "agent",
        "",
        str(old_pwd),
        ["alice"],
        config_snapshot=pack_agent_config(AgentConfig(name="alice")),
    )
    store.close(update_status=False)

    def scripted_provider(*_args, **_kwargs):
        return ScriptedLLM(["ok"])

    monkeypatch.setattr(_bootstrap_llm, "create_llm_provider", scripted_provider)
    monkeypatch.setattr(_agent_init, "create_llm_provider", scripted_provider)

    engine = Terrarium(drive_config=DriveRuntimeConfig(enabled=False))
    service = LocalTerrariumService(engine)
    with TestClient(_app(tmp_path, service)) as client:
        initial = client.post("/sessions/saved/resume/preflight")
        assert initial.status_code == 200
        assert initial.json()["legacy"] is True
        assert initial.json()["ready"] is False

        resumed = client.post(
            "/sessions/saved/resume",
            json={"pwd": str(replacement)},
        )
        assert resumed.status_code == 200, resumed.text
        sid = resumed.json()["instance_id"]
        cid = engine.list_creatures()[0].creature_id

        client.portal.call(lifecycle.stop_session, service, sid)

        second = client.post("/sessions/saved/resume/preflight")
        assert second.status_code == 200
        # Else its creatures would get other ids at the next resume.
        assert second.json()["legacy"] is False
        assert second.json()["ready"] is True
        assert {
            member["creature_id"]: member["saved_pwd"]
            for member in second.json()["members"]
        } == {cid: str(replacement.resolve())}

        again = client.post("/sessions/saved/resume")
        assert again.status_code == 200, again.text
        assert again.json()["instance_id"] == sid
        creature = engine.get_creature(cid)
        assert creature.graph_id == sid
        assert Path(creature.agent.executor._working_dir) == replacement.resolve()
        client.portal.call(lifecycle.stop_session, service, sid)
        client.portal.call(engine.shutdown)

    reopened = SessionStore(path)
    try:
        assert reopened.load_meta()["pwd"] == str(replacement.resolve())
        manifest = reopened.load_meta()[MANIFEST_KEY]
        assert manifest["graph_id"] == sid
        assert [member["creature_id"] for member in manifest["creatures"]] == [cid]
        assert manifest["creatures"][0]["pwd"] == str(replacement.resolve())
    finally:
        reopened.close(update_status=False)


@pytest.mark.parametrize("nodes", [None, ("_host",)], ids=["no workers", "away"])
def test_a_machine_that_is_not_there_is_not_found(tmp_path, nodes):
    _write_workspace_session(tmp_path / "saved.kohakutr", tmp_path, tmp_path)
    service = LocalTerrariumService(Terrarium())
    if nodes is not None:
        service.host, service.connected_nodes = object(), lambda: nodes
    client = TestClient(_app(tmp_path, service))
    answer = client.post("/sessions/saved/resume", json={"on_node": "w1"})
    assert answer.status_code == 404


@pytest.mark.parametrize("content", [b"only some words " * 300, b""])
def test_a_file_that_holds_no_session_is_named_with_the_reason(
    tmp_path, monkeypatch, content
):
    """On the whole server: the others are listed, and this one says what is wrong."""
    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path))
    _write_workspace_session(tmp_path / "good.kohakutr", tmp_path, tmp_path)
    (tmp_path / "notes.kohakutr").write_bytes(content)
    with TestClient(create_app(), raise_server_exceptions=False) as client:
        listed = client.get("/api/sessions?refresh=true")
        assert "good" in [row["name"] for row in listed.json()["sessions"]]
        for asked in ("resume/preflight", "resume"):
            answer = client.post(f"/api/sessions/notes/{asked}", json={})
            assert answer.status_code == 409, answer.text
            assert "notes.kohakutr" in answer.json()["detail"]
    assert (tmp_path / "notes.kohakutr").read_bytes() == content
