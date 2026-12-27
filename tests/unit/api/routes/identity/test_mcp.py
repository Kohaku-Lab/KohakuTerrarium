"""An MCP server is tried: how long that may take, and why it failed."""

import asyncio
import sys

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routes.identity import mcp as mcp_mod
from kohakuterrarium.errors import MCPConnectionError, MCPTimeoutError
from kohakuterrarium.mcp.client import MCPClientManager
from kohakuterrarium.studio.identity.mcp import managed
from kohakuterrarium.utils.refusal import told_apart

if sys.version_info < (3, 11):  # pragma: no cover - CI runs 3.12+
    from exceptiongroup import ExceptionGroup


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path))
    app = FastAPI()
    app.include_router(mcp_mod.router, prefix="/api/settings")
    app.dependency_overrides[get_service] = lambda: None
    client = TestClient(app)
    server = {"name": "fs", "transport": "stdio", "command": "npx"}
    assert client.post("/api/settings/mcp", json=server).status_code == 200
    return client


def _stored(client) -> dict:
    [row] = client.get("/api/settings/mcp").json()["servers"]
    return row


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
    # The page waits as long as it is told that a try can take.
    assert _stored(client)["probe_timeout"] == 185.0
    body = client.post("/api/settings/mcp/fs/test").json()
    assert seen == [180.0]
    assert body["error"].endswith("\nMCP server fs: timed out after 20s")

    client.patch("/api/settings/mcp/fs", json={"connect_timeout": 3})
    assert _stored(client)["probe_timeout"] == 8.0
    client.post("/api/settings/mcp/fs/test")
    remote = {"transport": "sse", "url": "http://h", "connect_timeout": None}
    client.post("/api/settings/mcp/fs/test", json=remote)
    assert seen[1:] == [3, 20.0]
    assert _stored(client)["transport"] == "stdio", "a try saves nothing"


def test_test_route_gives_up_at_the_advertised_limit(client, monkeypatch):
    async def _hang(server):
        await asyncio.sleep(30)

    monkeypatch.setattr(managed, "_tools_of", _hang)
    monkeypatch.setattr(managed, "GRACE_SECONDS", 0.0)
    client.patch("/api/settings/mcp/fs", json={"connect_timeout": 0.05})
    assert _stored(client)["probe_timeout"] == 0.05
    body = client.post("/api/settings/mcp/fs/test").json()
    assert body["ok"] is False
    refusal, details = told_apart(body["error"])
    assert (refusal.kind, details) == ("away", "probe timed out after 0.05s")
    assert body["elapsed_ms"] < 5000
