"""``/api/app/at-login``: the start at login of the server that is asked."""

import asyncio
import platform

import pytest
from fastapi.testclient import TestClient

import kohakuterrarium.serving.web as web
from kohakuterrarium.api.auth.accounts.users import create_user
from kohakuterrarium.api.auth.config import AuthConfig
from kohakuterrarium.api.auth.db import (
    _reset_migration_state_for_tests,
    connection,
    ensure_migrated,
)
from kohakuterrarium.hosting.at_login.server import ServerStart
from kohakuterrarium.studio.identity.changed import settings_stamp
from kohakuterrarium.utils.config_dir import config_path
from tests.helpers.system.login_starts import SYSTEMS, use_system

URL = "/api/app/at-login"
NONE = {
    "supported": False,
    "on": False,
    "gone": "",
    "to_outlive_logout": "",
    "can_switch": False,
    "computer": "",
}


@pytest.fixture
def system(monkeypatch):
    return use_system(monkeypatch, "win32")


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "home"))
    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path / "sessions"))
    monkeypatch.delenv("KT_AUTH_DB", raising=False)
    _reset_migration_state_for_tests()
    return tmp_path / "home"


@pytest.fixture
def serve(home, tmp_path, monkeypatch):
    """Start a server up to the moment where it would listen; returns its app."""

    def start(**options):
        apps = []

        async def startup(server, **_more):
            server.started = True
            apps.append(server.config.app)

        page = tmp_path / "page"
        page.mkdir(exist_ok=True)
        (page / "index.html").write_text("<html></html>", encoding="utf-8")
        monkeypatch.setattr(web, "WEB_DIST_DIR", page)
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


@pytest.mark.parametrize("name", sorted(SYSTEMS))
def test_the_page_switches_it_as_the_server_was_started(serve, home, monkeypatch, name):
    system = use_system(monkeypatch, name)
    here = _client(
        serve(port=9000, mode="lab-host", lab_bind="0.0.0.0:8100", lab_token="s3cret")
    )
    off = {**NONE, "supported": True, "can_switch": True}
    assert here.get(URL).json() == off
    before = settings_stamp()
    now = here.put(URL, json={"on": True}).json()
    assert settings_stamp() != before, "the other open pages do not hear of it"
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
    assert here.put(URL, json={"on": False}).json() == off
    assert system.names(start.PREFIX) == []


@pytest.mark.parametrize(
    "caller, headers",
    [("192.168.1.9", {}), ("127.0.0.1", {"X-Forwarded-For": "192.168.1.9"})],
)
def test_who_runs_it_switches_it_from_any_device(system, serve, caller, headers):
    client = _client(serve(), caller)
    # Its page names the computer that is meant.
    off = client.get(URL, headers=headers).json()
    assert off["can_switch"] and off["computer"] == platform.node()
    now = client.put(URL, json={"on": True}, headers=headers).json()
    assert now == {**off, "on": True, "to_outlive_logout": now["to_outlive_logout"]}
    assert len(system.names(ServerStart.PREFIX)) == 1


def test_it_takes_the_admin_token_like_every_setting(system, serve):
    app = serve()
    app.state.auth_config = AuthConfig(admin_token="a")
    client = _client(app)
    # The page offers it, and asks for the token at the change.
    assert client.get(URL).json()["can_switch"] is True
    refused = client.put(URL, json={"on": True})
    assert refused.json()["detail"]["error"] == "admin_required"
    assert system.names(ServerStart.PREFIX) == []
    admin = {"X-Admin-Token": "a"}
    assert client.put(URL, json={"on": True}, headers=admin).json()["on"] is True


def test_an_ordinary_account_only_sees_it(system, serve):
    app = serve()
    app.state.auth_config = AuthConfig(multi_user="required")
    ensure_migrated()
    clients = {}
    with connection() as conn:
        for role in ("admin", "user"):
            create_user(conn, role, "pass-word-1", role=role, bcrypt_rounds=4)
    for role in ("admin", "user"):
        clients[role] = _client(app, "192.168.1.9")
        assert clients[role].get(URL).status_code == 401
        login = {"username": role, "password": "pass-word-1"}
        assert clients[role].post("/api/auth/login", json=login).status_code == 200
    assert clients["admin"].put(URL, json={"on": True}).json()["on"] is True
    ServerStart(config_path()).order_file.unlink()
    assert clients["admin"].get(URL).json()["gone"]
    # Nothing of the computer: neither its name nor its files.
    seen = clients["user"].get(URL).json()
    assert seen == {**NONE, "supported": True, "on": True}
    assert clients["user"].put(URL, json={"on": False}).status_code == 403
    assert len(system.names(ServerStart.PREFIX)) == 1


def test_a_server_that_cannot_start_so_offers_nothing(system, serve, monkeypatch):
    dev = _client(serve(dev=True))
    assert dev.get(URL).json() == NONE
    assert dev.put(URL, json={"on": True}).status_code == 409
    monkeypatch.setattr(
        "kohakuterrarium.hosting.at_login.worker.login_entries", lambda: None
    )
    assert _client(serve()).get(URL).json() == NONE
