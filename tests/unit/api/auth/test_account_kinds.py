"""A trusted account can do everything, a limited one works in its folders only.

``test_every_path_parameter_refuses_a_closed_folder`` puts a folder nobody named into
each parameter of each route that ``create_app`` mounts; the others use the real
routes and sockets.
"""

import asyncio
import errno
import os
import re
import threading
from functools import partial
from pathlib import Path
from types import SimpleNamespace
from typing import get_args, get_origin

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from starlette.testclient import WebSocketDenialResponse
from starlette.websockets import WebSocketDisconnect

from kohakuterrarium.api.app import create_app
from kohakuterrarium.api.auth.accounts import changes as account_changes
from kohakuterrarium.api.auth.config import AuthConfig
from kohakuterrarium.api.auth.db import (
    _reset_migration_state_for_tests,
    connection,
    ensure_migrated,
)
from kohakuterrarium.api.auth.nodes.scopes import (
    Scopes,
    _user_session_dir,
    is_shut,
    user_is_admin,
    user_is_limited,
)
from kohakuterrarium.api.auth.host_paths import (
    _PATH_KEY_RE,
    HostPaths,
    creature_limits,
    require_unlimited,
)
from kohakuterrarium.api.auth.accounts.kinds import split_folder
from kohakuterrarium.api.auth.logins import begin_login
from kohakuterrarium.api.auth.accounts.models import User
from kohakuterrarium.api.auth.nodes.open_sockets import CLOSE_CODE, OpenSockets
from kohakuterrarium.api.auth.accounts.tokens import create_token
from kohakuterrarium.api.auth.accounts.users import (
    create_user,
    delete_user,
    get_user_by_id,
    list_users,
    set_active,
    set_folders,
    set_kind,
    set_role,
)
from kohakuterrarium.api.restore.boot import folder_refusal, service_resolver
from kohakuterrarium.api.deps import set_service
from kohakuterrarium.api.routes.catalog import _deps as catalog_deps
from kohakuterrarium.api.caller.typed_rights import rights_now
from kohakuterrarium.api.caller.work_folders import WorkFolders
from kohakuterrarium.hypha.saved import SavedPlaces
from kohakuterrarium.laboratory._internal.host import HostEngine
from kohakuterrarium.laboratory._internal.transport.ws import WebSocketTransport
from kohakuterrarium.machines.answers.terrarium.files import _judge_sync
from kohakuterrarium.laboratory.config import HostConfig
from kohakuterrarium.packages import locations
from kohakuterrarium.studio.attach.workspace import files as workspace_files
from kohakuterrarium.studio.node.attach import terminal
from kohakuterrarium.studio.persistence.viewer.paths import all_session_files
from kohakuterrarium.terrarium.creature.authority import CommandAuthority
from kohakuterrarium.terrarium.service.open_folders import OpenFolders

from tests.helpers.system.links import link_folder
from tests.helpers.waiting import wait_until_sync
from tests.unit.api.auth.test_host_paths import _inputs, _routes

ROUNDS = 4
ANN, BEN, BOSS, TESS = 1, 2, 3, 4
FREE = {"limited": False, "folders": []}
CONFIG = "name: probe\nsystem_prompt: hi\ninput: {type: none}\noutput: {type: stdout}\n"


