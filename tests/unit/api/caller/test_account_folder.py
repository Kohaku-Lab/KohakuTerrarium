"""Every account has a work folder of its own, and starts there."""

from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from kohakuterrarium.api.app import create_app
from kohakuterrarium.api.auth.accounts.tokens import create_token
from kohakuterrarium.api.auth.accounts.users import create_user
from kohakuterrarium.api.auth.config import AuthConfig
from kohakuterrarium.api.auth.db import (
    _reset_migration_state_for_tests,
    connection,
    ensure_migrated,
)
from kohakuterrarium.api.auth.nodes.scopes import Scopes, user_is_admin
from kohakuterrarium.api.caller.account_folder import account_folder, start_folder
from kohakuterrarium.api.deps import set_service

ROUNDS = 4
ANN, BOSS = 1, 2
CONFIG = "name: probe\nsystem_prompt: hi\ninput: {type: none}\noutput: {type: stdout}\n"
RECIPE = "terrarium:\n  name: team\n  creatures:\n    - name: probe\n      base_config: ./probe\n"
INFO = "/api/configs/server-info"


@pytest.fixture
def host(tmp_path, monkeypatch):
    """A user and an administrator on a server that works in ``server``."""
    root = tmp_path / "config"
    for name in ("config", "server", "other", "probe"):
        (tmp_path / name).mkdir()
    (tmp_path / "probe" / "config.yaml").write_text(CONFIG, "utf-8")
    (tmp_path / "terrarium.yaml").write_text(RECIPE, "utf-8")
    monkeypatch.setenv("KT_CONFIG_DIR", str(root))
    for name in ("KT_AUTH_DB", "KT_SESSION_DIR"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.chdir(tmp_path / "server")
    _reset_migration_state_for_tests()
    ensure_migrated()
    set_service(None)
    with connection() as conn:
        create_user(conn, "ann", "x", bcrypt_rounds=ROUNDS)
        create_user(conn, "boss", "x", role="admin", bcrypt_rounds=ROUNDS)
    yield SimpleNamespace(
        root=root,
        top=tmp_path,
        server=tmp_path / "server",
        work=lambda user: root / "users" / str(user) / "work",
    )
    set_service(None)
    _reset_migration_state_for_tests()


def _app(mode="required"):
    app = create_app()
    app.state.scopes = Scopes(max_active=4, admin_resolver=user_is_admin)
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
