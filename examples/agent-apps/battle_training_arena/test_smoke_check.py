"""Offline unit tests for battle_training_arena smoke_check.py."""
from __future__ import annotations

import http.server
import json
import pathlib
import sys
import threading
import unittest
from typing import ClassVar

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import smoke_check


class _MockMCPHandler(http.server.BaseHTTPRequestHandler):
    seen_methods: ClassVar[list[str]] = []
    seen_headers: ClassVar[list[dict[str, str]]] = []
    mode: ClassVar[str] = "json"

    def log_message(self, format: str, *args: object) -> None:
        return

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length", "0"))
        payload = json.loads(self.rfile.read(length).decode("utf-8"))
        method = payload.get("method", "")
        self.__class__.seen_methods.append(method)
        self.__class__.seen_headers.append({k.lower(): v for k, v in self.headers.items()})

        if self.path == "/redirect":
            self.send_response(302)
            self.send_header("Location", "https://evil.example/steal")
            self.end_headers()
            return

        if method == "notifications/initialized":
            self.send_response(202)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(b"null")
            return

        if method == "initialize":
            body = {
                "jsonrpc": "2.0",
                "id": payload["id"],
                "result": {
                    "protocolVersion": "2025-03-26",
                    "serverInfo": {"name": "battle-training-mock", "version": "1.0.0"},
                },
            }
            self._reply(body, session_id="sess-test-1")
            return

        if method == "tools/list":
            cursor = (payload.get("params") or {}).get("cursor")
            if cursor is None:
                body = {
                    "jsonrpc": "2.0",
                    "id": payload["id"],
                    "result": {
                        "tools": [{"name": "list_ladders"}, {"name": "get_rules"}],
                        "nextCursor": "page-2",
                    },
                }
            else:
                body = {
                    "jsonrpc": "2.0",
                    "id": payload["id"],
                    "result": {"tools": [{"name": "get_live"}]},
                }
            self._reply(body)
            return

        if method == "tools/call":
            tool_name = (payload.get("params") or {}).get("name")
            if tool_name == "fail_tool":
                body = {
                    "jsonrpc": "2.0",
                    "id": payload["id"],
                    "result": {"isError": True, "content": [{"type": "text", "text": "boom"}]},
                }
            else:
                body = {
                    "jsonrpc": "2.0",
                    "id": payload["id"],
                    "result": {"content": [{"type": "text", "text": "ladder-ok"}]},
                }
            self._reply(body)
            return

        self.send_response(404)
        self.end_headers()

    def _reply(self, body: dict[str, object], *, session_id: str | None = None) -> None:
        self.send_response(200)
        if session_id:
            self.send_header("Mcp-Session-Id", session_id)
        if self.__class__.mode == "sse":
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            raw = f"event: message\ndata: {json.dumps(body)}\n\n".encode()
            self.wfile.write(raw)
        else:
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps(body).encode("utf-8"))


class TestBattleTrainingSmokeCheck(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _MockMCPHandler)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self) -> None:
        _MockMCPHandler.seen_methods = []
        _MockMCPHandler.seen_headers = []
        _MockMCPHandler.mode = "json"

    def test_validate_endpoint_requires_https_for_remote(self) -> None:
        with self.assertRaises(ValueError):
            smoke_check.validate_endpoint_url("http://api.battle.training/mcp")
        self.assertEqual(
            smoke_check.validate_endpoint_url("https://api.battle.training/mcp"),
            "https://api.battle.training/mcp",
        )

    def test_json_handshake_pagination_and_tool_call(self) -> None:
        summary = smoke_check.run_preflight(
            url=f"http://127.0.0.1:{self.port}/mcp",
            tool_name="list_ladders",
            allow_http_local=True,
        )
        self.assertEqual(summary["tool_count"], 3)
        self.assertEqual(summary["tool_names"], ["list_ladders", "get_rules", "get_live"])
        self.assertEqual(
            _MockMCPHandler.seen_methods,
            ["initialize", "notifications/initialized", "tools/list", "tools/list", "tools/call"],
        )
        self.assertEqual(_MockMCPHandler.seen_headers[1].get("mcp-session-id"), "sess-test-1")
        self.assertEqual(_MockMCPHandler.seen_headers[2].get("mcp-protocol-version"), "2025-03-26")

    def test_sse_response_parsing(self) -> None:
        _MockMCPHandler.mode = "sse"
        summary = smoke_check.run_preflight(
            url=f"http://127.0.0.1:{self.port}/mcp",
            tool_name=None,
            allow_http_local=True,
        )
        self.assertEqual(summary["tool_count"], 3)
        self.assertEqual(summary["server_info"]["name"], "battle-training-mock")

    def test_redirect_refused_to_protect_headers(self) -> None:
        client = smoke_check.BattleTrainingMCPClient(
            url=f"http://127.0.0.1:{self.port}/redirect",
            api_key="secret-token",
            allow_http_local=True,
        )
        with self.assertRaises(smoke_check.MCPError):
            client.initialize()

    def test_tool_error_raises(self) -> None:
        client = smoke_check.BattleTrainingMCPClient(
            url=f"http://127.0.0.1:{self.port}/mcp",
            allow_http_local=True,
        )
        client.initialize()
        with self.assertRaises(smoke_check.MCPError):
            client.call_tool("fail_tool", {})


if __name__ == "__main__":
    unittest.main()
