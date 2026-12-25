"""The progress socket of an index build, and the job behind it."""

import json
import threading
import time

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from kohakuterrarium.api.answers.errors import kt_error_handler
from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routes import jobs
from kohakuterrarium.api.caller.session_folders import (
    SessionFolders,
    get_session_folders,
)
from kohakuterrarium.api.ws import search_build
from kohakuterrarium.errors import KTError
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.node.sessions import searching
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from tests.helpers.machines.node_link import remote_service


class _Build:
    """Stands in for the build of an index and stops where the test says."""

    def __init__(self):
        self.calls = []
        self.started = threading.Event()
        self.go_on = threading.Event()
        self.error = None

    def __call__(self, path, *, progress, **options):
        self.calls.append((path.name, options))
        progress({"phase": "scan", "percent": 0})
        self.started.set()
        assert self.go_on.wait(10)
        progress({"phase": "write", "percent": 100})
        if self.error is not None:
            raise self.error
        return {"stats": {"blocks": 1}, "indexed_per_agent": {"alice": {"blocks": 1}}}


@pytest.fixture
def build(monkeypatch):
    found = _Build()
    found.go_on.set()
    monkeypatch.setattr(searching, "build_index", found)
    return found


@pytest.fixture(params=["local", "host"])
def client(request, tmp_path):
    """A server with its own engine, or a host with a worker."""
    for name in ("alice", "bob"):
        store = SessionStore(tmp_path / f"{name}.kohakutr")
        store.init_meta(name, "agent", "", "", [name])
        store.close()
    local = request.param == "local"
    service = LocalTerrariumService(Terrarium()) if local else remote_service()
    app = FastAPI()
    app.add_exception_handler(KTError, kt_error_handler)
    app.include_router(search_build.router)
    app.include_router(jobs.router, prefix="/api/jobs")
    app.dependency_overrides[get_service] = lambda: service
    app.dependency_overrides[get_session_folders] = lambda: SessionFolders(tmp_path)
    with TestClient(app) as found:
        yield found


def _frames(client, name="alice", query=""):
    """Every frame up to the one with a ``status``."""
    frames = []
    with client.websocket_connect(f"/ws/sessions/{name}/search/build{query}") as ws:
        while not frames or "status" not in frames[-1]:
            frames.append(ws.receive_json())
        with pytest.raises(WebSocketDisconnect):
            ws.receive_text()
    return frames


def test_progress_comes_before_the_result(client, build):
    query = "?embedder=model2vec&model=m&dimensions=64&force=true"
    frames = _frames(client, query=query)
    assert frames[-2]["percent"] == 100
    job_id = frames[-1].pop("job_id")
    assert frames[-1] == {
        "status": "ok",
        "error": None,
        "stats": {"blocks": 1},
        "indexed_per_agent": {"alice": {"blocks": 1}},
    }
    options = {"provider": "model2vec", "model": "m", "dimensions": 64, "force": True}
    assert build.calls == [("alice.kohakutr", options)]
    job = client.get(f"/api/jobs/{job_id}").json()
    assert (job["state"], job["result"]["stats"]) == ("done", {"blocks": 1})
    assert job["progress"] == {"phase": "write", "percent": 100}


def test_a_failure_names_its_cause_and_the_session_may_be_built_again(client, build):
    build.error = RuntimeError("no such model")
    failed = _frames(client)[-1]
    assert (failed["status"], failed["error"]) == ("failed", "no such model")
    job = client.get(f"/api/jobs/{failed['job_id']}").json()
    assert (job["state"], job["error"]) == ("failed", "no such model")
    build.error = None
    assert _frames(client)[-1]["status"] == "ok"
    assert _frames(client, "ghost")[-1]["error"] == "Session not found: ghost"


def test_a_build_goes_on_without_its_reader_and_keeps_others_out(client, build):
    build.go_on.clear()
    with client.websocket_connect("/ws/sessions/alice/search/build") as ws:
        first = json.loads(ws.receive_text())
        assert (first["phase"], first["percent"]) == ("scan", 0)
    second = _frames(client)[-1]
    assert second["status"] == "failed" and "already running" in second["error"]
    build.go_on.set()
    assert _frames(client, "bob")[-1]["status"] == "ok"
    job = client.get(f"/api/jobs/{first['job_id']}?seen={99}&wait=5").json()
    assert (job["state"], job["result"]["stats"]) == ("done", {"blocks": 1})
    assert _frames(client)[-1]["status"] == "ok"
    assert [name for name, _ in build.calls].count("alice.kohakutr") == 2


def test_a_cancelled_build_stops_and_frees_the_session(client, build):
    build.go_on.clear()
    with client.websocket_connect("/ws/sessions/alice/search/build") as ws:
        job_id = ws.receive_json()["job_id"]
        assert client.delete(f"/api/jobs/{job_id}").json()["state"] == "cancelled"
        assert ws.receive_json()["status"] == "cancelled"
    # The thread is still at work, so its file is not free yet.
    assert "already running" in _frames(client)[-1]["error"]
    build.go_on.set()
    deadline = time.monotonic() + 5
    while (last := _frames(client)[-1])["status"] != "ok":
        assert time.monotonic() < deadline, last
    assert client.get(f"/api/jobs/{job_id}").json()["state"] == "cancelled"


def test_an_unknown_job_is_not_found(client):
    for job_id in ("_host.nothing", "w9.nothing", "nothing"):
        assert client.get(f"/api/jobs/{job_id}").status_code == 404
        assert client.delete(f"/api/jobs/{job_id}").status_code == 404
