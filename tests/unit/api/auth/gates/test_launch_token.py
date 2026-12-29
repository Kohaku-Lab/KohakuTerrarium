"""Desktop launch token: one-time exchange for a session cookie of this page only."""

import os

import pytest
from starlette.applications import Starlette
from starlette.responses import PlainTextResponse
from starlette.routing import Route, WebSocketRoute
from starlette.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from kohakuterrarium.api.auth.gates.launch_token import (
    COOKIE_NAME,
    LAUNCH_ENV,
    QUERY_PARAM,
    LaunchGate,
    LaunchTokenMiddleware,
)

TOKEN = "launch-secret"
BASE = "http://127.0.0.1:8001"
WS_URL = "ws://127.0.0.1:8001/ws/echo"


async def _page(request):
    return PlainTextResponse("page")


async def _socket(websocket):
    await websocket.accept()
    await websocket.send_text("hello")
    await websocket.close()


def _client(base="http://127.0.0.1:8001"):
    app = Starlette(
        routes=[
            Route("/", _page),
            Route("/api/ping", _page),
            Route("/healthz", _page),
            WebSocketRoute("/ws/echo", _socket),
        ]
    )
    wrapped = LaunchTokenMiddleware(app, LaunchGate(TOKEN))
    return TestClient(wrapped, base_url=base, follow_redirects=False)


def _exchange(client):
    return client.get(f"/?{QUERY_PARAM}={TOKEN}")


def test_nothing_but_the_probe_answers_without_the_cookie():
    client = _client()
    assert client.get("/healthz").text == "page"
    for path in ("/", "/api/ping", f"/?{QUERY_PARAM}=nope"):
        refused = client.get(path)
        assert refused.status_code == 401 and "set-cookie" not in refused.headers
        # The VS Code extension joins again when it reads this.
        assert refused.headers["x-auth-required"] == "launch"
    # A close before the handshake is a 403, by which the VS Code extension joins again.
    with pytest.raises(WebSocketDisconnect) as closed:
        with client.websocket_connect(WS_URL):
            pass
    assert closed.value.code == 4401 and "kt web" in closed.value.reason
    assert len(closed.value.reason.encode()) <= 123


def test_the_token_becomes_a_cookie_once_and_leaves_the_address():
    client = _client()
    response = client.get(f"/api/ping?a=1&{QUERY_PARAM}={TOKEN}&b=2")
    assert response.status_code == 302
    assert response.headers["location"] == "/api/ping?a=1&b=2"
    cookie = response.headers["set-cookie"]
    assert cookie.startswith(f"{COOKIE_NAME}=") and TOKEN not in cookie
    assert "HttpOnly" in cookie and "SameSite=Strict" in cookie
    assert client.get("/api/ping").text == "page"
    with client.websocket_connect(WS_URL) as socket:
        assert socket.receive_text() == "hello"
    other = TestClient(client.app, base_url=BASE)
    assert other.get(f"/?{QUERY_PARAM}={TOKEN}").status_code == 401


def test_a_shut_gate_lets_nobody_in_until_a_new_token_is_used_once():
    app = _client().app
    first, second = (TestClient(app, base_url=BASE) for _ in range(2))
    for client in (first, second):
        client.follow_redirects = False
    _exchange(first)
    gate = app._gate
    gate.shut()
    assert first.get("/api/ping").status_code == 401
    assert _exchange(first).status_code == 401
    assert first.get("/healthz").text == "page"
    token = gate.new_token()
    assert token != TOKEN
    assert second.get(f"/?{QUERY_PARAM}=nope").status_code == 401
    assert second.get(f"/?{QUERY_PARAM}={token}").status_code == 302
    assert second.get("/api/ping").text == "page"
    assert first.get(f"/?{QUERY_PARAM}={token}").status_code == 401
    assert first.get("/api/ping").status_code == 401
    gate.shut()
    assert gate.new_token() != token, "a window that is gone knows the last one"


@pytest.mark.parametrize(
    "header, status",
    [
        ({"origin": "http://evil.example"}, 401),
        ({"origin": "http://127.0.0.1:9999"}, 401),
        ({"origin": "null"}, 401),
        ({"origin": "http://127.0.0.1:8001"}, 200),
    ],
)
def test_the_cookie_counts_for_this_page_only(header, status):
    client = _client()
    _exchange(client)
    assert client.get("/api/ping", headers=header).status_code == status


def test_the_token_of_the_environment_is_taken_out_of_it(monkeypatch):
    monkeypatch.setenv(LAUNCH_ENV, TOKEN)
    assert LaunchGate.from_env() is not None
    assert LAUNCH_ENV not in os.environ and LaunchGate.from_env() is None
    monkeypatch.setenv(LAUNCH_ENV, "   ")
    assert LaunchGate.from_env() is None
