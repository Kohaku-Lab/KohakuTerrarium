"""The host token: which requests and sockets need it, and in what forms it counts."""

import pytest
from fastapi import FastAPI, WebSocket
from fastapi.middleware.cors import CORSMiddleware
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from kohakuterrarium.api.auth.config import AuthConfig
from kohakuterrarium.api.auth.middleware import HostTokenMiddleware
from kohakuterrarium.api.auth.ws_auth import accept_with_auth_echo

ON = AuthConfig(host_token="abc", loopback_bypass=False)
PING = "/api/test/ping"


def _client(config=ON, peer="192.168.1.9"):
    app = FastAPI()
    app.state.auth_config = config

    for path in (PING, "/", "/assets/app.js", "/healthz", "/api/auth/capabilities"):
        app.add_api_route(path, lambda: "ok")

    @app.websocket("/ws/echo")
    async def echo(websocket: WebSocket) -> None:
        await accept_with_auth_echo(websocket)
        await websocket.send_text("open")
        await websocket.close()

    app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"])
    app.add_middleware(HostTokenMiddleware)
    return TestClient(app, client=(peer, 5000))


@pytest.mark.parametrize(
    "headers, status",
    [
        ({}, 401),
        ({"Authorization": "Bearer abc"}, 200),
        ({"Authorization": "bearer abc"}, 200),
        ({"Authorization": "Bearer  abc  "}, 200),
        ({"Authorization": "Bearer ab"}, 401),
        ({"Authorization": "Bearer abcd"}, 401),
        ({"Authorization": "Basic abc"}, 401),
        ({"X-KT-Host-Token": "abc"}, 200),
        # The token of an account beside it.
        ({"X-KT-Host-Token": "abc", "Authorization": "Bearer account"}, 200),
        ({"X-KT-Host-Token": "wrong", "Authorization": "Bearer abc"}, 401),
    ],
)
def test_a_request(headers, status):
    answer = _client().get(PING, headers=headers)
    assert answer.status_code == status
    if status == 401:
        assert answer.json()["error"] == "unauthorized"
        assert "www-authenticate" in answer.headers


@pytest.mark.parametrize(
    "query, offered, chosen",
    [
        ("", ["kt-token.abc"], "kt-token.abc"),
        ("", ["chat", "kt-token.abc", "kt-session.s"], "kt-token.abc"),
        ("?token=abc", [], None),
        ("?token=abc", ["kt-session.s"], "kt-session.s"),
        ("?token=abc", ["chat", "binary"], None),
        ("", [], 4401),
        ("", ["kt-token.WRONG"], 4401),
        ("?token=wrong", [], 4401),
    ],
)
def test_a_socket(query, offered, chosen):
    """A browser closes a socket whose answer names none of the protocols it offered."""
    connect = _client().websocket_connect(f"/ws/echo{query}", subprotocols=offered)
    if chosen == 4401:
        with pytest.raises(WebSocketDisconnect) as closed, connect:
            pass
        assert closed.value.code == 4401
        return
    with connect as socket:
        assert socket.receive_text() == "open"
        assert socket.accepted_subprotocol == chosen


def test_the_page_the_probes_and_a_preflight_need_none():
    client = _client()
    for path in ("/", "/assets/app.js", "/healthz", "/api/auth/capabilities"):
        assert client.get(path).status_code == 200, path
    asked = {"Origin": "https://a.example", "Access-Control-Request-Method": "GET"}
    preflight = client.options(PING, headers=asked)
    assert preflight.status_code == 200
    assert preflight.headers["access-control-allow-origin"] == "*"


@pytest.mark.parametrize(
    "peer, bypass, status",
    [
        ("127.0.0.1", True, 200),
        ("::1", True, 200),
        ("127.0.0.1", False, 401),
        ("192.168.1.9", True, 401),
    ],
)
def test_the_computer_itself(peer, bypass, status):
    config = AuthConfig(host_token="abc", loopback_bypass=bypass)
    base = {"host": "127.0.0.1:8001"}
    assert _client(config, peer).get(PING, headers=base).status_code == status


def test_a_token_set_while_it_runs_counts_for_the_next_request():
    client = _client(AuthConfig())
    assert client.get(PING).status_code == 200
    client.app.state.auth_config = ON
    assert client.get(PING).status_code == 401
