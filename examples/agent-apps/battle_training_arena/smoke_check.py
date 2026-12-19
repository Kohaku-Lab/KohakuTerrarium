"""Standalone Streamable HTTP MCP preflight client for battle.training.

Verifies the MCP handshake (`initialize` -> `notifications/initialized` ->
`tools/list`) and optionally calls a public read-only tool (`list_ladders`)
against https://api.battle.training/mcp using only the Python standard library.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

DEFAULT_MCP_URL = "https://api.battle.training/mcp"
PROTOCOL_VERSION = "2025-03-26"
MAX_RESPONSE_BYTES = 2 * 1024 * 1024


class MCPError(RuntimeError):
    """Raised when the remote MCP endpoint returns an error or invalid payload."""


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Refuse HTTP redirects so bearer tokens are never forwarded off-origin."""

    def redirect_request(  # type: ignore[override]
        self,
        req: urllib.request.Request,
        fp: Any,
        code: int,
        msg: str,
        headers: Any,
        newurl: str,
    ) -> None:
        raise MCPError(f"Refusing HTTP {code} redirect to {newurl}")


def validate_endpoint_url(url: str, *, allow_http_local: bool = False) -> str:
    """Validate that the MCP endpoint uses HTTPS (or localhost HTTP in tests)."""
    parsed = urllib.parse.urlparse(url)
    host = (parsed.hostname or "").lower()
    if parsed.scheme == "https" and host:
        return url
    if allow_http_local and parsed.scheme == "http" and host in {"127.0.0.1", "localhost"}:
        return url
    raise ValueError(f"MCP endpoint must use https:// (got {url!r})")


def parse_mcp_payload(raw_bytes: bytes, content_type: str) -> dict[str, Any] | None:
    """Parse either a JSON-RPC body or an SSE (`text/event-stream`) response."""
    text = raw_bytes.decode("utf-8", errors="replace").strip()
    if not text:
        return None
    if "text/event-stream" in content_type.lower() or text.startswith(("event:", "data:")):
        events: list[dict[str, Any]] = []
        data_lines: list[str] = []
        for line in text.splitlines():
            if line.startswith("data:"):
                data_lines.append(line[5:].lstrip())
            elif line.strip() == "" and data_lines:
                payload = "\n".join(data_lines).strip()
                data_lines.clear()
                if payload and payload != "[DONE]":
                    events.append(json.loads(payload))
        if data_lines:
            payload = "\n".join(data_lines).strip()
            if payload and payload != "[DONE]":
                events.append(json.loads(payload))
        if not events:
            return None
        for evt in reversed(events):
            if "result" in evt or "error" in evt:
                return evt
        return events[-1]
    parsed = json.loads(text)
    if parsed is None:
        return None
    if not isinstance(parsed, dict):
        raise MCPError(f"Expected JSON object from MCP endpoint, got {type(parsed).__name__}")
    return parsed


