"""Unit tests for ``kohakuterrarium.testing.mcp_http``: the bearer-protected
streamable-HTTP MCP server the MCP integration and e2e tiers connect to."""

import asyncio
import socket
import threading

import httpx
import pytest

from kohakuterrarium.testing import mcp_http
from kohakuterrarium.testing.mcp_http import bearer_mcp_server, refused_loopback_port

_INIT = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {
        "protocolVersion": "2025-06-18",
        "capabilities": {},
        "clientInfo": {"name": "unit", "version": "0"},
    },
}
_ACCEPT = {"Accept": "application/json, text/event-stream"}


def _answers(port: int) -> bool:
    """Whether something listens on ``port`` of this machine."""
    with socket.socket() as client:
        client.settimeout(0.2)
        return client.connect_ex(("127.0.0.1", port)) == 0


def test_server_takes_only_its_token_and_stops_with_the_context():
    with bearer_mcp_server("tok") as base:
        port = int(base.rsplit(":", 1)[1])
        with httpx.Client() as client:
            for sent, status in ((None, 401), ("nope", 401), ("tok", 200)):
                key = {"Authorization": f"Bearer {sent}"} if sent else {}
                headers = {**_ACCEPT, **key}
                answer = client.post(f"{base}/mcp", json=_INIT, headers=headers)
                assert answer.status_code == status
            assert "kt-bearer-test" in answer.text
        assert _answers(port)
    assert not _answers(port)


def _stub_app(on_request, on_shutdown):
    """ASGI app that runs ``on_request`` per request and ``on_shutdown`` at lifespan end."""

    async def app(scope, receive, send):
        if scope["type"] != "lifespan":
            await on_request()
            return
        while True:
            message = await receive()
            match message["type"]:
                case "lifespan.startup":
                    await send({"type": "lifespan.startup.complete"})
                case "lifespan.shutdown":
                    await on_shutdown()
                    await send({"type": "lifespan.shutdown.complete"})
                    return

    return app


async def _noop():
    pass


def test_shutdown_cancels_a_request_that_never_finishes(monkeypatch):
    entered = threading.Event()

    async def hang():
        entered.set()
        await asyncio.sleep(3600)

    monkeypatch.setattr(mcp_http, "_bearer_app", lambda token: _stub_app(hang, _noop))
    monkeypatch.setattr(mcp_http, "_GRACEFUL_SHUTDOWN_SECONDS", 0.1)
    with socket.socket() as client:
        with bearer_mcp_server("tok") as base:
            client.connect(("127.0.0.1", int(base.rsplit(":", 1)[1])))
            client.sendall(b"GET / HTTP/1.1\r\nHost: 127.0.0.1\r\n\r\n")
            assert entered.wait(30)


def test_stalled_shutdown_raises_a_clear_error(monkeypatch):
    release = threading.Event()

    async def stall():
        while not release.is_set():
            await asyncio.sleep(0.05)

    monkeypatch.setattr(mcp_http, "_bearer_app", lambda token: _stub_app(_noop, stall))
    monkeypatch.setattr(mcp_http, "_STOP_TIMEOUT_SECONDS", 0.2)
    try:
        with pytest.raises(RuntimeError, match="did not stop within"):
            with bearer_mcp_server("tok"):
                pass
    finally:
        release.set()


def test_refused_loopback_port_refuses_connections():
    with refused_loopback_port() as port, pytest.raises(ConnectionRefusedError):
        socket.create_connection(("127.0.0.1", port), timeout=10)
