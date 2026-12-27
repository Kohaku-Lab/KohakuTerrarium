"""Machines that call a server with accounts: whose each is, and how long it may come back.

Ada and Mira each lend a machine that calls itself ubuntu. Mira lets hers go; Ada's holds
its line for more than a day, breaks off and comes back, also while the server has not yet
seen that the old line is dead, and once it hangs up before it is let in. At last Mira's account goes, and her other machine with it.
"""

import asyncio
import contextlib

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

import kohakuterrarium.api.app as app_module
from kohakuterrarium.api import deps
from kohakuterrarium.api.auth.accounts.users import create_user
from kohakuterrarium.api.auth.config import AuthConfig
from kohakuterrarium.api.auth.db import (
    _reset_migration_state_for_tests,
    connection,
    ensure_migrated,
)
from kohakuterrarium.hypha.calling.desk import CallDesk

pytestmark = pytest.mark.timeout(120)

HOUR = 3600.0
ADDRESS = "http://kt.example"


@pytest.fixture
def now():
    return [0.0]


@pytest.fixture
def client(monkeypatch, tmp_path, now):
    monkeypatch.setenv("KT_AUTH_DB", str(tmp_path / "auth.db"))
    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path / "kt" / "sessions"))
    monkeypatch.setattr(app_module, "CallDesk", lambda: CallDesk(lambda: now[0]))
    _reset_migration_state_for_tests()
    ensure_migrated()
    deps.set_service(None)
    app = app_module.create_app()
    app.state.auth_config = AuthConfig(multi_user="required", bcrypt_rounds=4)
    with TestClient(app) as client:
        yield client
    deps.set_service(None)
    _reset_migration_state_for_tests()


class Account:
    """A person at the page of the server, and the machines that person lends."""

    def __init__(self, client, name, role):
        with connection() as conn:
            user = create_user(conn, name, f"{name}-pass-1", role=role, bcrypt_rounds=4)
        self.client, self.id = client, user.id
        client.cookies.clear()
        login = {"username": name, "password": f"{name}-pass-1"}
        assert client.post("/api/auth/login", json=login).is_success
        self.cookies = dict(client.cookies)

    def asks(self, method, path, **body):
        self.client.cookies.clear()
        self.client.cookies.update(self.cookies)
        answer = self.client.request(method, path, **body)
        self.client.cookies.clear()
        assert answer.is_success, answer.text
        return answer.json()

    def code(self):
        lines = self.asks("POST", "/api/places/calls", json={"address": ADDRESS})
        return lines["lines"][0]["code"]

    def machines(self):
        return self.asks("GET", "/api/places")["callers"]


def _calls(client, key, mark):
    """The line of a machine that calls with a code or with what it got to come back."""
    address = f"/hand/line?name=ubuntu&mark={mark * 16}"
    return client.websocket_connect(address, headers={"X-KT-Hand": key})


def _hangs_up_at_the_door(client, key):
    """It calls and is gone before the server has let it in."""

    async def receive():
        return {"type": "websocket.connect"}

    async def send(message):
        raise OSError("the client is gone")

    scope = {
        "type": "websocket",
        "path": "/hand/line",
        "headers": [(b"x-kt-hand", key.encode())],
        "query_string": b"name=ubuntu&mark=" + b"a" * 16,
    }

    async def call():
        with contextlib.suppress(OSError):
            await asyncio.wait_for(client.app(scope, receive, send), 20)

    client.portal.call(call)


def _token(line):
    return dict(line.extra_headers)[b"x-kt-again"].decode()


def test_a_machine_is_of_one_account_and_comes_back_as_long_as_it_may(client, now):
    ada, mira = Account(client, "ada", "admin"), Account(client, "mira", "user")
    with (
        _calls(client, ada.code(), "a") as hers,
        _calls(client, mira.code(), "b") as other,
    ):
        assert ada.machines() == mira.machines() == ["ubuntu"]
        gone, token = _token(other), _token(hers)
        mira.asks("DELETE", "/api/places/callers/ubuntu")
        assert mira.machines() == [] and ada.machines() == ["ubuntu"]
        now[0] += 25 * HOUR
    with pytest.raises(WebSocketDisconnect), _calls(client, gone, "b"):
        pass

    now[0] += 23 * HOUR
    with _calls(client, token, "a") as old:
        # The machine lost its network, and the server still has the old line; a day
        # later once more.
        with _calls(client, token, "a") as newer:
            assert old.receive()["type"] == "websocket.close"
            assert ada.machines() == ["ubuntu"]
            now[0] += 25 * HOUR
            with _calls(client, token, "a"):
                assert newer.receive()["type"] == "websocket.close"
                assert ada.machines() == ["ubuntu"]
    _hangs_up_at_the_door(client, token)
    now[0] += 25 * HOUR
    with pytest.raises(WebSocketDisconnect), _calls(client, token, "a"):
        pass

    with _calls(client, mira.code(), "c") as second:
        left = _token(second)
    ada.asks("DELETE", f"/api/auth/users/{mira.id}")
    with pytest.raises(WebSocketDisconnect), _calls(client, left, "c"):
        pass
