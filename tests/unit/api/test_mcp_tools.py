"""MCP response conversion and strict transport configuration."""

import json
from contextlib import asynccontextmanager

import httpx
import pytest
from PIL import Image

from kohakuterrarium.api.mcp_tools import _job_reply, _reply, create_app
from kohakuterrarium.core.jobs.job import JobResult
from kohakuterrarium.llm.message import ImagePart
from kohakuterrarium.mcp_server.config import MCPToolsConfig, GlobalToolsConfig
from kohakuterrarium.mcp_server.workspaces import WorkspaceRegistry
from kohakuterrarium.mcp_server.runtime import JobOperationResult


@pytest.mark.parametrize("combination", ["unbound", "double_bound", "fixed_base_dir"])
def test_rejects_ambiguous_embedding_configuration(tmp_path, combination):
    registry = WorkspaceRegistry(tmp_path / "registry.json")
    options = {
        "unbound": (GlobalToolsConfig(), {}),
        "double_bound": (MCPToolsConfig(workspace=tmp_path), {"registry": registry}),
        "fixed_base_dir": (MCPToolsConfig(workspace=tmp_path), {"base_dir": tmp_path}),
    }
    config, kwargs = options[combination]
    with pytest.raises(ValueError, match="registry"):
        create_app(config, secret=SECRET, **kwargs)
    assert not registry.path.exists()


SECRET = "a" * 43
HEADERS = {"accept": "application/json, text/event-stream"}


def _rpc(method, params):
    return {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}


@asynccontextmanager
async def _connected(app):
    """A call to the endpoint; with ``method`` anything else than a tool."""
    transport = httpx.ASGITransport(app)
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(
            transport=transport, base_url="http://127.0.0.1:8765"
        ) as http,
    ):

        async def call(name="", arguments=None, *, method="tools/call", params=None):
            params = params or {"name": name, "arguments": arguments or {}}
            if method == "tools/list":
                params = {}
            answer = await http.post(
                f"/mcp/{SECRET}", headers=HEADERS, json=_rpc(method, params)
            )
            return answer.json()["result"]

        yield call


INITIALIZE = {
    "protocolVersion": "2025-03-26",
    "capabilities": {},
    "clientInfo": {"name": "test", "version": "1"},
}


@pytest.mark.parametrize("registered", [False, True])
async def test_a_folder_that_is_fixed_is_never_named_and_a_registered_one_always(
    tmp_path, registered
):
    workspace = tmp_path / "project"
    workspace.mkdir()
    (workspace / "note.txt").write_text("bound directory", encoding="utf-8")
    (workspace / ".hidden.txt").write_text("hidden entry", encoding="utf-8")
    if registered:
        registry = WorkspaceRegistry(tmp_path / "registry.json")
        registry.add("project", workspace)
        app = create_app(
            GlobalToolsConfig(), secret=SECRET, registry=registry, base_dir=tmp_path
        )
    else:
        app = create_app(MCPToolsConfig(workspace=workspace), secret=SECRET)
    where = {"workspace_id": "project"} if registered else {}
    async with _connected(app) as call:
        told = (await call(method="initialize", params=INITIALIZE))["instructions"]
        assert ("Call workspaces" in told) is registered
        assert (str(workspace) in told) is not registered
        listed = (await call(method="tools/list"))["tools"]
        assert ("workspaces" in {tool["name"] for tool in listed}) is registered
        for tool in listed:
            if tool["name"] != "workspaces":
                schema = tool["inputSchema"]
                assert ("workspace_id" in schema["properties"]) is registered
                assert ("workspace_id" in schema.get("required", [])) is registered

        for name, arguments, shown in (
            ("read", {"path": "note.txt"}, "bound directory"),
            ("glob", {"pattern": "n*.txt", "limit": 1}, "note.txt"),
            ("grep", {"pattern": "BOUND", "ignore_case": True}, "note.txt"),
            ("tree", {"path": ".", "hidden": True}, ".hidden.txt"),
            ("python", {"code": "print('ok')"}, "ok"),
        ):
            result = await call(name, {**arguments, **where})
            assert not result["isError"], result
            assert shown in result["structuredContent"]["output"]
        plain = await call("tree", {"path": ".", "hidden": False, **where})
        assert ".hidden.txt" not in plain["structuredContent"]["output"]
        for name, arguments in (
            ("glob", {"pattern": "*.txt", "limit": "invalid", **where}),
            ("tree", {"path": ".", "_body": ".", **where}),
            (
                "read",
                {"path": "note.txt"} | ({} if registered else {"workspace_id": "p"}),
            ),
        ):
            assert (await call(name, arguments))["isError"], name
        assert (await call(method="tools/list"))["tools"] == listed


