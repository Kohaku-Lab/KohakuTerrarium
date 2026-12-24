"""Unit tests for ``/api/projects`` and the project fields of the session lists."""

import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from kohakuterrarium.api.deps import get_service, resolve_request_session_dir
from kohakuterrarium.api.routes.persistence import projects, saved
from kohakuterrarium.api.routes.persistence.lists import open_sessions
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.persistence.projects import (
    normalize_path,
    project_id,
    projects_path,
)
from kohakuterrarium.studio.sessions import lifecycle
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.testing.terrarium import TestTerrariumBuilder
from kohakuterrarium.studio.persistence.session_index import close_session_index

pytestmark = pytest.mark.timeout(30)


def _pid(path) -> str:
    return project_id("", normalize_path(str(path), "")[1])


def _make_session(session_dir, name, pwd, *, conversation_open=False, last_active=None):
    store = SessionStore(str(session_dir / f"{name}.kohakutr"))
    try:
        store.init_meta("sid-" + name, "agent", "/cfg.yaml", pwd, ["alice"])
        if last_active is not None:
            store.meta["last_active"] = last_active
        if conversation_open:
            store.set_conversation_open(True)
    finally:
        store.close(update_status=False)


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "cfg"))
    session_dir = tmp_path / "sessions"
    session_dir.mkdir()
    repo = tmp_path / "repo-x"
    (repo / "frontend").mkdir(parents=True)
    other = tmp_path / "other"
    other.mkdir()
    yield {"sessions": session_dir, "repo": repo, "other": other}
    close_session_index()


def _client(session_dir, service=None) -> TestClient:
    service = service or LocalTerrariumService(Terrarium())
    app = FastAPI()
    app.dependency_overrides[get_service] = lambda: service
    app.dependency_overrides[resolve_request_session_dir] = lambda: session_dir
    app.include_router(projects.router, prefix="/api/projects")
    app.include_router(open_sessions.router, prefix="/api/sessions")
    app.include_router(saved.router, prefix="/api/sessions")
    return TestClient(app)


def _seed(env):
    _make_session(env["sessions"], "s-root", str(env["repo"]))
    _make_session(env["sessions"], "s-front", str(env["repo"] / "frontend"))
    _make_session(env["sessions"], "s-other", str(env["other"]))
    _make_session(env["sessions"], "s-none", "")


class TestListRoute:
    def test_lists_found_projects_with_counts(self, env):
        _seed(env)
        body = _client(env["sessions"]).get("/api/projects").json()
        by_path = {p["path"]: p for p in body["projects"]}
        assert sorted(by_path) == sorted([str(env["repo"]), str(env["other"])])
        repo = by_path[str(env["repo"])]
        assert repo["id"] == _pid(env["repo"])
        assert (repo["session_count"], repo["running_count"]) == (2, 0)
        assert (repo["saved"], repo["exists"], repo["node"]) == (False, True, None)
        assert repo["last_active"]
        assert body["unassigned"]["session_count"] == 1
        assert body["unassigned"]["running_count"] == 0
        assert set(repo) == {
            "id",
            "path",
            "node",
            "name",
            "above",
            "pinned",
            "hidden",
            "saved",
            "exists",
            "session_count",
            "running_count",
            "last_active",
        }

    async def test_running_sessions_count_toward_their_project(self, env):
        engine = await TestTerrariumBuilder().with_creature("alice").build()
        service = LocalTerrariumService(engine)
        graph_id = engine.get_creature("alice").graph_id
        lifecycle.meta_for(service)[graph_id] = {
            "name": "live chat",
            "pwd": str(env["repo"] / "frontend"),
        }
        try:
            _make_session(env["sessions"], "s-root", str(env["repo"]))
            client = _client(env["sessions"], service)
            body = client.get("/api/projects").json()
            repo = body["projects"][0]
            assert (repo["path"], repo["running_count"]) == (str(env["repo"]), 1)
            rows = client.get("/api/sessions/open").json()
            live = [row for row in rows if row["is_live"]]
            assert live[0]["project"] == {
                "id": repo["id"],
                "name": "repo-x",
                "above": "",
            }
        finally:
            await engine.shutdown()


