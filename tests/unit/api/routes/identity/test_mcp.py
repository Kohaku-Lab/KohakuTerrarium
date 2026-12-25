"""MCP servers over HTTP: changed field by field, and tried."""

import asyncio
import sys

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routes.identity import mcp as mcp_mod
from kohakuterrarium.errors import MCPConnectionError, MCPTimeoutError
from kohakuterrarium.mcp.client import MCPClientManager, MCPServerInfo
from kohakuterrarium.studio.identity.mcp import managed
from kohakuterrarium.studio.identity.mcp.servers import load_servers
from kohakuterrarium.utils.refusal import told_apart

if sys.version_info < (3, 11):  # pragma: no cover - CI runs 3.12+
    from exceptiongroup import ExceptionGroup


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
    app = FastAPI()
    app.state.lab_mode = "standalone"
    app.include_router(mcp_mod.router, prefix="/api/settings")
    app.dependency_overrides[get_service] = lambda: None
    c = TestClient(app)
    # Seed one server.
    c.post(
        "/api/settings/mcp",
        json={
            "name": "fs",
            "transport": "stdio",
            "command": "npx",
            "args": ["-y", "@modelcontextprotocol/server-filesystem"],
        },
    )
    return c


def _stored(client) -> dict[str, dict]:
    rows = client.get("/api/settings/mcp").json()["servers"]
    return {row["name"]: row for row in rows}


def test_only_the_given_fields_of_a_server_change(client):
    def change(**fields):
        answer = client.patch("/api/settings/mcp/fs", json=fields)
        assert answer.status_code == 200, answer.text
        return _stored(client)["fs"]

    auth = {"Authorization": "Bearer t0ken"}
    now = change(transport="http", url="http://h/mcp", headers=auth)
    assert (now["command"], now["headers"]) == ("npx", auth)
    now = change(url="http://h/other")
    assert (now["url"], now["headers"]) == ("http://h/other", auth)
    assert change(headers={})["headers"] == {}
    ghost = "/api/settings/mcp/ghost"
    assert client.patch(ghost, json={"command": "x"}).status_code == 404
    assert client.post(f"{ghost}/test").status_code == 404
    assert client.delete(ghost).status_code == 404


@pytest.mark.parametrize(
    "transport, status",
    [("stdio", 200), ("streamable_http", 200), ("sse", 200), ("http", 200)]
    + [("websocket", 422)],
)
def test_the_transports_that_can_be_chosen(client, transport, status):
    body = {"name": "new", "transport": transport, "url": "u"}
    assert client.post("/api/settings/mcp", json=body).status_code == status
    body = {"transport": transport, "url": "u"}
    assert client.patch("/api/settings/mcp/fs", json=body).status_code == status
    stored = {name: row["transport"] for name, row in _stored(client).items()}
    if status == 200:
        assert stored == {"fs": transport, "new": transport}
    else:
        assert stored == {"fs": "stdio"}


@pytest.mark.parametrize(
    "error, words",
    [
        (MCPConnectionError("MCP server fs: HTTP 401"), "MCP server fs: HTTP 401"),
        (ExceptionGroup("group", [OSError("socket gone")]), "OSError: socket gone"),
    ],
)
def test_a_server_that_cannot_be_reached_says_why(client, monkeypatch, error, words):
    async def fails(self, config):
        raise error

    monkeypatch.setattr(MCPClientManager, "connect", fails)
    answer = client.post("/api/settings/mcp/fs/test").json()
    assert (answer["ok"], answer["error"]) == (False, words)


