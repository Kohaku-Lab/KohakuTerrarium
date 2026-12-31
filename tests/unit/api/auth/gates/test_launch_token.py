"""Desktop launch token: one-time exchange for a session cookie of this page only."""

import os

import pytest
from starlette.applications import Starlette
from starlette.datastructures import State
from starlette.responses import PlainTextResponse
from starlette.routing import Route, WebSocketRoute
from starlette.testclient import TestClient, WebSocketDenialResponse
from starlette.websockets import WebSocketDisconnect

from kohakuterrarium.api.app import create_app
from kohakuterrarium.api.auth.config import AuthConfig
from kohakuterrarium.api.auth.gates.asset_token import mint_asset_token
from kohakuterrarium.api.auth.gates.launch_token import (
    COOKIE_NAME,
    LAUNCH_ENV,
    QUERY_PARAM,
    LaunchGate,
    LaunchTokenMiddleware,
)
from kohakuterrarium.api.auth.gates.let_in_names import LetInNames
from kohakuterrarium.api.auth.gates.public_requests import PublicRequests
from kohakuterrarium.api.remote_access.entrance.connections import Connections

TOKEN = "launch-secret"
BASE = "http://127.0.0.1:8001"
HERE = ("127.0.0.1", 5000)
WS_URL = "ws://127.0.0.1:8001/ws/echo"


async def _page(request):
    return PlainTextResponse("page")


async def _socket(websocket):
    await websocket.accept()
    await websocket.send_text("hello")
    await websocket.close()


def _client(base=BASE):
    app = Starlette(
        routes=[
            Route("/", _page),
            Route("/api/ping", _page),
            Route("/healthz", _page),
            WebSocketRoute("/ws/echo", _socket),
        ]
    )
    requests = PublicRequests(State({"auth_config": AuthConfig()}))
    names = LetInNames(requests, Connections(lambda: None).run)
    wrapped = LaunchTokenMiddleware(app, LaunchGate(TOKEN), names)
    return TestClient(wrapped, base_url=base, client=HERE, follow_redirects=False)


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
    other = TestClient(client.app, base_url=BASE, client=HERE)
    assert other.get(f"/?{QUERY_PARAM}={TOKEN}").status_code == 401


def test_a_shut_gate_lets_nobody_in_until_a_new_token_is_used_once():
    app = _client().app
    first, second = (TestClient(app, base_url=BASE, client=HERE) for _ in range(2))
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


NAME = "my-pc.example.ts.net"


def _app(monkeypatch, cfg):
    monkeypatch.setenv(LAUNCH_ENV, TOKEN)
    app = create_app()
    app.state.auth_config = cfg
    return app, TestClient(app, base_url=BASE, client=HERE)


def test_the_ui_files_of_a_package_come_with_their_token_and_nothing_else_does(
    monkeypatch,
):
    app, client = _app(monkeypatch, AuthConfig())
    token, _ = mint_asset_token(app.state.ui_asset_secret, "alpha")
    # What the page reads without its cookie, such as the words of a package.
    let_in = client.get(f"/api/ext/alpha/ui/{token}/i18n/en.json")
    assert let_in.headers.get("x-auth-required") != "launch"
    for path in (
        f"/api/ext/beta/ui/{token}/i18n/en.json",
        "/api/ext/alpha/ui/none/i18n/en.json",
        f"/api/ext/alpha/data?token={token}",
        "/api/sessions",
    ):
        refused = client.get(path)
        assert refused.status_code == 401, path
        assert refused.headers["x-auth-required"] == "launch"


def _socket_answers(client, headers):
    """Whether a WebSocket with ``headers`` opens."""
    try:
        with client.websocket_connect(f"ws{BASE[4:]}/ws/changes", headers=headers):
            return True
    except (WebSocketDisconnect, WebSocketDenialResponse):
        return False


