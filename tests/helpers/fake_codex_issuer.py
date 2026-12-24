"""The login server of Codex on a loopback port, and a browser that visits KT's page."""

import json
import os
import socket
import threading
import urllib.error
import urllib.request
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler
from typing import Any
from urllib.parse import parse_qs, parse_qsl, urlsplit

from kohakuterrarium.llm.codex import auth
from kohakuterrarium.llm.codex.sign_in import browser
from tests.helpers.local_http import LocalHTTPServer


class FakeIssuer:
    """Gives out one login; every answer it gives can be replaced."""

    code = "the-code"

    def __init__(self) -> None:
        self.url = ""
        self.requests: list[tuple[str, dict[str, str]]] = []
        self.token: tuple[int, Any] = (
            200,
            {
                "access_token": "access",
                "refresh_token": "refresh",
                "id_token": "identity",
                "expires_in": 3600,
            },
        )
        # How many renewals from now on find the server out of order.
        self.down = 0
        self.user_code: tuple[int, Any] = (
            200,
            {"device_auth_id": "device", "user_code": "ABCD-1234", "interval": "1"},
        )
        confirmed = {"authorization_code": self.code, "code_verifier": "their-verifier"}
        self.confirmations: list[tuple[int, Any]] = [(200, confirmed)]

    def answer(self, path: str, body: dict[str, str]) -> tuple[int, Any]:
        """The status and the JSON body for a request."""
        self.requests.append((path, body))
        match path:
            case "/oauth/token":
                if self.down:
                    self.down -= 1
                    return 503, {}
                return self.token
            case "/api/accounts/deviceauth/usercode":
                return self.user_code
            case "/api/accounts/deviceauth/token":
                more = len(self.confirmations) > 1
                return self.confirmations.pop(0) if more else self.confirmations[0]
        return 404, {}


class _Handler(BaseHTTPRequestHandler):
    def do_POST(self) -> None:
        raw = self.rfile.read(int(self.headers.get("content-length") or 0)).decode()
        form = "form" in self.headers.get("content-type", "")
        body = dict(parse_qsl(raw)) if form else json.loads(raw)
        status, data = self.server.fake.answer(self.path, body)
        content = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def log_message(self, *args: Any) -> None:
        pass


def free_port() -> int:
    return free_ports(1)[0]


def free_ports(count: int) -> tuple[int, ...]:
    """Different ports of this computer that nobody uses."""
    taken = [socket.socket() for _ in range(count)]
    try:
        for s in taken:
            s.bind(("127.0.0.1", 0))
        return tuple(s.getsockname()[1] for s in taken)
    finally:
        for s in taken:
            s.close()


@contextmanager
def occupied(port: int):
    """Listen on ``port`` as a server does: only another listener is in the way.

    POSIX keeps a port with ended connections from a socket without
    ``SO_REUSEADDR``; on Windows the option would share the port.
    """
    with socket.socket() as s:
        if os.name == "posix":
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind(("127.0.0.1", port))
        s.listen()
        yield


@contextmanager
def fake_codex_issuer(monkeypatch):
    """KT signs in at a local server and is called back at two free ports."""
    fake = FakeIssuer()
    server = LocalHTTPServer(("127.0.0.1", 0), _Handler)
    server.fake = fake
    fake.url = f"http://127.0.0.1:{server.server_address[1]}"
    monkeypatch.setattr(auth, "ISSUER", fake.url)
    monkeypatch.setattr(browser, "PORTS", free_ports(2))
    threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True).start()
    try:
        yield fake
    finally:
        server.shutdown()
        server.server_close()


def query_of(url: str) -> dict[str, str]:
    """The parameters of a sign-in page, each of them given once."""
    values = parse_qs(urlsplit(url).query, strict_parsing=True)
    assert all(len(value) == 1 for value in values.values()), values
    return {name: value[0] for name, value in values.items()}


def visit(url: str, language: str = "") -> tuple[int, str]:
    """What a browser gets at ``url``: the status and the page."""
    host = urlsplit(url).netloc
    # Windows tries ::1 for two seconds first, and nothing listens there.
    request = urllib.request.Request(
        url.replace("//localhost:", "//127.0.0.1:", 1),
        headers={"Accept-Language": language, "Host": host},
    )
    try:
        with urllib.request.urlopen(request, timeout=10) as answer:
            return answer.status, answer.read().decode()
    except urllib.error.HTTPError as refused:
        return refused.code, refused.read().decode()
