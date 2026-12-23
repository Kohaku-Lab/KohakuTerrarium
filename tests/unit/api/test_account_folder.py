"""Every account has a work folder and an open Studio project of its own."""

import errno
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from kohakuterrarium.api.account_folder import account_folder, start_folder
from kohakuterrarium.api.app import create_app
from kohakuterrarium.api.auth.config import AuthConfig
from kohakuterrarium.api.auth.db import (
    _reset_migration_state_for_tests,
    connection,
    ensure_migrated,
)
from kohakuterrarium.api.auth.engine_pool import EnginePool, user_is_admin
from kohakuterrarium.api.auth.tokens import create_token
from kohakuterrarium.api.auth.users import create_user
from kohakuterrarium.api.deps import set_service
from kohakuterrarium.api.routes.catalog import _deps as catalog_deps
from kohakuterrarium.packages import locations
from kohakuterrarium.studio.attach.workspace import files as workspace_files

ROUNDS = 4
ANN, BEN, BOSS = 1, 2, 3
CONFIG = "name: probe\nsystem_prompt: hi\ninput: {type: none}\noutput: {type: stdout}\n"
RECIPE = "terrarium:\n  name: team\n  creatures:\n    - name: probe\n      base_config: ./probe\n"
INFO = "/api/configs/server-info"