class BattleTrainingMCPClient:
    """Minimal Streamable HTTP MCP client for preflight and read-only scouting."""

    def __init__(
        self,
        url: str = DEFAULT_MCP_URL,
        *,
        api_key: str | None = None,
        timeout: float = 20.0,
        allow_http_local: bool = False,
    ) -> None:
        self.url = validate_endpoint_url(url, allow_http_local=allow_http_local)
        self.api_key = (api_key if api_key is not None else os.environ.get("BATTLE_TRAINING_API_KEY", "")).strip()
        self.timeout = timeout
        self.session_id: str | None = None
        self.protocol_version: str = PROTOCOL_VERSION
        self._req_id = 0
        self._opener = urllib.request.build_opener(_NoRedirectHandler())

    def _headers(self) -> dict[str, str]:
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            "User-Agent": "kohakuterrarium-battle-training-example/1.0",
            "MCP-Protocol-Version": self.protocol_version,
        }
        if self.session_id:
            headers["Mcp-Session-Id"] = self.session_id
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        return headers

    def _post(self, payload: dict[str, Any], *, expect_response: bool = True) -> dict[str, Any] | None:
        body = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(self.url, data=body, headers=self._headers(), method="POST")
        try:
            with self._opener.open(req, timeout=self.timeout) as resp:
                sid = resp.headers.get("Mcp-Session-Id") or resp.headers.get("mcp-session-id")
                if sid:
                    self.session_id = sid
                ctype = resp.headers.get("Content-Type", "")
                raw = resp.read(MAX_RESPONSE_BYTES + 1)
                if len(raw) > MAX_RESPONSE_BYTES:
                    raise MCPError("MCP response exceeded maximum allowed size")
        except urllib.error.HTTPError as exc:
            detail = exc.read(512).decode("utf-8", errors="replace")
            raise MCPError(f"HTTP {exc.code} from MCP endpoint: {detail}") from exc
        except urllib.error.URLError as exc:
            raise MCPError(f"Network error contacting MCP endpoint: {exc.reason}") from exc

        parsed = parse_mcp_payload(raw, ctype)
        if not expect_response:
            return parsed
        if parsed is None:
            raise MCPError("Empty response from MCP endpoint")
        if "error" in parsed and parsed["error"] is not None:
            raise MCPError(f"MCP JSON-RPC error: {parsed['error']}")
        return parsed

    def initialize(self) -> dict[str, Any]:
        """Run `initialize` followed by the required `notifications/initialized`."""
        self._req_id += 1
        resp = self._post(
            {
                "jsonrpc": "2.0",
                "id": self._req_id,
                "method": "initialize",
                "params": {
                    "protocolVersion": PROTOCOL_VERSION,
                    "capabilities": {},
                    "clientInfo": {
                        "name": "kohakuterrarium-battle-training-example",
                        "version": "1.0.0",
                    },
                },
            }
        )
        assert resp is not None
        result = resp.get("result") or {}
        if isinstance(result.get("protocolVersion"), str) and result["protocolVersion"]:
            self.protocol_version = result["protocolVersion"]
        self._post(
            {"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}},
            expect_response=False,
        )
        return result

    def list_tools(self) -> list[dict[str, Any]]:
        """List all tools exposed by the remote MCP server across paginated cursors."""
        tools: list[dict[str, Any]] = []
        cursor: str | None = None
        for _ in range(20):
            self._req_id += 1
            params: dict[str, Any] = {}
            if cursor:
                params["cursor"] = cursor
            resp = self._post({"jsonrpc": "2.0", "id": self._req_id, "method": "tools/list", "params": params})
            assert resp is not None
            result = resp.get("result") or {}
            page_tools = result.get("tools") or []
            if isinstance(page_tools, list):
                tools.extend(t for t in page_tools if isinstance(t, dict))
            next_cursor = result.get("nextCursor")
            if not next_cursor or next_cursor == cursor:
                break
            cursor = str(next_cursor)
        return tools

    def call_tool(self, name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
        """Invoke an MCP tool and raise on `isError: true`."""
        self._req_id += 1
        resp = self._post(
            {
                "jsonrpc": "2.0",
                "id": self._req_id,
                "method": "tools/call",
                "params": {"name": name, "arguments": arguments or {}},
            }
        )
        assert resp is not None
        result = resp.get("result") or {}
        if result.get("isError") is True:
            raise MCPError(f"Tool {name!r} returned isError=true: {result}")
        return result


def run_preflight(
    url: str = DEFAULT_MCP_URL,
    *,
    tool_name: str | None = "list_ladders",
    allow_http_local: bool = False,
) -> dict[str, Any]:
    """Perform a full MCP preflight handshake and return a JSON-serializable summary."""
    client = BattleTrainingMCPClient(url=url, allow_http_local=allow_http_local)
    init_result = client.initialize()
    tools = client.list_tools()
    summary: dict[str, Any] = {
        "endpoint": client.url,
        "protocol_version": client.protocol_version,
        "server_info": init_result.get("serverInfo", {}),
        "tool_count": len(tools),
        "tool_names": [str(t.get("name", "")) for t in tools],
    }
    if tool_name:
        summary["sample_tool"] = tool_name
        summary["sample_result"] = client.call_tool(tool_name, {})
    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Preflight check for battle.training Streamable HTTP MCP")
    parser.add_argument("--url", default=DEFAULT_MCP_URL, help="Remote MCP URL (https:// only)")
    parser.add_argument("--skip-call", action="store_true", help="Only run initialize + tools/list")
    parser.add_argument("--tool", default="list_ladders", help="Read-only tool to invoke after tools/list")
    args = parser.parse_args(argv)

    summary = run_preflight(url=args.url, tool_name=None if args.skip_call else args.tool)
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
