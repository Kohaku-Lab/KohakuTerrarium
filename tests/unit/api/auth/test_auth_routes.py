"""``/api/auth``: joining, signing in, own tokens, and what an administrator does."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from kohakuterrarium.api.auth import router as auth_router
from kohakuterrarium.api.auth.accounts.users import create_user
from kohakuterrarium.api.auth.config import AuthConfig, load_auth_config
from kohakuterrarium.api.auth.db import (
    _reset_migration_state_for_tests,
    connection,
    ensure_migrated,
)
from kohakuterrarium.api.auth.login_routes import router as login_router

ANN = {"username": "ann", "password": "x"}
BOSS = {"username": "boss", "password": "x"}


@pytest.fixture
def server(tmp_path, monkeypatch):
    """``server(...)`` is a browser of its own, with those settings from then on."""
    monkeypatch.setenv("KT_AUTH_DB", str(tmp_path / "auth.db"))
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
    _reset_migration_state_for_tests()
    ensure_migrated()
    app = FastAPI()
    app.include_router(auth_router, prefix="/api/auth")
    app.include_router(login_router, prefix="/api/auth")

    def browser(login=None, **auth):
        if auth or not hasattr(app.state, "auth_config"):
            settings = {"multi_user": "required", "registration": "open"} | auth
            app.state.auth_config = AuthConfig(bcrypt_rounds=4, **settings)
        client = TestClient(app, base_url="http://testserver/api/auth/")
        if login:
            assert client.post("login", json=login).status_code == 200
        return client

    yield browser
    _reset_migration_state_for_tests()


@pytest.fixture
def boss(server):
    with connection() as conn:
        create_user(conn, **BOSS, role="admin", bcrypt_rounds=4)
    return server(BOSS)


def _error(answer):
    return answer.status_code, answer.json()["detail"]["error"]


class TestCapabilities:
    @pytest.mark.parametrize("mode", ["off", "optional", "required"])
    @pytest.mark.parametrize("tokens", [{}, {"host_token": "S1", "admin_token": "S2"}])
    def test_it_says_what_is_on_and_no_secret(self, server, mode, tokens):
        client = server(multi_user=mode, registration="invite_only", **tokens)
        answer = client.get("capabilities")
        assert answer.json()["auth"] == {
            "own_home": True,
            "host_token": {"enabled": bool(tokens), "loopback_bypass": True},
            "admin_token": {"enabled": bool(tokens)},
            "multi_user": {
                "enabled": mode != "off",
                "mode": mode,
                "registration": "invite_only",
            },
            "contact": "",
        }
        assert "S1" not in answer.text and "S2" not in answer.text


class TestOwnAccount:
    @pytest.mark.parametrize("route", ["register", "login"])
    @pytest.mark.parametrize("kind", [None, "api"])
    def test_a_browser_gets_a_cookie_and_a_program_a_token(self, server, route, kind):
        client = server()
        if route == "login":
            client.post("register", json=ANN)
            client.cookies.clear()
        answer = client.post(route, json=ANN | ({"client_kind": kind} if kind else {}))
        assert answer.json()["user"]["username"] == "ann"
        assert client.get("me").json()["username"] == "ann"
        assert ("token" in answer.json()) is (kind == "api")
        if kind:
            login = {"Authorization": f"Bearer {answer.json()['token']}"}
            assert server().get("me", headers=login).json()["username"] == "ann"
        assert client.post("logout").status_code == 200
        assert client.get("me").status_code == 401
        assert client.post("logout").status_code == 200

    @pytest.mark.parametrize(
        "settings, body, refusal",
        [
            ({}, {"username": "ANN"}, (409, "username_taken")),
            ({}, {"username": "has space"}, (400, "username_invalid")),
            ({"registration": "admin_only"}, {}, (403, "registration_admin_only")),
            ({"registration": "invite_only"}, {}, (400, "invitation_required")),
            (
                {"registration": "invite_only"},
                {"invitation_token": "garbage"},
                (400, "invitation_invalid"),
            ),
            ({"multi_user": "off"}, {}, (400, "multi_user_disabled")),
        ],
    )
    def test_who_cannot_join(self, server, settings, body, refusal):
        server().post("register", json=ANN)
        client = server(**settings)
        new = {"username": "bob", "password": "x"}
        assert _error(client.post("register", json=new | body)) == refusal

    def test_who_cannot_sign_in(self, server):
        client = server()
        client.post("register", json=ANN)
        client.cookies.clear()
        wrong = [ANN | {"password": "y"}, ANN | {"username": "nobody"}]
        refused = [client.post("login", json=body) for body in wrong]
        assert [answer.status_code for answer in refused] == [401, 401]
        # The answer does not tell which of the two was wrong.
        assert refused[0].text == refused[1].text
        client = server(multi_user="off")
        assert client.post("login", json=ANN).status_code == 400
        assert _error(client.get("me")) == (401, "multi_user_disabled")

    def test_a_new_password_needs_the_old_one(self, server):
        client = server()
        client.post("register", json=ANN)
        change = {"current_password": "no", "new_password": "new"}
        assert client.post("me/password", json=change).status_code == 401
        change["current_password"] = ANN["password"]
        assert client.post("me/password", json=change).status_code == 200
        assert client.post("login", json=ANN).status_code == 401
        assert server(ANN | {"password": "new"}).get("me").status_code == 200

    def test_a_token_is_shown_once_and_works_until_it_is_taken_back(self, server):
        client = server()
        client.post("register", json=ANN)
        made = client.post("tokens", json={"name": "kt-cli"}).json()
        [listed] = client.get("tokens").json()["tokens"]
        assert listed["name"] == "kt-cli" and made["token"] not in str(listed)
        login = {"Authorization": f"Bearer {made['token']}"}
        assert server().get("me", headers=login).json()["username"] == "ann"
        assert client.delete(f"tokens/{made['id']}").status_code == 200
        assert server().get("me", headers=login).status_code == 401
        assert client.delete(f"tokens/{made['id']}").status_code == 404


class TestAdministrator:
    def test_an_ordinary_account_does_none_of_it(self, server):
        client = server()
        client.post("register", json=ANN)
        for method, path, body in (
            ("GET", "users", None),
            ("POST", "users", ANN),
            ("PATCH", "users/1", {"role": "admin"}),
            ("DELETE", "users/1", None),
            ("GET", "invitations", None),
            ("POST", "invitations", {"role": "user"}),
            ("DELETE", "invitations/1", None),
            ("GET", "admin/token-status", None),
            ("POST", "admin/rotate-host-token", None),
            ("POST", "admin/rotate-admin-token", None),
            ("PUT", "admin/registration", {"mode": "open"}),
        ):
            answer = client.request(method, path, json=body)
            assert answer.status_code == 403, (method, path)

    def test_accounts_are_made_changed_and_removed(self, server, boss):
        made = boss.post("users", json=ANN | {"role": "user"}).json()["user"]
        path = f"users/{made['id']}"
        ann = server(ANN)
        changed = boss.patch(path, json={"role": "admin"}).json()["user"]
        assert changed["role"] == "admin" and ann.get("users").status_code == 200
        boss.patch(path, json={"is_active": False})
        assert ann.get("me").status_code == 401
        boss.patch(path, json={"is_active": True})
        # The old login does not come back with the account.
        assert ann.get("me").status_code == 401
        ann = server(ANN)
        assert boss.delete(path).status_code == 200
        assert ann.get("me").status_code == 401
        for gone in (boss.patch(path, json={"role": "user"}), boss.delete(path)):
            assert gone.status_code == 404
        names = [user["username"] for user in boss.get("users").json()["users"]]
        assert names == ["boss"]

    def test_the_last_administrator_stays(self, boss):
        path = f"users/{boss.get('me').json()['id']}"
        for change in ({"role": "user"}, {"is_active": False}):
            assert _error(boss.patch(path, json=change)) == (400, "last_admin")
        assert boss.delete(path).status_code == 400
        assert boss.get("users").status_code == 200

    def test_an_invitation_is_shown_once_and_makes_one_account(self, server, boss):
        made = boss.post("invitations", json={"role": "user"}).json()
        [listed] = boss.get("invitations").json()["invitations"]
        assert made["token"] not in str(listed)
        guest = server(registration="invite_only")
        body = ANN | {"invitation_token": made["token"]}
        assert guest.post("register", json=body).status_code == 200
        again = guest.post("register", json=body | {"username": "bob"})
        assert _error(again) == (400, "invitation_invalid")
        # A used one is a record and cannot be taken back.
        assert boss.delete(f"invitations/{made['id']}").status_code == 404
        other = boss.post("invitations", json={"role": "user"}).json()
        assert boss.delete(f"invitations/{other['id']}").status_code == 200
        body = {"username": "bob", "password": "x", "invitation_token": other["token"]}
        assert guest.post("register", json=body).status_code == 400

    @pytest.mark.parametrize("field", ["host_token", "admin_token"])
    def test_a_new_token_counts_at_once_and_after_a_restart(self, boss, field):
        route = f"admin/rotate-{field.replace('_', '-')}"
        earlier, made = (boss.post(route).json()["token"] for _ in range(2))
        assert earlier != made and len(made) >= 64
        assert getattr(boss.app.state.auth_config, field) == made
        assert getattr(load_auth_config(), field) == made
        status = boss.get("admin/token-status").json()
        assert status[field] == {"enabled": True, "tail": made[-6:]}
        other = {"host_token": "admin_token", "admin_token": "host_token"}[field]
        assert status[other]["enabled"] is False

    def test_a_file_that_cannot_be_written_whole_is_left_alone(self, boss, tmp_path):
        text = 'version = 7\n\n[auth]\nhost_token = "old"\n'
        (tmp_path / "config.toml").write_text(text, encoding="utf-8")
        refused = boss.post("admin/rotate-host-token")
        assert _error(refused) == (400, "config_toml_unsupported_shape")
        assert (tmp_path / "config.toml").read_text(encoding="utf-8") == text

    def test_registration_ends_for_the_next_request_and_after_a_restart(
        self, server, boss
    ):
        body = {"mode": "invite_only"}
        assert boss.put("admin/registration", json=body).json() == body
        assert server().post("register", json=ANN).status_code == 400
        assert load_auth_config().registration == "invite_only"
        wrong = boss.put("admin/registration", json={"mode": "nobody"})
        assert wrong.status_code == 422