def test_pictures_and_errors_reach_the_program(tmp_path):
    path = tmp_path / "image.png"
    Image.new("RGB", (1, 1)).save(path)
    for url in ("data:image/png;base64,aGVsbG8=", path.as_uri()):
        result = JobResult("image", output=[ImagePart(url=url)])
        text, picture = _reply({"job_id": "image"}, result=result).content
        assert picture.mimeType == "image/png" and picture.data
        assert json.loads(text.text)["job_id"] == "image"
    assert _reply({"exit_code": 1}).isError
    assert _reply({"error": "denied"}).isError


async def test_a_workspace_registered_later_is_found_and_not_loaded(tmp_path):
    registry = WorkspaceRegistry(tmp_path / "registry.json")
    app = create_app(
        GlobalToolsConfig(), secret=SECRET, registry=registry, base_dir=tmp_path
    )
    async with _connected(app) as call:
        empty = await call("workspaces")
        assert empty["structuredContent"]["workspaces"] == []
        registry.add("project", tmp_path)
        (found,) = (await call("workspaces"))["structuredContent"]["workspaces"]
        assert found["state"] == "unloaded"


@pytest.mark.parametrize("state, exit_code", [("cancelled", None), ("error", 1)])
def test_retained_job_failure_is_successful_query(state, exit_code):
    data = {
        "job_id": "retained",
        "state": state,
        "error": "job failed",
        "exit_code": exit_code,
    }
    reply = _job_reply(JobOperationResult(data))
    assert not reply.isError
    assert reply.structuredContent == data
    assert json.loads(reply.content[0].text) == data
    assert _job_reply(
        JobOperationResult({"job_id": "missing", "error": "Unknown job"}, "not_found")
    ).isError
    assert _reply(data).isError


@pytest.mark.parametrize(
    "origin",
    [
        "http://example.com",
        "https://example.com/path",
        "https://user:pass@example.com",
        "https://example.com?secret=x",
    ],
)
def test_rejects_invalid_origin(tmp_path, origin):
    with pytest.raises(ValueError, match="origin"):
        create_app(
            MCPToolsConfig(workspace=tmp_path), secret=SECRET, public_origin=origin
        )


@pytest.mark.parametrize("origin", ["https://example.com", "https://example.com:443"])
async def test_default_https_port_equivalence_and_host_boundary(tmp_path, origin):
    app = create_app(
        MCPToolsConfig(workspace=tmp_path), secret=SECRET, public_origin=origin
    )
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app)) as client:
            for host, request_origin, expected in [
                ("example.com", "https://example.com", 200),
                ("example.com:443", "https://example.com:443", 200),
                ("example.com:8443", "https://example.com", 421),
                ("other.example", "https://example.com", 421),
                ("example.com", "https://other.example", 403),
            ]:
                response = await client.post(
                    f"{origin}/mcp/{SECRET}",
                    headers={**HEADERS, "host": host, "origin": request_origin},
                    json=_rpc("initialize", INITIALIZE),
                )
                assert response.status_code == expected, response.text