def test_probe_gives_a_program_time_to_download_itself(client, monkeypatch):
    seen = []

    async def _capture(self, config):
        seen.append(config.connect_timeout)
        raise MCPTimeoutError("MCP server fs: timed out after 20s")

    monkeypatch.setattr(MCPClientManager, "connect", _capture)
    body = client.post("/api/settings/mcp/fs/test").json()
    assert seen == [180.0]
    assert body["error"].endswith("\nMCP server fs: timed out after 20s")

    client.patch("/api/settings/mcp/fs", json={"connect_timeout": 3})
    client.post("/api/settings/mcp/fs/test")
    remote = {"transport": "sse", "url": "http://h", "connect_timeout": None}
    client.post("/api/settings/mcp/fs/test", json=remote)
    assert seen[1:] == [3, 20.0]
    assert _stored(client)["fs"]["transport"] == "stdio", "a try saves nothing"


def test_list_advertises_how_long_the_test_route_can_take(client):
    def advertised():
        rows = client.get("/api/settings/mcp").json()["servers"]
        return {row["name"]: row["probe_timeout"] for row in rows}

    assert advertised() == {"fs": 185.0}
    client.patch("/api/settings/mcp/fs", json={"connect_timeout": 120})
    assert advertised() == {"fs": 125.0}


def test_test_route_gives_up_at_the_advertised_limit(client, monkeypatch):
    async def _hang(server):
        await asyncio.sleep(30)

    monkeypatch.setattr(managed, "_tools_of", _hang)
    monkeypatch.setattr(managed, "GRACE_SECONDS", 0.0)
    client.patch("/api/settings/mcp/fs", json={"connect_timeout": 0.05})
    row = client.get("/api/settings/mcp").json()["servers"][0]
    assert row["probe_timeout"] == 0.05
    body = client.post("/api/settings/mcp/fs/test").json()
    assert body["ok"] is False
    refusal, details = told_apart(body["error"])
    assert (refusal.kind, details) == ("away", "probe timed out after 0.05s")
    assert body["elapsed_ms"] < 5000


def test_advertised_limit_is_not_stored(client):
    row = client.get("/api/settings/mcp").json()["servers"][0]
    client.post("/api/settings/mcp", json=row)
    assert "probe_timeout" not in load_servers()[0]


def test_probe_expands_env_vars_but_the_registry_keeps_them_raw(client, monkeypatch):
    monkeypatch.setenv("KT_UT_SANDBOX_TOKEN", "s3cret")
    client.post(
        "/api/settings/mcp",
        json={
            "name": "sandbox",
            "transport": "streamable_http",
            "url": "http://h/mcp",
            "headers": {"Authorization": "Bearer ${KT_UT_SANDBOX_TOKEN}"},
        },
    )
    seen = []

    async def _capture(self, config):
        seen.append(config.headers)
        return MCPServerInfo(config=config, status="connected")

    monkeypatch.setattr(MCPClientManager, "connect", _capture)
    body = client.post("/api/settings/mcp/sandbox/test").json()
    assert body["ok"] is True
    assert seen == [{"Authorization": "Bearer s3cret"}]
    listed = client.get("/api/settings/mcp").json()["servers"]
    stored = next(s for s in listed if s["name"] == "sandbox")
    assert stored["headers"] == {"Authorization": "Bearer ${KT_UT_SANDBOX_TOKEN}"}
    assert "s3cret" not in client.get("/api/settings/mcp").text


def test_probe_with_unset_env_var_reports_it(client, monkeypatch):
    monkeypatch.delenv("KT_UT_SANDBOX_TOKEN", raising=False)
    client.post(
        "/api/settings/mcp",
        json={
            "name": "sandbox",
            "transport": "streamable_http",
            "url": "http://h/mcp",
            "headers": {"Authorization": "Bearer ${KT_UT_SANDBOX_TOKEN}"},
        },
    )
    connects = []

    async def _capture(self, config):
        connects.append(config)

    monkeypatch.setattr(MCPClientManager, "connect", _capture)
    body = client.post("/api/settings/mcp/sandbox/test").json()
    assert body["ok"] is False
    assert body["error"] == (
        "environment variable KT_UT_SANDBOX_TOKEN is not set "
        "(used in headers of server sandbox)"
    )
    assert connects == []