@pytest.fixture
def host(tmp_path, monkeypatch):
    """Two users and an administrator on a server that works in ``server``."""
    root = tmp_path / "config"
    for name in ("config/packages", "server", "other", "probe", "one", "two"):
        (tmp_path / name).mkdir(parents=True)
    (tmp_path / "probe" / "config.yaml").write_text(CONFIG, "utf-8")
    (tmp_path / "terrarium.yaml").write_text(RECIPE, "utf-8")
    monkeypatch.setenv("KT_CONFIG_DIR", str(root))
    for name in ("KT_AUTH_DB", "KT_SESSION_DIR"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.chdir(tmp_path / "server")
    monkeypatch.setattr(locations, "PACKAGES_DIR", root / "packages")
    monkeypatch.setattr(locations, "PROJECT_DIR", None)
    _reset_migration_state_for_tests()
    ensure_migrated()
    set_service(None)
    with connection() as conn:
        create_user(conn, "ann", "x", bcrypt_rounds=ROUNDS)
        create_user(conn, "ben", "x", bcrypt_rounds=ROUNDS)
        create_user(conn, "boss", "x", role="admin", bcrypt_rounds=ROUNDS)
    yield SimpleNamespace(
        root=root,
        top=tmp_path,
        server=tmp_path / "server",
        work=lambda user: root / "users" / str(user) / "work",
    )
    for owner in (None, ANN, BEN, BOSS):
        catalog_deps.set_workspace(None, owner)
    set_service(None)
    _reset_migration_state_for_tests()


def _app(mode="required"):
    app = create_app()
    app.state.engine_pool = EnginePool(max_active=4, admin_resolver=user_is_admin)
    app.state.auth_config = AuthConfig(multi_user=mode, bcrypt_rounds=ROUNDS)
    return app


def _as(app, user_id: int | None) -> TestClient:
    client = TestClient(app)
    if user_id is not None:
        with connection() as conn:
            token, _row = create_token(conn, user_id, "test")
        client.headers["Authorization"] = f"Bearer {token}"
    return client


def _working_dirs(client, answer) -> set[Path]:
    assert answer.status_code == 200, answer.text
    sid = answer.json()["session_id"]
    return {
        Path(
            client.get(
                f"/api/sessions/{sid}/creatures/{row['creature_id']}/working-dir"
            ).json()["pwd"]
        )
        for row in answer.json()["creatures"]
    }


class TestDefaultFolder:
    @pytest.mark.parametrize("user", [ANN, BOSS])
    def test_an_account_starts_in_its_own_folder(self, host, user):
        client = _as(_app(), user)
        info = client.get(INFO).json()
        assert Path(info["workdir"]) == host.work(user)
        assert Path(info["cwd"]) == host.server
        for kind, config in (("creature", "probe"), ("terrarium", "terrarium.yaml")):
            body = {"config_path": str(host.top / config)}
            answer = client.post(f"/api/sessions/active/{kind}", json=body)
            assert _working_dirs(client, answer) == {host.work(user)}

    def test_a_chosen_folder_wins(self, host):
        ann = _as(_app(), ANN)
        body = {"config_path": str(host.top / "probe"), "pwd": str(host.top / "other")}
        answer = ann.post("/api/sessions/active/creature", json=body)
        assert _working_dirs(ann, answer) == {host.top / "other"}

    @pytest.mark.parametrize("mode", ["off", "optional"])
    def test_without_an_account_nothing_changes(self, host, mode):
        client = _as(_app(mode), None)
        info = client.get(INFO).json()
        assert Path(info["workdir"]) == Path(info["cwd"]) == host.server
        before = client.get("/api/files/browse").json()["roots"]
        assert not any("users" in Path(root["path"]).parts[-3:] for root in before)
        body = {"config_path": str(host.top / "probe")}
        answer = client.post("/api/sessions/active/creature", json=body)
        assert _working_dirs(client, answer) == {host.server}
        assert not (host.root / "users").exists()

    def test_only_this_server_has_the_folder(self, host):
        own = Path("own")
        assert start_folder(None, None, own) == start_folder("", "_host", own) == "own"
        assert start_folder(None, "worker-1", own) is None
        assert start_folder("/chosen", None, own) == "/chosen"
        assert start_folder(None, None, None) is None

    def test_a_folder_that_cannot_be_made_stops_nobody(self, host):
        host.work(ANN).parent.mkdir(parents=True)
        host.work(ANN).write_text("in the way", "utf-8")
        assert account_folder(ANN) is None
        assert Path(_as(_app(), ANN).get(INFO).json()["workdir"]) == host.server


class TestFilesOfTheFolder:
    def test_everything_works_there_and_nothing_is_closed_elsewhere(self, host):
        ann = _as(_app(), ANN)
        own = host.work(ANN)
        roots = ann.get("/api/files/browse").json()["roots"]
        assert Path(roots[0]["path"]) == own and len(roots) > 1
        listing = ann.get("/api/files/browse", params={"path": str(host.top / "other")})
        assert Path(listing.json()["parent"]) == host.top
        note, moved = own / "a" / "note.txt", own / "b.txt"

        def post(what, **body):
            answer = ann.post(f"/api/files/{what}", json=body)
            assert answer.status_code == 200, answer.text

        post("mkdir", path=str(note.parent))
        post("write", path=str(note), content="hello")
        read = ann.get("/api/files/read", params={"path": str(note)})
        assert read.json()["content"] == "hello"
        post("rename", old_path=str(note), new_path=str(moved))
        tree = ann.get("/api/files/tree", params={"root": str(own)}).json()
        assert {child["name"] for child in tree["children"]} == {"a", "b.txt"}
        post("delete", path=str(moved))
        assert not moved.exists()
        post("write", path=str(host.top / "other" / "x.txt"), content="open as before")

    def test_bytes_go_up_and_come_down_unchanged(self, host):
        ann = _as(_app(), ANN)
        url, own = "/api/files/upload", host.work(ANN)
        # A body that is JSON with a private path in it is still only bytes.
        data = f'{{"path": "{host.root.as_posix()}"}}'.encode()
        target = str(own / "new" / "a.json")
        sent = {"content": data, "headers": {"Content-Type": "application/json"}}
        answer = ann.post(url, params={"path": target}, **sent)
        assert answer.json() == {"success": True, "size": len(data)}
        assert ann.get("/api/files/raw", params={"path": target}).content == data
        assert ann.post(url, params={"path": target}, content=b"x").status_code == 409
        again = {"path": target, "replace": "true"}
        assert ann.post(url, params=again, content=b"x").status_code == 200
        assert Path(target).read_bytes() == b"x"
        assert [p.name for p in Path(target).parent.iterdir()] == ["a.json"]
        theirs = account_folder(BEN) / "b"
        answer = ann.post(url, params={"path": str(theirs)}, content=b"x")
        assert answer.status_code == 403 and not theirs.exists()

    def test_an_upload_to_a_full_disk_leaves_nothing(self, host, monkeypatch):
        def full(*_):
            raise OSError(errno.ENOSPC, "No space left on device")

        monkeypatch.setattr(workspace_files.os, "replace", full)
        ann, own = _as(_app(), ANN), account_folder(ANN)
        answer = ann.post(
            "/api/files/upload", params={"path": str(own / "big")}, content=b"four"
        )
        assert answer.status_code == 507
        assert answer.json()["code"] == "no_space"
        assert list(own.iterdir()) == []


class TestStudioProject:
    URL = "/api/studio/workspace"

    def _root(self, client) -> Path | None:
        answer = client.get(self.URL)
        if answer.status_code == 409:
            return None
        return Path(answer.json()["root"])

    def test_each_account_has_its_own_open_project(self, host):
        app = _app()
        ann, ben = _as(app, ANN), _as(app, BEN)
        one, two = host.top / "one", host.top / "two"
        assert ann.post(f"{self.URL}/open", json={"path": str(one)}).is_success
        assert self._root(ben) is None
        assert ben.post(f"{self.URL}/open", json={"path": str(two)}).is_success
        assert (self._root(ann), self._root(ben)) == (one, two)
        made = ben.post("/api/studio/creatures", json={"name": "pet"})
        assert made.is_success, made.text
        assert (two / "creatures" / "pet").is_dir()
        assert not (one / "creatures" / "pet").exists()
        assert ann.post(f"{self.URL}/close").status_code == 204
        assert (self._root(ann), self._root(ben)) == (None, two)

    def test_the_project_of_the_server_stays_open_to_all(self, host):
        app = _app()
        for user, name in ((ANN, "of-ann"), (BEN, "of-ben")):
            client = _as(app, user)
            opened = client.post(f"{self.URL}/open", json={"path": "@"})
            assert Path(opened.json()["root"]) == host.root / "project"
            made = client.post("/api/studio/creatures", json={"name": name})
            assert made.is_success, made.text
        names = {p.name for p in (host.root / "project" / "creatures").iterdir()}
        assert {"of-ann", "of-ben"} <= names

    def test_without_accounts_there_is_one(self, host):
        app = _app("off")
        first, second = _as(app, None), _as(app, None)
        one = host.top / "one"
        assert first.post(f"{self.URL}/open", json={"path": str(one)}).is_success
        assert self._root(second) == one
