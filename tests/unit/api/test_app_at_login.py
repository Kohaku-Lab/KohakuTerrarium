"""``/api/app/at-login``: the start at login of the server that is asked."""

import asyncio

import pytest
from fastapi.testclient import TestClient

import kohakuterrarium.serving.web as web
from kohakuterrarium.api.auth.config import AuthConfig
from kohakuterrarium.api.auth.db import (
    _reset_migration_state_for_tests,
    connection,
    ensure_migrated,
)
from kohakuterrarium.api.auth.users import create_user
from kohakuterrarium.serving.at_login.server import ServerStart
from tests.helpers.login_starts import SYSTEMS, use_system

URL = "/api/app/at-login"
NONE = {
    "supported": False,
    "on": False,
    "gone": "",
    "to_outlive_logout": "",
    "can_switch": False,
}


@pytest.fixture(params=sorted(SYSTEMS))
def system(request, monkeypatch):
    return use_system(monkeypatch, request.param)


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "home"))
    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path / "sessions"))
    monkeypatch.delenv("KT_AUTH_DB", raising=False)
    _reset_migration_state_for_tests()
    return tmp_path / "home"


@pytest.fixture
def serve(home, monkeypatch):
    """Start a server up to the moment where it would listen; returns its app."""

    def start(**options):
        apps = []

        async def startup(server, **_more):
            server.started = True
            apps.append(server.config.app)

        monkeypatch.setattr(web, "enable_stderr_logging", lambda _level: None)
        monkeypatch.setattr(web, "set_level", lambda _level: None)
        monkeypatch.setattr(web, "find_free_port", lambda **_options: 9123)
        monkeypatch.setattr(web.uvicorn.Server, "startup", startup)
        monkeypatch.setattr(
            web.uvicorn.Server, "run", lambda server: asyncio.run(server.startup())
        )
        web.run_web_server(**options)
        return apps[0]

    return start


def _client(app, address="127.0.0.1"):
    return TestClient(app, client=(address, 5000), base_url="http://127.0.0.1:9123")


def test_the_page_switches_it_as_the_server_was_started(system, serve, home):
    here = _client(
        serve(port=9000, mode="lab-host", lab_bind="0.0.0.0:8100", lab_token="s3cret")
    )
    off = {**NONE, "supported": True, "can_switch": True}
    assert here.get(URL).json() == off
    now = here.put(URL, json={"on": True}).json()
    assert (now["on"], now["gone"], now["can_switch"]) == (True, "", True)
    assert here.get(URL).json() == now

    start = ServerStart(home)
    assert system.names(start.PREFIX) == [start.name]
    # The port that was asked for, not the free one found this time.
    assert start.options() == [
        *("--port", "9000", "--mode", "lab-host"),
        *("--lab-bind", "0.0.0.0:8100"),
    ]
    assert start.order()["env"]["KT_LAB_TOKEN"] == "s3cret"

    start.order_file.unlink()
    assert here.get(URL).json()["gone"] == str(start.order_file)
    # Who is elsewhere sees that it is on, and nothing of this computer.
    away = _client(here.app, "192.168.1.9").get(URL).json()
    assert away == {**NONE, "supported": True, "on": True}
    assert here.put(URL, json={"on": False}).json() == off
    assert system.names(start.PREFIX) == []


@pytest.mark.parametrize(
    "caller, headers",
    [
        ("192.168.1.9", {}),
        ("127.0.0.1", {"Origin": "https://evil.example"}),
        ("127.0.0.1", {"X-Forwarded-For": "192.168.1.9"}),
    ],
)
def test_only_the_computer_itself_switches_it(system, serve, caller, headers):
    app = serve()
    # Also where the owner lets everybody in.
    app.state.auth_config = AuthConfig(refuse_public_without_login=False)
    client = _client(app, caller)
    refused = client.put(URL, json={"on": True}, headers=headers)
    assert refused.status_code == 403
    assert refused.json()["detail"]["error"] == "only_at_computer"
    assert client.get(URL, headers=headers).json()["can_switch"] is False
    assert system.names(ServerStart.PREFIX) == []


def test_an_ordinary_account_only_sees_it(system, serve):
    app = serve()
    app.state.auth_config = AuthConfig(multi_user="required")
    ensure_migrated()
    seen = {}
    with connection() as conn:
        for role in ("admin", "user"):
            create_user(conn, role, "pass-word-1", role=role, bcrypt_rounds=4)
    for role in ("user", "admin"):
        client = _client(app)
        assert client.get(URL).status_code == 401
        login = {"username": role, "password": "pass-word-1"}
        assert client.post("/api/auth/login", json=login).status_code == 200
        seen[role] = client.get(URL).json()["can_switch"]
        seen[role, "put"] = client.put(URL, json={"on": True}).status_code
    assert seen == {"user": False, ("user", "put"): 403} | {
        "admin": True,
        ("admin", "put"): 200,
    }


def test_a_server_that_cannot_start_so_offers_nothing(system, serve, monkeypatch):
    dev = _client(serve(dev=True))
    assert dev.get(URL).json() == NONE
    assert dev.put(URL, json={"on": True}).status_code == 409
    monkeypatch.setattr(
        "kohakuterrarium.serving.at_login.worker.login_entries", lambda: None
    )
    assert _client(serve()).get(URL).json() == NONE