@pytest.mark.parametrize(
    "asked, error, offered",
    [
        ({"Host": NAME, "X-Forwarded-For": "100.101.102.103"}, None, NAME),
        ({"Host": NAME, "Origin": f"https://{NAME}"}, None, NAME),
        ({"Host": f"{NAME}:8443", "Origin": f"https://{NAME}:8443"}, None, NAME),
        # A proxy that asks this computer and says the name beside it.
        ({"X-Forwarded-Host": NAME, "Origin": f"https://{NAME}"}, None, NAME),
        ({"Host": "kt.example.com"}, "not_let_in", "kt.example.com"),
        # Some proxies add the name to what the visitor sent.
        (
            {"X-Forwarded-Host": f"{NAME}, kt.example.com"},
            "not_let_in",
            "kt.example.com",
        ),
        ({"X-Forwarded-For": "192.168.1.9"}, "proxy_without_name", None),
        # The name stands in a command to copy: letters, digits, "-", "_" and "." only, or
        # an address without a zone.
        ({"Host": "[fd7a:115c::1]"}, "not_let_in", "fd7a:115c::1"),
        ({"Host": "[fe80::1%a;b]"}, "proxy_without_name", None),
        ({"X-Forwarded-Host": "[fe80::1%25eth0]"}, "proxy_without_name", None),
        ({"Host": "my_pc.example.com"}, "not_let_in", "my_pc.example.com"),
        # A website that gave a name of its own the address of this computer; its page
        # may send any header.
        ({"Host": "evil.example:8001"}, "own_port", None),
        ({"Host": "evil.example:8001", "X-Forwarded-Host": NAME}, "own_port", None),
        (
            {"Host": "a!b.example:8001", "X-Forwarded-Host": NAME},
            "proxy_without_name",
            None,
        ),
        ({"Host": f"{NAME}:8001"}, "own_port", None),
        # A page of another website that asks at the address of the user.
        ({"Host": NAME, "Origin": "https://evil.example"}, "foreign_page", None),
        ({"Host": NAME, "Origin": "null"}, "foreign_page", None),
    ],
)
def test_the_app_answers_under_the_names_let_in_only(
    monkeypatch, asked, error, offered
):
    """Fault: after one click a website under a name of its own had the whole KT."""
    path = "/api/configs/server-info"
    # What opens a server of ``kt serve`` opens nothing here.
    app, client = _app(monkeypatch, AuthConfig(refuse_public_without_login=False))
    public = app.state.remote_access.public
    assert client.get(path, headers=asked).status_code == 403
    refused = public.status()["refused"]
    assert (refused and refused["name"]) == offered
    assert not _socket_answers(client, asked)

    app.state.auth_config = AuthConfig(app_names=(NAME,))
    answer = client.get(path, headers=asked)
    assert answer.status_code == (403 if error else 200)
    if error:
        assert answer.json()["detail"]["error"] == error
    assert _socket_answers(client, asked) == (error is None)


@pytest.mark.parametrize(
    "cfg, wanted",
    [
        # A proxy runs on this computer, and still has to bring the token.
        (AuthConfig(host_token="h"), "host"),
        (AuthConfig(host_token="h", app_names=(NAME,)), "host"),
        (AuthConfig(multi_user="required"), "user"),
    ],
)
def test_with_a_login_the_app_asks_for_it_through_a_proxy(monkeypatch, cfg, wanted):
    app, client = _app(monkeypatch, cfg)
    for way in ({"Host": NAME}, {"X-Forwarded-For": "192.168.1.9"}):
        answer = client.get("/api/configs/server-info", headers=way)
        assert (answer.status_code, answer.headers["x-auth-required"]) == (401, wanted)
    assert app.state.remote_access.public.status()["refused"] is None
    # Another user of this computer who asks straight needs the cookie as ever.
    answer = client.get("/api/configs/server-info")
    assert (answer.status_code, answer.headers["x-auth-required"]) == (401, "launch")


def test_the_token_of_the_environment_is_taken_out_of_it(monkeypatch):
    monkeypatch.setenv(LAUNCH_ENV, TOKEN)
    assert LaunchGate.from_env() is not None
    assert LAUNCH_ENV not in os.environ and LaunchGate.from_env() is None
    monkeypatch.setenv(LAUNCH_ENV, "   ")
    assert LaunchGate.from_env() is None
