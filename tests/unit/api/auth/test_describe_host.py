"""``GET /api/auth/host``: what a client learns with the logins it has, and the
cookie that loads pictures and downloads on the host's own page.

The whole application is mounted, because the order of its middleware decides what
a page on another address can read of a refusal.
"""

import platform

import pytest

from kohakuterrarium import __version__
from kohakuterrarium.api.app import create_app
from kohakuterrarium.api.auth.accounts.tokens import create_token
from kohakuterrarium.api.auth.accounts.users import create_user
from kohakuterrarium.api.auth.config import AuthConfig
from kohakuterrarium.api.auth.logins import begin_login
from kohakuterrarium.api.auth.db import (
    _reset_migration_state_for_tests,
    connection,
    ensure_migrated,
)
from kohakuterrarium.api.deps import set_service

from tests.helpers.network.one_loop_client import one_loop_client

HOST = "/api/auth/host"
TOKEN = {"X-KT-Host-Token": "host"}


@pytest.fixture
def bearer(tmp_path, monkeypatch) -> dict[str, str]:
    """The account login of a user, without the host token."""
    monkeypatch.setenv("KT_AUTH_DB", str(tmp_path / "auth.db"))
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
    _reset_migration_state_for_tests()
    ensure_migrated()
    with connection() as conn:
        user = create_user(conn, "ann", "x", bcrypt_rounds=4)
        token, _row = create_token(conn, user.id, "test")
    yield {"Authorization": f"Bearer {token}"}
    set_service(None)
    _reset_migration_state_for_tests()


def _client(**auth):
    app = create_app()
    app.state.auth_config = AuthConfig(
        **{"host_token": "host"} | auth, loopback_bypass=False
    )
    return one_loop_client(app)


def test_the_token_opens_it_and_a_page_elsewhere_can_read_the_refusal(bearer):
    with _client() as client:
        elsewhere = {"Origin": "http://other.example"}
        for headers in ({}, {"X-KT-Host-Token": "wrong"}):
            refused = client.get(HOST, headers=elsewhere | headers)
            assert refused.status_code == 401
            assert refused.headers["x-auth-required"] == "host"
            assert refused.headers["access-control-allow-origin"] == "*"
            exposed = refused.headers["access-control-expose-headers"]
            assert "X-Auth-Required" in exposed
            assert "set-cookie" not in refused.headers
        body = client.get(HOST, headers=TOKEN).json()
        assert body == {
            "name": platform.node(),
            "version": __version__,
            "admin_token": "off",
            "user": None,
        }


def test_it_tells_what_the_admin_token_and_the_account_are_worth(bearer):
    with _client(admin_token="admin", multi_user="required") as client:
        anonymous = client.get(HOST, headers=TOKEN).json()
        assert (anonymous["name"], anonymous["user"]) == ("", None)
        assert anonymous["admin_token"] == "missing"
        wrong = client.get(HOST, headers=TOKEN | {"X-Admin-Token": "no"}).json()
        assert wrong["admin_token"] == "wrong"
        known = client.get(HOST, headers=TOKEN | bearer | {"X-Admin-Token": "admin"})
        assert known.json()["admin_token"] == "valid"
        assert known.json()["user"]["username"] == "ann"
        assert known.json()["name"] == platform.node()


def test_its_cookie_reads_but_neither_writes_nor_proves_the_token(bearer):
    with _client() as client:
        answer = client.get(HOST, headers=TOKEN)
        cookie = answer.headers["set-cookie"]
        assert "HttpOnly" in cookie and "SameSite=strict" in cookie
        assert "host;" not in cookie.split("=", 1)[1]

        # The client keeps the cookie, as a browser does.
        assert client.get("/api/configs/server-info").status_code == 200
        assert client.post("/api/auth/socket-ticket").status_code == 401
        assert client.get(HOST).status_code == 401

        client.app.state.auth_config = AuthConfig(
            host_token="new", loopback_bypass=False
        )
        assert client.get("/api/configs/server-info").status_code == 401


def test_every_page_makes_the_cookie_of_a_login_last_as_long_as_the_login(bearer):
    """Each use moves the end of the login on; a cookie that ended 90 days after the
    password was typed would end it for that browser."""
    with connection() as conn:
        user = create_user(conn, "bob", "x", bcrypt_rounds=4)
        login, _ = begin_login(conn, user.id, "phone", expire_hours=1, with_token=False)
    auth = {"host_token": "", "multi_user": "required", "session_expire_hours": 48}
    with _client(**auth) as client:
        with connection() as conn:
            conn.execute("UPDATE sessions SET last_seen = NULL")
            conn.commit()
        sent = {"Cookie": f"kt_session={login.session_id}"}
        renewed = client.get(HOST, headers=sent)
        assert renewed.json()["user"]["username"] == "bob"
        assert renewed.headers["set-cookie"].startswith(f"{sent['Cookie']};")
        assert renewed.headers["x-session-expires"] > login.expires_at
        # A phone that leaves its Wi-Fi asks from another address from then on.
        for address in ("192.168.1.7", "203.0.113.9"):
            with one_loop_client(client.app, client=(address, 5000)) as moved:
                assert moved.get(HOST, headers=sent).json()["user"]["username"] == "bob"


def test_a_caller_let_in_without_the_token_gets_no_cookie(bearer):
    with _client(host_token="") as client:
        answer = client.get(HOST)
        assert answer.status_code == 200
        assert "set-cookie" not in answer.headers

    app = create_app()
    app.state.auth_config = AuthConfig(host_token="host")
    with one_loop_client(app, client=("127.0.0.1", 5000)) as client:
        answer = client.get(HOST)
        assert answer.status_code == 200
        assert "set-cookie" not in answer.headers
        assert "set-cookie" in client.get(HOST, headers=TOKEN).headers
