"""Who may turn accounts on or off on a running server, and what a refusal leaves."""

import pytest

from kohakuterrarium.api.app import create_app
from kohakuterrarium.api.auth.accounts.users import create_user, list_users
from kohakuterrarium.api.auth.config import AuthConfig
from kohakuterrarium.api.auth.db import (
    _reset_migration_state_for_tests,
    connection,
    ensure_migrated,
)
from kohakuterrarium.api.deps import set_service
from tests.helpers.network.one_loop_client import one_loop_client

ACCOUNT = {"username": "ada", "password": "right"}
ON, OFF = "/api/auth/accounts/on", "/api/auth/accounts/off"


@pytest.fixture
def server(tmp_path, monkeypatch):
    monkeypatch.setenv("KT_AUTH_DB", str(tmp_path / "auth.db"))
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
    monkeypatch.delenv("KT_AUTH_MULTI_USER", raising=False)
    _reset_migration_state_for_tests()
    ensure_migrated()

    def make(**auth):
        app = create_app()
        app.state.auth_config = AuthConfig(**{"bcrypt_rounds": 4} | auth)
        return one_loop_client(app, base_url="http://127.0.0.1:8001")

    yield make
    set_service(None)
    _reset_migration_state_for_tests()


def _names() -> list[str]:
    with connection() as conn:
        return [user.username for user in list_users(conn)]


@pytest.mark.parametrize(
    "account, error",
    [
        ({"username": "ada", "password": "a guess"}, "wrong_password"),
        ({"username": "ben", "password": "right"}, "username_taken"),
        ({"username": "off", "password": "right"}, "username_taken"),
        ({"username": "a b", "password": "right"}, "username_invalid"),
    ],
    ids=["wrong password", "no administrator", "switched off", "not a name"],
)
def test_only_a_new_name_or_an_administrator_turns_them_on(server, account, error):
    with connection() as conn:
        create_user(conn, "ada", "right", role="admin", bcrypt_rounds=4)
        create_user(conn, "ben", "right", bcrypt_rounds=4)
        off = create_user(conn, "off", "right", role="admin", bcrypt_rounds=4)
        conn.execute("UPDATE users SET is_active = 0 WHERE id = ?", (off.id,))
        conn.commit()
    with server() as client:
        answer = client.post(ON, json=account)
        assert answer.json()["detail"]["error"] == error
        said = client.get("/api/auth/accounts").json()
        assert said == {"on": False, "given": False, "administrators": ["ada"]}
        assert client.get("/api/sessions/active").status_code == 200
    assert _names() == ["ada", "ben", "off"]


def test_what_cannot_be_saved_changes_nothing(server, tmp_path):
    (tmp_path / "config.toml").write_text('stray = "value"\n', encoding="utf-8")
    with server() as client:
        answer = client.post(ON, json=ACCOUNT)
        assert answer.json()["detail"]["error"] == "config_toml_unsupported_shape"
        assert client.get("/api/sessions/active").status_code == 200
    assert _names() == []


@pytest.mark.parametrize("given", ["required", "off"])
def test_the_start_of_the_server_decides_when_it_says_so(server, monkeypatch, given):
    monkeypatch.setenv("KT_AUTH_MULTI_USER", given)
    with server() as client:
        assert client.get("/api/auth/accounts").json()["given"] is True
        assert client.post(ON, json=ACCOUNT).status_code == 409
    assert _names() == []


def test_where_there_is_an_admin_token_only_its_holder_does_it(server):
    with server(admin_token="secret") as client:
        for method, url in (("GET", "/api/auth/accounts"), ("POST", ON), ("POST", OFF)):
            body = ACCOUNT if url == ON else None
            assert client.request(method, url, json=body).status_code == 401, url
        assert _names() == []
        token = {"X-Admin-Token": "secret"}
        assert client.post(ON, json=ACCOUNT, headers=token).is_success
        again = client.post(ON, json=ACCOUNT, headers=token)
        assert again.json()["detail"]["error"] == "accounts_already"
        assert client.post(OFF, headers=token).json() == {"on": False}
        client.cookies.clear()
        assert client.get("/api/sessions/active").status_code == 200