@pytest.fixture
def host(tmp_path, monkeypatch):
    """Ann and Ben are limited, Tess is trusted, Boss is an administrator.

    ``open`` is named for Ann, ``closed`` for nobody.
    """
    root = tmp_path / "config"
    for name in ("config/packages", "config/project", "open/deep", "closed"):
        (tmp_path / name).mkdir(parents=True)
    for folder in ("open", "closed"):
        (tmp_path / folder / "probe").mkdir()
        (tmp_path / folder / "probe" / "config.yaml").write_text(CONFIG, "utf-8")
        (tmp_path / folder / "note.txt").write_text(folder, "utf-8")
    monkeypatch.setenv("KT_CONFIG_DIR", str(root))
    for name in ("KT_AUTH_DB", "KT_SESSION_DIR"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(locations, "PACKAGES_DIR", root / "packages")
    monkeypatch.setattr(locations, "PROJECT_DIR", None)
    _reset_migration_state_for_tests()
    ensure_migrated()
    set_service(None)
    with connection() as conn:
        for name, kind, role in (
            ("ann", "limited", "user"),
            ("ben", "limited", "user"),
            ("boss", "trusted", "admin"),
            ("tess", "trusted", "user"),
        ):
            create_user(conn, name, "x", role=role, kind=kind, bcrypt_rounds=ROUNDS)
        set_folders(conn, ANN, [str(tmp_path / "open")])
    yield SimpleNamespace(
        root=root,
        open=tmp_path / "open",
        closed=tmp_path / "closed",
        work=root / "users" / "1" / "work",
    )
    for owner in (None, ANN, BEN, BOSS, TESS):
        catalog_deps.set_workspace(None, owner)
    set_service(None)
    _reset_migration_state_for_tests()


def _app(mode="required", **auth):
    app = create_app()
    app.state.scopes = Scopes(
        max_active=4,
        admin_resolver=user_is_admin,
        limited_resolver=user_is_limited,
        limits_resolver=partial(creature_limits, app),
        shut_resolver=is_shut,
    )
    app.state.auth_config = AuthConfig(multi_user=mode, bcrypt_rounds=ROUNDS, **auth)
    return app


def _change(user_id: int, kind: str | None = None, folders=None) -> None:
    with connection() as conn:
        if kind is not None:
            set_kind(conn, user_id, kind)
        if folders is not None:
            set_folders(conn, user_id, folders)


def _as(app, user_id: int | None) -> TestClient:
    client = TestClient(app)
    if user_id is not None:
        with connection() as conn:
            token, _row = create_token(conn, user_id, "test")
        client.headers["Authorization"] = f"Bearer {token}"
    return client


def _closed(answer) -> bool:
    return (
        answer.status_code == 403
        and answer.json()["detail"].get("error") == "folder_not_open"
    )


def _saved_file(folder: str) -> Path:
    """The one saved session of a folder, whatever SQLite keeps beside it."""
    [saved] = all_session_files(Path(folder))
    return saved


def _started(client, folder: Path, **body) -> str:
    answer = client.post(
        "/api/sessions/active/creature",
        json={"config_path": str(folder / "probe"), **body},
    )
    assert answer.status_code == 200, answer.text
    return answer.json()["session_id"]


def _working_dir(client, sid: str) -> Path:
    url = f"/api/sessions/{sid}/creatures/probe/working-dir"
    return Path(client.get(url).json()["pwd"])


class TestFiles:
    def test_a_link_belongs_to_the_folder_it_lies_in(self, host):
        inside, outside = host.closed / "to-open", host.open / "to-deep"
        link_folder(inside, host.open / "deep")
        link_folder(outside, host.open / "deep")
        ann = _as(_app(), ANN)
        for link, closed in ((inside, True), (outside, False)):
            answer = ann.post("/api/files/delete", json={"path": str(link)})
            assert _closed(answer) is closed, answer.text
            assert os.path.lexists(link) is closed
        assert (host.open / "deep").is_dir()

    def test_a_limited_account_has_a_workspace_without_a_named_folder(self, host):
        _change(ANN, folders=[])
        ann = _as(_app(), ANN)
        roots = ann.get("/api/files/browse").json()["roots"]
        assert [Path(root["path"]) for root in roots] == [host.work]
        body = {"path": str(host.work / "note.txt"), "content": "hello"}
        assert ann.post("/api/files/write", json=body).is_success
        assert (host.work / "note.txt").read_text() == "hello"

    def test_bytes_go_up_and_come_down_unchanged(self, host):
        ann = _as(_app(), ANN)
        # A body that is JSON with a private path in it is still only bytes.
        data = f'{{"path": "{host.root.as_posix()}"}}'.encode() + bytes(range(256))
        target = str(host.work / "new" / "a.bin")
        url = "/api/files/upload"
        sent = {"content": data, "headers": {"Content-Type": "application/json"}}
        answer = ann.post(url, params={"path": target}, **sent)
        assert answer.json() == {"success": True, "size": len(data)}
        assert ann.get("/api/files/raw", params={"path": target}).content == data
        assert ann.post(url, params={"path": target}, content=b"x").status_code == 409
        again = {"path": target, "replace": "true"}
        assert ann.post(url, params=again, content=b"x").status_code == 200
        assert Path(target).read_bytes() == b"x"
        assert [p.name for p in Path(target).parent.iterdir()] == ["a.bin"]
        for closed in (host.closed / "b", host.root / "users" / "2" / "work" / "b"):
            answer = ann.post(url, params={"path": str(closed)}, content=b"x")
            assert answer.status_code == 403
            assert not closed.exists()

    def test_an_upload_to_a_full_disk_leaves_nothing(self, host, monkeypatch):
        def full(*_):
            raise OSError(errno.ENOSPC, "No space left on device")

        monkeypatch.setattr(workspace_files.os, "replace", full)
        ann = _as(_app(), ANN)
        target = {"path": str(host.open / "big")}
        answer = ann.post("/api/files/upload", params=target, content=b"four")
        assert answer.status_code == 507
        assert answer.json()["code"] == "no_space"
        assert sorted(p.name for p in host.open.iterdir()) == [
            "deep",
            "note.txt",
            "probe",
        ]

    def test_only_open_folders_are_read_and_changed(self, host):
        app = _app()
        ann, tess = _as(app, ANN), _as(app, TESS)
        inside, outside = host.open / "note.txt", host.closed / "note.txt"
        dotted = host.open / ".." / "closed" / "note.txt"
        assert ann.get("/api/files/read", params={"path": str(inside)}).is_success
        for path in (outside, dotted):
            asked = {"params": {"path": str(path)}}
            refused = ann.get("/api/files/read", **asked)
            assert _closed(refused)
            # Nor does it name the folder of another account.
            assert re.search(r"users.2", refused.text) is None
            assert tess.get("/api/files/read", **asked).is_success
        for what, body in (
            ("write", {"path": str(outside), "content": "x"}),
            ("rename", {"old_path": str(outside), "new_path": str(host.open / "x")}),
            ("rename", {"old_path": str(inside), "new_path": str(host.closed / "x")}),
            ("delete", {"path": str(outside)}),
            ("delete", {"path": str(host.open)}),
            ("mkdir", {"path": str(host.closed / "x")}),
        ):
            assert _closed(ann.post(f"/api/files/{what}", json=body)), (what, body)
        assert outside.read_text() == "closed" and inside.read_text() == "open"

        listing = ann.get("/api/files/browse", params={"path": str(host.open)}).json()
        assert listing["parent"] is None
        assert [Path(root["path"]) for root in listing["roots"]] == [
            host.work,
            host.open,
        ]

    @pytest.mark.skipif(os.name == "nt", reason="links need a right on Windows")
    def test_a_link_out_of_an_open_folder_is_closed(self, host):
        (host.open / "link").symlink_to(host.closed, target_is_directory=True)
        ann = _as(_app(), ANN)
        path = {"path": str(host.open / "link" / "note.txt")}
        assert _closed(ann.get("/api/files/read", params=path))


class TestSessions:
    def test_a_session_starts_in_the_users_own_folder_or_a_named_one(self, host):
        app = _app()
        with TestClient(app):
            ann = _as(app, ANN)
            assert _working_dir(ann, _started(ann, host.open)) == host.work
            sid = _started(ann, host.open, pwd=str(host.open / "deep"))
            assert _working_dir(ann, sid) == host.open / "deep"

            start = "/api/sessions/active/creature"
            config = str(host.open / "probe")
            closed = {"config_path": config, "pwd": str(host.closed)}
            answer = ann.post(start, json=closed)
            assert _closed(answer)
            assert str(host.open) in answer.json()["detail"]["message"]
            body = {"config_path": str(host.closed / "probe")}
            assert _closed(ann.post(start, json=body))

            url = f"/api/sessions/{sid}/creatures/probe/working-dir"
            assert _closed(ann.put(url, json={"path": str(host.closed)}))
            assert ann.put(url, json={"path": str(host.open)}).is_success

    def test_typed_commands_have_the_same_limits(self, host):
        app = _app()
        with TestClient(app):
            for who, limited in ((ANN, True), (TESS, False), (BOSS, False)):
                client = _as(app, who)
                sid = _started(client, host.open, pwd=str(host.open))
                command = f"/api/sessions/{sid}/creatures/probe/command"

                def run(name, args=""):
                    answer = client.post(command, json={"command": name, "args": args})
                    assert answer.status_code == 200, answer.text
                    return answer.json()

                assert run("env")["success"] is not limited
                assert run("environment")["success"] is not limited
                assert client.get(
                    f"/api/sessions/{sid}/creatures/probe/env"
                ).status_code == (403 if limited else 200)
                assert run("workspace")["success"]
                assert run("cwd", str(host.open / "deep"))["success"]
                assert run("workspace", str(host.closed))["success"] is not limited
                folder = host.open / "deep" if limited else host.closed
                assert _working_dir(client, sid) == folder

                with client.websocket_connect(
                    f"/ws/sessions/{sid}/creatures/probe/chat"
                ) as chat:
                    for line in ("/env", f"/workspace {host.closed}"):
                        chat.send_json({"type": "input", "content": line})
                        while "command" not in (frame := chat.receive_json()):
                            pass
                        failed = frame["activity_type"] == "command_error"
                        assert failed is limited, frame
                assert _working_dir(client, sid) == folder

    def test_a_session_of_a_folder_closed_since_is_read_and_moved(self, host):
        app = _app()
        with TestClient(app):
            ann = _as(app, ANN)
            sid = _started(ann, host.open, pwd=str(host.open))
            assert ann.delete(f"/api/sessions/active/{sid}").is_success
            [saved] = ann.get("/api/sessions?refresh=true").json()["sessions"]
            url = f"/api/sessions/{saved['name']}"
            preflight = ann.post(f"{url}/resume/preflight", json={}).json()
            assert preflight["ready"] is True
            # What a server asks at its start, before it brings a session back.
            folder = str(host.root / "users/1/sessions")
            target = _saved_file(folder)
            assert folder_refusal(app, folder, target) == ""

            _change(ANN, folders=[])
            assert ann.get(f"{url}/history").is_success
            preflight = ann.post(f"{url}/resume/preflight", json={}).json()
            assert preflight["ready"] is False
            [gap] = preflight["gaps"]
            assert (gap["status"], Path(gap["saved_pwd"])) == ("not_open", host.open)
            refused = ann.post(f"{url}/resume", json={})
            assert _closed(refused)
            assert refused.json()["detail"]["folders"] == [str(host.work)]

            assert str(host.work) in folder_refusal(app, folder, target)
            assert folder_refusal(_app("off"), folder, target) == ""

            [creature] = gap["creature_ids"]
            for chosen, ok in ((host.closed, False), (host.work, True)):
                body = {"workspace_overrides": {creature: str(chosen)}}
                resumed = ann.post(f"{url}/resume", json=body)
                assert resumed.is_success is ok, resumed.text
            sid = resumed.json()["instance_id"]
            assert _working_dir(ann, sid) == host.work

    @pytest.mark.parametrize("change", ["trusted", "administrator"])
    def test_a_session_of_who_has_no_limits_comes_back_from_any_folder(
        self, host, change
    ):
        app = _app()
        with TestClient(app):
            ann = _as(app, ANN)
            sid = _started(ann, host.open, pwd=str(host.open))
            assert ann.delete(f"/api/sessions/active/{sid}").is_success
        folder = str(host.root / "users/1/sessions")
        _change(ANN, folders=[])
        with connection() as conn:
            if change == "trusted":
                set_kind(conn, ANN, "trusted")
            else:
                set_role(conn, ANN, "admin")
        assert folder_refusal(app, folder, _saved_file(folder)) == ""


class TestStudio:
    OPEN, NOW = "/api/studio/workspace/open", "/api/studio/workspace"

    def test_every_account_has_its_own_workspace(self, host):
        app = _app()
        ann, ben, boss, tess = (_as(app, who) for who in (ANN, BEN, BOSS, TESS))
        mine = ann.post(self.OPEN, json={"path": "@"}).json()
        assert Path(mine["root"]) == host.root / "users" / "1" / "project"
        assert ben.get(self.NOW).status_code == 409
        theirs = ben.post(self.OPEN, json={"path": "@"}).json()
        assert Path(theirs["root"]) == host.root / "users" / "2" / "project"
        shared = boss.post(self.OPEN, json={"path": "@"}).json()
        assert Path(shared["root"]) == host.root / "project"
        hers = tess.post(self.OPEN, json={"path": "@"}).json()
        assert Path(hers["root"]) == host.root / "users" / "4" / "project"

        made = ann.post("/api/studio/creatures", json={"name": "helper"})
        assert made.is_success, made.text
        listed = {
            who: [row["name"] for row in client.get("/api/configs/creatures").json()]
            for who, client in (("ann", ann), ("ben", ben), ("boss", boss))
        }
        assert listed == {"ann": ["helper"], "ben": [], "boss": []}
        assert ann.get(self.NOW).json()["root"] == mine["root"]
        assert ben.post("/api/studio/workspace/close").status_code == 204
        assert ann.get(self.NOW).is_success and ben.get(self.NOW).status_code == 409

        body = {"path": str(host.closed)}
        assert _closed(ann.post(self.OPEN, json=body))
        # Nor does a request that only names the folder reach it.
        named = {"X-KT-Folder": str(host.closed)}
        assert ann.get(self.NOW, headers=named).status_code == 409
        assert boss.get(self.NOW, headers=named).json()["root"] == body["path"]
        assert boss.post(self.OPEN, json=body).is_success
        assert tess.post(self.OPEN, json=body).is_success

    def test_the_servers_own_project_is_read_only_to_a_limited_account(self, host):
        ann = _as(_app(), ANN)
        shared = {"path": str(host.root / "project")}
        assert ann.post(self.OPEN, json=shared).is_success
        assert ann.get(self.NOW).is_success
        made = ann.post("/api/studio/creatures", json={"name": "helper"})
        assert made.status_code == 403, made.text
        asked = {"kind": "tools", "type": "builtin", "module": "bash"}
        assert ann.post("/api/studio/module_schema", json=asked).is_success
        assert not (host.root / "project" / "creatures" / "helper").exists()

    @pytest.mark.parametrize("key", ["fork_from", "base_config"])
    def test_a_creature_is_made_from_an_open_folder_only(self, host, key):
        app = _app()
        ann, tess = _as(app, ANN), _as(app, TESS)
        for client in (ann, tess):
            assert client.post(self.OPEN, json={"path": "@"}).is_success

        def make(client, name, folder):
            source = {"name": name, key: str(folder / "probe")}
            return client.post("/api/studio/creatures", json=source)

        assert _closed(make(ann, "taken", host.closed))
        assert not (host.root / "users/1/project/creatures/taken").exists()
        assert make(ann, "mine", host.open).is_success
        assert make(tess, "hers", host.closed).is_success
        body = {"config": {"name": "mine", "base_config": str(host.closed / "probe")}}
        assert _closed(ann.put("/api/studio/creatures/mine", json=body))

    def test_an_account_takes_its_own_copy_of_a_creature_everybody_uses(self, host):
        package = host.root / "packages" / "crew"
        helper = package / "creatures" / "helper"
        helper.mkdir(parents=True)
        (package / "kohaku.yaml").write_text("name: crew\nversion: 1.0.0\n", "utf-8")
        (package / ".git").mkdir()
        (helper / "config.yaml").write_text(CONFIG, "utf-8")
        app = _app()
        ann, tess = _as(app, ANN), _as(app, TESS)
        about = {"name": "crew", "on_update": "kept", "shared": True, "linked": False}
        about["copy_shared"] = False
        for client, writable in ((ann, False), (tess, True)):
            opened = client.post(self.OPEN, json={"path": "@crew"}).json()
            assert opened["package"] == about | {"writable": writable}
            assert client.get(self.NOW).json()["package"] == opened["package"]

        copy = "/api/studio/creatures/helper/copy"
        first, second = ann.post(copy).json(), ann.post(copy).json()
        assert (first["name"], second["name"]) == ("helper", "helper-2")
        mine = host.root / "users" / "1" / "project"
        assert Path(first["root"]) == mine
        assert ann.post(self.OPEN, json={"path": "@"}).json()["package"] is None
        body = {"config": {"name": "helper", "description": "mine"}}
        assert ann.put("/api/studio/creatures/helper", json=body).is_success
        changed = (mine / "creatures/helper/config.yaml").read_text("utf-8")
        assert "mine" in changed
        assert (helper / "config.yaml").read_text("utf-8") == CONFIG

    def test_a_module_and_what_is_beside_it_are_copied(self, host):
        package = host.root / "packages" / "crew"
        tools = package / "crew_code"
        tools.mkdir(parents=True)
        (package / "kohaku.yaml").write_text(
            "name: crew\nversion: 1.0.0\ntools:\n"
            "  - name: knock\n    module: crew_code.knocking\n    class: Knock\n",
            "utf-8",
        )
        (tools / "knocking.py").write_text("class Knock:\n    pass\n", "utf-8")
        (tools / "knocking.md").write_text("How to knock.\n", "utf-8")
        (tools / "knocking_twice.py").write_text("", "utf-8")
        ann = _as(_app(), ANN)
        parts = ann.get("/api/registry/crew/parts").json()
        assert parts["package"]["writable"] is False
        found = {"kind": "tools", "name": "knock", "path": "crew_code/knocking.py"}
        assert parts["parts"] == [{**found, "copy_loads": True}]

        assert ann.post(self.OPEN, json={"path": "@crew"}).is_success
        assert ann.get("/api/studio/modules/tools/knock").is_success
        first = ann.post("/api/studio/modules/tools/knock/copy").json()
        body = {"kind": "tools", "name": "knock"}
        second = ann.post("/api/registry/crew/copy", json=body).json()
        assert (first["name"], second["path"]) == ("knock", "modules/tools/knock-2.py")
        # The copy is read and changed where the answer says, by its owner alone.
        copy = f"/api/registry/{second['package']}/files/{second['path']}"
        saved = ann.put(copy, json={"content": "# mine\n"})
        assert saved.is_success, saved.text
        assert ann.get(copy).json()["content"] == "# mine\n"
        assert _as(_app(), BEN).get(copy).status_code == 404
        mine = host.root / "users" / "1" / "project" / "modules" / "tools"
        assert sorted(p.name for p in mine.iterdir()) == [
            "knock-2.md",
            "knock-2.py",
            "knock.md",
            "knock.py",
        ]
        body = {"kind": "tools", "name": "../../closed"}
        assert ann.post("/api/registry/crew/copy", json=body).status_code == 400

    def test_without_accounts_there_is_one(self, host):
        app = _app("off")
        assert _as(app, None).post(self.OPEN, json={"path": "@"}).is_success
        root = _as(app, None).get(self.NOW).json()["root"]
        assert Path(root) == host.root / "project"


class TestAdministration:
    USERS = "/api/auth/users"

    def _user(self, answer) -> dict:
        assert answer.is_success, answer.text
        return answer.json()["user"]

    def test_an_account_is_trusted_unless_the_administrator_says_otherwise(self, host):
        app = _app()
        boss = _as(app, BOSS)
        new = {"username": "new", "password": "x"}
        made = self._user(boss.post(self.USERS, json=new))
        assert (made["kind"], made["folders"]) == ("trusted", [])
        limited = {"username": "guest", "password": "x", "kind": "limited"}
        named = [str(host.open), "laptop: /home/ann/code"]
        made = self._user(
            boss.post(self.USERS, json=limited | {"folders": [*named, " ", named[0]]})
        )
        assert (made["kind"], made["folders"]) == ("limited", named)
        assert _as(app, made["id"]).get("/api/auth/access").json() == {
            "limited": True,
            "folders": [
                {
                    "node": "_host",
                    "path": str(host.root / "users" / str(made["id"]) / "work"),
                },
                {"node": "_host", "path": str(host.open)},
                {"node": "laptop", "path": "/home/ann/code"},
            ],
        }
        assert _as(app, TESS).get("/api/auth/access").json() == FREE
        assert _as(app, BOSS).get("/api/auth/access").json() == FREE
        listed = {
            u["username"]: u["kind"] for u in boss.get(self.USERS).json()["users"]
        }
        assert (listed["ann"], listed["tess"]) == ("limited", "trusted")

    def test_a_folder_that_cannot_be_used_is_not_saved(self, host):
        boss = _as(_app(), BOSS)
        for wrong, why in (
            ("relative", "folder_missing"),
            (str(host.open / "missing"), "folder_missing"),
            (str(host.root), "folder_closed"),
        ):
            body = {"kind": "limited", "folders": [wrong]}
            assert boss.patch(f"{self.USERS}/{TESS}", json=body).status_code == 400
            new = {"username": "x1", "password": "x", **body}
            assert boss.post(self.USERS, json=new).status_code == 400
            invited = boss.post("/api/auth/invitations", json=body)
            assert invited.status_code == 400
            detail = invited.json()["detail"]
            assert (detail["error"], detail["folder"]) == (why, wrong)
        with connection() as conn:
            assert get_user_by_id(conn, TESS).kind == "trusted"
        body = {"kind": "other"}
        assert boss.patch(f"{self.USERS}/{TESS}", json=body).status_code == 422

    def test_a_change_reaches_the_creatures_that_run(self, host):
        app = _app()
        with TestClient(app):
            boss, tess = _as(app, BOSS), _as(app, TESS)
            url = f"{self.USERS}/{TESS}"
            _started(tess, host.closed, pwd=str(host.closed))
            free = app.state.scopes.peek(TESS).engine
            [before] = free.list_creatures()
            assert free.limits is None and before.is_running

            body = {"kind": "limited", "folders": [str(host.open)]}
            self._user(boss.patch(url, json=body))
            held = app.state.scopes.peek(TESS).engine
            assert held is not free and held.list_creatures() == []
            wait_until_sync(lambda: not before.is_running, timeout=10)
            read = {"params": {"path": str(host.closed / "note.txt")}}
            assert _closed(tess.get("/api/files/read", **read))
            _started(tess, host.open, pwd=str(host.open))
            [creature] = held.list_creatures()
            assert creature.agent.limits.refusal(host.closed)

            # Folders follow at once, and the creatures run on.
            self._user(boss.patch(url, json={"folders": [str(host.closed)]}))
            assert app.state.scopes.peek(TESS).engine is held
            assert not creature.agent.limits.refusal(host.closed)
            assert creature.agent.limits.refusal(host.open)

            self._user(boss.patch(url, json={"kind": "trusted"}))
            assert app.state.scopes.peek(TESS).engine is held
            assert held.limits is None and len(held.list_creatures()) == 1
            assert tess.get("/api/files/read", **read).is_success

    @pytest.mark.parametrize(
        "entry,expected",
        [
            ("/srv/work", ("_host", "/srv/work")),
            ("C:\\work", ("_host", "C:\\work")),
            ("C:/work", ("_host", "C:/work")),
            ("laptop: /home/a b", ("laptop", "/home/a b")),
            ("my laptop: D:\\x", ("my laptop", "D:\\x")),
            ("/srv/a: b", ("_host", "/srv/a: b")),
        ],
    )
    def test_what_an_entry_names(self, entry, expected):
        assert split_folder(entry) == expected


class TestSockets:
    LOGS = ("/ws/logs", "/ws/daemon/logs")
    PTY = "/ws/sessions/none/creatures/none/pty"

    def _status(self, client, path) -> int:
        """The status a socket is refused with; 101 when it opens."""
        try:
            with client.websocket_connect(path):
                return 101
        except WebSocketDenialResponse as refused:
            return refused.status_code

    def test_without_accounts_everything_is_open(self, host):
        app = _app("off")
        with TestClient(app):
            client = _as(app, None)
            path = {"path": str(host.closed / "note.txt")}
            assert client.get("/api/files/read", params=path).is_success
            assert client.get("/api/files/browse").json()["roots"] != []
            assert client.get("/api/auth/access").json() == FREE
            for path in (*self.LOGS, self.PTY):
                assert self._status(client, path) == 101

    def test_logs_and_the_terminal(self, host):
        app = _app()
        with TestClient(app):
            for path in (*self.LOGS, self.PTY):
                assert self._status(_as(app, ANN), path) == 403
                # The log of the server tells what everybody does.
                whole = path == "/ws/daemon/logs"
                assert self._status(_as(app, TESS), path) == (403 if whole else 101)
                assert self._status(_as(app, BOSS), path) == 101

    def test_the_terminal_of_a_creature_stays_closed_behind_the_route(self, host):
        """The stream itself refuses, so another caller of it opens no shell either."""
        app = _app()
        app.dependency_overrides[require_unlimited] = lambda: None
        with TestClient(app):
            ann = _as(app, ANN)
            sid = _started(ann, host.open, pwd=str(host.open))
            url = f"/ws/sessions/{sid}/creatures/probe/pty"
            with ann.websocket_connect(url) as shell:
                frame = shell.receive_json()
            assert frame["type"] == "error" and "no terminal" in frame["data"]

    @pytest.mark.parametrize("by", ["a request", "kt admin"])
    @pytest.mark.parametrize("change", ["limited", "disabled", "deleted"])
    def test_an_open_terminal_ends_with_the_right_to_it(
        self, host, monkeypatch, change, by
    ):
        """``kt admin`` writes the account database and tells the server nothing."""
        ended = threading.Event()

        async def pty_session(socket, cwd):
            try:
                while True:
                    await socket.send_json({"type": "output", "data": "$ "})
                    await socket.receive_text()
            finally:
                ended.set()

        monkeypatch.setattr(terminal, "pty_session", pty_session)
        if by == "kt admin":
            monkeypatch.setattr(account_changes, "LOOK_SECONDS", 0.02)
        app = _app()
        with TestClient(app):
            boss, tess = _as(app, BOSS), _as(app, TESS)
            sid = _started(tess, host.closed, pwd=str(host.closed))
            url = f"/ws/sessions/{sid}/creatures/probe/pty"
            user = f"/api/auth/users/{TESS}"
            with tess.websocket_connect(url) as shell:
                assert shell.receive_json()["type"] == "output"
                assert boss.patch(user, json={}).is_success
                shell.send_json({"type": "input", "data": "ls"})
                assert shell.receive_json()["type"] == "output", "nothing changed"
                match by, change:
                    case "a request", "deleted":
                        assert boss.delete(user).is_success
                    case "a request", _:
                        body = {"limited": {"kind": "limited"}}
                        body["disabled"] = {"is_active": False}
                        assert boss.patch(user, json=body[change]).is_success
                    case _, "limited":
                        _change(TESS, kind="limited")
                    case _, "disabled":
                        with connection() as conn:
                            set_active(conn, TESS, False)
                    case _, "deleted":
                        with connection() as conn:
                            delete_user(conn, TESS)
                with pytest.raises(WebSocketDisconnect) as closed:
                    shell.receive_json()
                assert closed.value.code == CLOSE_CODE
                assert ended.wait(10)
            assert self._status(tess, url) in (401, 403)

    def test_the_creatures_of_a_deleted_account_stop_and_stay_away(self, host):
        app = _app()
        with TestClient(app):
            sid = _started(_as(app, TESS), host.closed, pwd=str(host.closed))
            engine = app.state.scopes.peek(TESS).engine
            [creature] = engine.list_creatures()
            assert creature.graph_id == sid and creature.is_running
            assert _as(app, BOSS).delete(f"/api/auth/users/{TESS}").is_success
            wait_until_sync(lambda: not creature.is_running, timeout=10)
            assert app.state.scopes.peek(TESS) is None
            # Nor does a session that was left running come back with the server.
            assert service_resolver(app)(str(_user_session_dir(TESS))) is None
            # One of a folder that is no account's is not given to the administrator.
            for folder in (str(host.closed), str(host.root / "users/x/sessions"), ""):
                assert service_resolver(app)(folder) is None

    def test_the_creatures_of_an_account_rest_while_it_is_not_active(
        self, host, monkeypatch
    ):
        monkeypatch.setattr(account_changes, "LOOK_SECONDS", 0.02)
        app = _app()
        folder = str(_user_session_dir(TESS))

        def creatures():
            node = app.state.scopes.peek(TESS)
            return node.engine.list_creatures() if node is not None else []

        with TestClient(app):
            sid = _started(_as(app, TESS), host.closed, pwd=str(host.closed))
            [creature] = creatures()
            boss, tess = _as(app, BOSS), f"/api/auth/users/{TESS}"
            assert boss.patch(tess, json={"is_active": False}).is_success
            wait_until_sync(lambda: not creature.is_running, timeout=10)
            assert app.state.scopes.peek(TESS) is None
            assert service_resolver(app)(folder) is None
            saved = _saved_file(folder)
            assert boss.patch(tess, json={"is_active": True}).is_success
            wait_until_sync(
                lambda: any(one.is_running for one in creatures()), timeout=20
            )
            [again] = creatures()
            assert again is not creature and again.graph_id == sid
            assert _saved_file(folder) == saved

    async def test_a_stopped_server_waits_for_the_look_under_way(
        self, host, monkeypatch
    ):
        """The connection of the watcher is never closed under a reading thread."""
        reading, go_on, told = threading.Event(), threading.Event(), []

        async def nothing_more():
            return

        class Slow(account_changes.AccountChanges):
            def compare(self, conn):
                reading.set()
                go_on.wait(10)
                told.append(len(list_users(conn)))
                return True

        monkeypatch.setattr(account_changes, "LOOK_SECONDS", 0)
        task = await account_changes.watch_accounts(Slow(_app()), nothing_more)
        with connection() as conn:
            set_kind(conn, TESS, "limited")
        assert await asyncio.to_thread(reading.wait, 10)
        task.cancel()
        done, _ = await asyncio.wait({task}, timeout=0.1)
        assert not done
        go_on.set()
        await asyncio.wait({task}, timeout=10)
        assert task.cancelled() and told == [4]

    def test_only_a_change_of_rights_ends_connections(self, host):
        app = _app()
        ended = []
        app.state.open_sockets = SimpleNamespace(end=ended.append)
        changes = account_changes.account_changes(app)
        with connection() as conn:
            changes.learn(list_users(conn))
            begin_login(conn, TESS, expire_hours=1)
            assert not changes.compare(conn)
            assert ended == []
            set_folders(conn, ANN, [])
            changes.apply(ANN, get_user_by_id(conn, ANN))
            assert ended == [ANN]
            assert changes.compare(conn), "what waits for an administrator is told"
            assert ended == [ANN], "the change of a request is followed once"
            set_role(conn, BEN, "admin")
            assert changes.compare(conn)
            assert not changes.compare(conn)
        assert ended == [ANN, BEN]

    def test_what_a_deleted_account_has_open_ends_also_when_a_file_is_busy(self, host):
        app, ended = _app(), []
        app.state.open_sockets = SimpleNamespace(end=ended.append)

        def is_busy(_account) -> None:
            raise TimeoutError("machines.json is locked")

        store = SimpleNamespace(remove_account=is_busy)
        machines = SimpleNamespace(paired=SimpleNamespace(store=store))
        app.state.remote_access = SimpleNamespace(machines=machines)
        with pytest.raises(TimeoutError):
            account_changes.account_changes(app).apply(ANN, None)
        assert ended == [ANN]

    async def test_an_ended_socket_that_only_sends_closes_once(self):
        sockets, passed = OpenSockets(), []

        async def send(message):
            passed.append(message["type"])

        with sockets.of(ANN) as mine, sockets.of(BEN) as other:
            _, sent = mine.wrap(asyncio.Event().wait, send)
            _, others = other.wrap(asyncio.Event().wait, send)
            await sent({"type": "websocket.accept"})
            sockets.end(ANN)
            await asyncio.sleep(0)
            for _ in range(2):
                with pytest.raises(OSError):
                    await sent({"type": "websocket.send"})
            await others({"type": "websocket.send"})
        assert passed == ["websocket.accept", "websocket.close", "websocket.send"]
        sockets.end(ANN)


# Path-like parameters that open nothing with a path: they answer before or instead.
NO_FOLDER = {
    ("POST", "/api/auth/socket-ticket", "path"): "the path of a socket",
    ("POST", "/api/sessions/restore-state/retry", "path"): "the name of a row",
    ("POST", "/api/sessions/restore-state/dismiss", "path"): "the name of a row",
    ("*", "/wire", "direction"): "not a path",
    ("POST", "/merge/{b_session_id}", "direction"): "not a path",
    ("GET", "/history/{target}", "shared_paths"): "yes or no",
    ("GET", "/history", "shared_paths"): "yes or no",
    ("GET", "/changes", "root"): "a repository of the creature's folder",
    ("GET", "/diff", "root"): "a repository of the creature's folder",
    ("GET", "/diff", "path"): "relative to the repository",
    ("GET", "/diff", "old_path"): "relative to the repository",
}


def _lists(dependant) -> set[str]:
    """The names in the body of a request that hold a list."""
    models = [
        getattr(field.field_info, "annotation", None) for field in dependant.body_params
    ]
    fields = [getattr(model, "model_fields", None) or {} for model in models]
    names = {
        name
        for of_model in fields
        for name, field in of_model.items()
        if list in map(get_origin, (field.annotation, *get_args(field.annotation)))
    }
    return names.union(*map(_lists, dependant.dependencies))


def test_every_path_parameter_refuses_a_closed_folder(host):
    """A new route that takes a path fails until it asks for the caller's folders."""
    app = _app()
    filler = {
        "name_suggested": False,
        "listen_channels": [],
        "send_channels": [],
        "config_yaml": None,
        "watched": False,
        "with_unused": False,
        "unless_open": False,
        "works_at": None,
        "package_tools_here": False,
        "args": {},
        "views": 0,
    }
    open_, unused = [], set(NO_FOLDER)
    with TestClient(app):
        ann = _as(app, ANN)
        ids = {"{session_id}": _started(ann, host.open), "{creature_id}": "probe"}
        for method, template, dependant in _routes(app):
            query, body, _raw = _inputs(dependant)
            for name in filter(_PATH_KEY_RE.search, query | body):
                known = {
                    entry
                    for entry in NO_FOLDER
                    if entry[0] in (method, "*")
                    and template.endswith(entry[1])
                    and entry[2] == name
                }
                unused -= known
                if known:
                    continue
                url = re.sub(
                    r"\{[^}]+\}", lambda part: ids.get(part.group(), "x"), template
                )
                closed = str(host.closed)
                named = [closed] if name in _lists(dependant) else closed
                answer = ann.request(
                    method,
                    url,
                    params={name: closed} if name in query else None,
                    json={key: filler.get(key, "x") for key in body} | {name: named},
                )
                admin = answer.status_code == 403 and "admin_only" in answer.text
                if not (_closed(answer) or admin):
                    open_.append((method, template, name, answer.text[:200]))
    assert not open_, "\n".join(map(str, open_))
    assert unused == set(), "these are no parameters any more"


def test_a_page_names_no_file_that_is_closed_to_its_account(host):
    app = _app()
    with TestClient(app):
        ann = _as(app, ANN)
        creature = {"session": _started(ann, host.open), "creature": "probe"}
        closed = str(host.closed / "note.txt")
        for reader in ({}, creature):
            asked = {"folder": f"{host.open}/", **reader}
            key = ann.post("/api/files/page-folder", json=asked).json()["key"]
            beside = f"/api/files/beside/{key}"
            url = f"/api/files/page-folder/{key}"
            mine = ann.post(url, json={"paths": [str(host.open / "note.txt")]}).json()
            assert ann.get(f"{beside}/{mine['names'][0]}").text == "open"
            # A creature may have files there: then the read of the file is refused.
            answer = ann.post(url, json={"paths": [closed]})
            if reader:
                [name] = answer.json()["names"]
                answer = ann.get(f"{beside}/{name}")
            assert answer.status_code == 403 and "closed" not in answer.text[:20]


def test_an_account_with_limits_looks_only_at_the_places_open_to_it(host):
    """Else it had commands, elsewhere, that it has not here."""
    SavedPlaces().save("called:shed", "Shed", for_accounts=True)
    SavedPlaces().save("called:barn", "Barn")
    app = _app()
    changing = [
        ("POST", "", {"text": "called:mine", "name": "Mine"}),
        ("DELETE", "/Shed", None),
        ("POST", "/know-host", {"text": "Shed", "key": "x"}),
        ("GET", "/containers", None),
        ("POST", "/containers", {}),
        ("POST", "/calls", {}),
        ("DELETE", "/callers/shed", None),
        ("POST", "/check", {"text": "Barn"}),
        ("POST", "/check", {"text": "root@garden.example"}),
    ]
    with TestClient(app):
        ann = _as(app, ANN)
        for method, path, body in changing:
            answer = ann.request(method, f"/api/places{path}", json=body)
            assert answer.status_code == 403, (method, path, answer.text)
        told = ann.get("/api/places").json()
        assert [one["name"] for one in told["places"]] == ["Shed"]
        looked = ann.post("/api/places/check", json={"text": "Shed"}).json()
        assert looked["reason"]["code"] == "not_calling"
    assert {one.place.name for one in SavedPlaces().all()} == {"Shed", "Barn"}


class _Machine:
    """A connected machine that answers ``judge`` like the worker does."""

    def __init__(self, answer=None):
        self.asked: list[dict] = []
        self._answer = answer
        self.host = self

    async def request(self, *, to_node, namespace, type, body, timeout):
        self.asked.append({"to": to_node, "type": type, **body})
        return self._answer or _judge_sync(body)


class TestAnotherMachine:
    def _work(self, *folders, **paths) -> WorkFolders:
        user = User(
            id=ANN,
            username="ann",
            role="user",
            is_active=True,
            created_at="",
            last_login_at=None,
            kind="limited",
            folders=folders,
        )
        return WorkFolders(HostPaths(ANN, limited=True, **paths), user)

    async def test_its_own_named_folders_count_there(self, host):
        work = self._work(f"laptop: {host.open}", str(host.closed))
        laptop = {"service": _Machine(), "node": "laptop"}
        dotted = str(host.open / "deep" / ".." / "deep")
        assert await work.check(dotted, **laptop) == str(host.open / "deep")
        assert await work.start_in(None, **laptop) == str(host.open)
        for path in (host.closed, host.open / ".." / "closed"):
            with pytest.raises(HTTPException) as refused:
                await work.check(str(path), **laptop)
            assert refused.value.detail["node"] == "laptop"
            assert refused.value.detail["folders"] == [str(host.open)]
        # The same folder is not open on this server.
        with pytest.raises(HTTPException):
            await work.check(str(host.open))

    async def test_nothing_named_means_nothing_starts_there(self, host):
        machine = _Machine()
        for ask in (
            self._work().start_in(None, service=machine, node="laptop"),
            self._work().check("/srv", service=machine, node="laptop"),
        ):
            with pytest.raises(HTTPException) as refused:
                await ask
            assert "No folder on laptop is open" in (refused.value.detail["message"])
        assert machine.asked == []

    async def test_a_machine_that_is_away_starts_nothing(self, host):
        work = self._work("laptop: /srv")
        away = SimpleNamespace(host=HostEngine(HostConfig(), WebSocketTransport()))
        with pytest.raises(HTTPException) as refused:
            await work.start_in("/srv", service=away, node="laptop")
        assert refused.value.status_code == 404
        assert "laptop" in refused.value.detail

    def test_typed_commands_take_the_folders_of_their_machine_along(self, host):
        work = self._work(f"laptop: {host.open}", named=[host.closed])
        authority = CommandAuthority("user:1", False, work.by_machine())
        there = CommandAuthority.from_body(authority.to_body("laptop"))
        assert there.open_here == OpenFolders((str(host.open),))
        here = CommandAuthority.from_body(authority.to_body("_host"))
        assert here.open_here.named == (str(host.closed),)
        # A machine without named folders stays closed instead of unlimited.
        nowhere = CommandAuthority.from_body(authority.to_body("tower"))
        assert nowhere.open_here == OpenFolders()
        free = CommandAuthority.from_body(CommandAuthority().to_body("tower"))
        assert free.open_here is None


def test_a_message_that_waited_has_the_rights_of_now(host):
    app = _app()
    admin = CommandAuthority("user:3", True)
    assert rights_now(app, BOSS, admin) == admin
    # What was typed without the rights of an operator does not gain them.
    typed = CommandAuthority("user:3", False)
    assert rights_now(app, BOSS, typed) == typed
    with connection() as conn:
        set_role(conn, BOSS, "user")
        set_kind(conn, BOSS, "limited")
        set_folders(conn, BOSS, [f"laptop: {host.open}"])
    now = rights_now(app, BOSS, admin)
    assert (now.principal, now.is_operator) == ("user:3", True)
    assert now.folders["laptop"] == OpenFolders((str(host.open),))
    # Nobody sends in the name of an account that is off or gone.
    with connection() as conn:
        set_active(conn, BOSS, False)
        delete_user(conn, TESS)
    assert rights_now(app, BOSS, admin) is None
    assert rights_now(app, TESS, admin) is None
    assert rights_now(app, None, admin) == CommandAuthority("user:anonymous", False)
    # The node of an account asks for them.
    node = create_app().state.scopes.get_or_create(ANN)
    assert node.service.messages.renew(admin).folders is not None
    asyncio.run(node.stop())