class TestMutationRoutes:
    def test_add_rename_reset_and_forget(self, env):
        _seed(env)
        client = _client(env["sessions"])
        created = client.post(
            "/api/projects", json={"path": str(env["repo"]), "name": "Repo X"}
        )
        assert created.status_code == 200
        project = created.json()
        assert (project["name"], project["saved"], project["session_count"]) == (
            "Repo X",
            True,
            2,
        )
        again = client.post("/api/projects", json={"path": str(env["repo"]) + "/"})
        assert again.json()["id"] == project["id"]
        assert again.json()["name"] == "Repo X"

        reset = client.patch(f"/api/projects/{project['id']}", json={"name": None})
        assert reset.json()["name"] == "repo-x"

        forgotten = client.delete(f"/api/projects/{project['id']}")
        assert forgotten.json() == {"status": "forgotten", "id": project["id"]}
        listed = client.get("/api/projects").json()["projects"]
        assert {p["id"]: p["saved"] for p in listed}[project["id"]] is False

    def test_add_remote_project(self, env):
        client = _client(env["sessions"])
        body = client.post(
            "/api/projects", json={"path": "/srv/app", "node": "w1", "name": None}
        ).json()
        assert (body["node"], body["exists"], body["name"]) == ("w1", None, "app")

    def test_session_order_freezes_activity_then_keeps_manual_order(self, env):
        folder, repo = env["sessions"], env["repo"]
        for name, path, day in (
            ("z-root", repo, 2),
            ("a-child", repo / "frontend", 2),
            ("older", repo, 1),
            ("outside", env["other"], 3),
        ):
            _make_session(folder, name, str(path), last_active=f"2026-01-0{day}")
        pid = _pid(repo)
        client = _client(folder)
        url = f"/api/projects/{pid}/session-order"
        assert not projects_path().exists()
        frozen = client.get(url)
        assert frozen.status_code == 200
        assert frozen.json() == {"order": ["a-child", "z-root", "older"]}
        (record,) = json.loads(projects_path().read_text())["projects"]
        assert record["id"] == pid
        assert record["session_order"] == frozen.json()["order"]
        assert not record.get("discovered")

        store = SessionStore(str(folder / "older.kohakutr"))
        try:
            store.meta["last_active"] = "2026-01-09"
        finally:
            store.close(update_status=False)
        close_session_index()
        listing = client.get(f"/api/sessions?project={pid}&sort=last_active&order=desc")
        assert listing.json()["sessions"][0]["name"] == "older"
        mtime = projects_path().stat().st_mtime_ns
        assert client.get(url).json() == frozen.json()
        assert projects_path().stat().st_mtime_ns == mtime

        updated = client.put(
            url, json={"order": ["older", "outside", "pending", "older", "a-child"]}
        )
        assert updated.status_code == 200
        assert updated.json() == {"order": ["older", "outside", "pending", "a-child"]}
        assert client.get(url).json() == updated.json()
        assert (
            json.loads(projects_path().read_text())["projects"][0]["session_order"]
            == updated.json()["order"]
        )

    def test_session_order_validates_put_and_recovers_legacy_values(self, env):
        folder, repo = env["sessions"], env["repo"]
        _make_session(folder, "s1", str(repo))
        client = _client(folder)
        project_url = f"/api/projects/{_pid(repo)}"
        assert client.patch(project_url, json={"name": "Repo"}).status_code == 200
        url = f"{project_url}/session-order"
        path = projects_path()
        document = json.loads(path.read_text(encoding="utf-8"))
        (record,) = document["projects"]
        record["session_order"] = {"s1": 0}
        path.write_text(json.dumps(document), encoding="utf-8")

        assert client.get(url).json() == {"order": ["s1"]}
        assert json.loads(path.read_bytes())["projects"][0]["session_order"] == ["s1"]
        frozen = path.read_bytes()
        for bad_order in (["s1", 4], [None], [""], ["x" * 256], ["s1"] * 10_001):
            assert client.put(url, json={"order": bad_order}).status_code == 422
        assert path.read_bytes() == frozen

        record["session_order"] = [4, "s1", None, {"name": "s2"}, "pending"]
        path.write_text(json.dumps(document), encoding="utf-8")
        legacy = path.read_bytes()
        assert client.get(url).json() == {"order": ["s1", "pending"]}
        assert path.read_bytes() == legacy


def test_what_cannot_be_changed_is_refused_and_writes_nothing(env):
    _seed(env)
    client = _client(env["sessions"])
    found, order = _pid(env["repo"]), "/api/projects/p_nope/session-order"
    for method, url, json_, status in (
        ("PATCH", "/api/projects/p_nope", {}, 404),
        ("DELETE", "/api/projects/p_nope", None, 404),
        ("GET", order, None, 404),
        ("PUT", order, {"order": []}, 404),
        # Found by its sessions only, so there is nothing to forget.
        ("DELETE", f"/api/projects/{found}", None, 404),
        ("PATCH", f"/api/projects/{found}", {"pinned": None}, 422),
        ("POST", "/api/projects", {"path": str(env["repo"] / "nope")}, 400),
    ):
        answer = client.request(method, url, json=json_)
        assert answer.status_code == status, (method, url, answer.text)
    assert not projects_path().exists()


class TestSessionListProjectFields:
    def test_rows_carry_project_and_filter_by_it(self, env):
        _seed(env)
        client = _client(env["sessions"])
        pid = _pid(env["repo"])
        client.patch(f"/api/projects/{pid}", json={"name": "Repo X"})

        everything = client.get("/api/sessions?limit=50").json()
        refs = {row["name"]: row["project"] for row in everything["sessions"]}
        assert refs["s-root"] == {"id": pid, "name": "Repo X", "above": ""}
        assert refs["s-front"] == {"id": pid, "name": "Repo X", "above": ""}
        assert refs["s-other"]["id"] == _pid(env["other"])
        assert refs["s-none"] is None

        only_repo = client.get(f"/api/sessions?project={pid}&sort=name&order=asc")
        assert [r["name"] for r in only_repo.json()["sessions"]] == [
            "s-front",
            "s-root",
        ]
        assert only_repo.json()["total"] == 2

        unassigned = client.get("/api/sessions?project=none").json()
        assert [r["name"] for r in unassigned["sessions"]] == ["s-none"]

        unknown = client.get("/api/sessions?project=p_nope").json()
        assert (unknown["sessions"], unknown["total"]) == ([], 0)

    def test_corrupt_projects_file_does_not_break_session_lists(self, env):
        _seed(env)
        _make_session(
            env["sessions"], "dormant", str(env["repo"]), conversation_open=True
        )
        projects_path().parent.mkdir(parents=True, exist_ok=True)
        projects_path().write_text("{oops")
        client = _client(env["sessions"])
        listed = client.get("/api/sessions?limit=50")
        assert listed.status_code == 200
        refs = {row["name"]: row["project"] for row in listed.json()["sessions"]}
        repo = {"id": _pid(env["repo"]), "name": "repo-x", "above": ""}
        assert refs["s-front"] == repo
        open_rows = client.get("/api/sessions/open")
        assert open_rows.status_code == 200
        assert open_rows.json()[0]["project"]["id"] == _pid(env["repo"])
        assert client.get("/api/projects").status_code == 500
        assert projects_path().read_text() == "{oops"
