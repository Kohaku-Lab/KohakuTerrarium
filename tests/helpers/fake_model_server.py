"""An OpenAI-compatible model server on a loopback port, scripted per test."""

import json
import threading
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler
from typing import Any

from tests.helpers.local_http import LocalHTTPServer

_CHATS = ("/completions", "/messages", "/responses")


def _chunks(path: str, model: Any, reply: str) -> list[dict[str, Any]]:
    """What one short answer looks like on the wire of the API behind ``path``."""
    if path.endswith("/messages"):
        usage = {"input_tokens": 1, "output_tokens": 1}
        message = {
            "id": "m",
            "type": "message",
            "role": "assistant",
            "model": model,
            "content": [],
            "stop_reason": None,
            "stop_sequence": None,
            "usage": usage,
        }
        block = {"type": "text", "text": ""}
        delta = {"type": "text_delta", "text": reply}
        ended = {"stop_reason": "end_turn", "stop_sequence": None}
        return [
            {"type": "message_start", "message": message},
            {"type": "content_block_start", "index": 0, "content_block": block},
            {"type": "content_block_delta", "index": 0, "delta": delta},
            {"type": "content_block_stop", "index": 0},
            {"type": "message_delta", "delta": ended, "usage": usage},
            {"type": "message_stop"},
        ]
    if path.endswith("/responses"):
        part = {"type": "output_text", "text": reply, "annotations": []}
        item = {
            "id": "i",
            "type": "message",
            "role": "assistant",
            "status": "completed",
            "content": [part],
        }
        whole = {
            "id": "r",
            "object": "response",
            "created_at": 1,
            "model": model,
            "status": "completed",
            "output": [item],
            "parallel_tool_calls": True,
            "tool_choice": "auto",
            "tools": [],
        }
        place = {"output_index": 0, "content_index": 0, "item_id": "i"}
        return [
            {"type": "response.created", "response": whole | {"output": []}},
            {"type": "response.output_text.delta", "delta": reply, **place},
            {"type": "response.output_item.done", "output_index": 0, "item": item},
            {"type": "response.completed", "response": whole},
        ]
    head = {"id": "c", "object": "chat.completion.chunk", "created": 1, "model": model}
    return [
        head | {"choices": [{"index": 0, "delta": piece, "finish_reason": end}]}
        for piece, end in (({"content": reply}, None), ({}, "stop"))
    ]


class FakeModelServer:
    """Answers model lists and chats; keeps every request it got."""

    def __init__(self) -> None:
        self.models: list[str] = ["test-model"]
        # What each row of the list says besides its id.
        self.row: dict[str, Any] = {}
        # The whole answer, for a server that is something else.
        self.page: Any = None
        self.list_error: tuple[int, dict[str, Any]] | None = None
        self.chat_error: tuple[int, dict[str, Any]] | None = None
        self.headers: dict[str, str] = {}
        self.key: str | None = None
        self.reply = "ok"
        self.loaded_context = 0
        self.hold: threading.Event | None = None
        self.requests: list[tuple[str, str, dict[str, Any] | None]] = []
        self.port = 0

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self.port}/v1"

    @property
    def chats(self) -> list[dict[str, Any]]:
        """The bodies of the chat requests."""
        return [
            body
            for path, _, body in self.requests
            if body is not None and path.endswith(_CHATS)
        ]

    def answer(self, path: str, auth: str) -> tuple[int, Any]:
        """The status and JSON body for a request, ``None`` for a stream."""
        if path == "/api/ps" and self.loaded_context:
            rows = [
                {"name": name, "context_length": self.loaded_context}
                for name in self.models
            ]
            return 200, {"models": rows}
        path = path.removeprefix("/anthropic").partition("?")[0]
        if not path.startswith("/v1/"):
            return 404, {"error": "not found"}
        if self.key is not None and auth != f"Bearer {self.key}":
            message = f"Incorrect API key provided: {auth.removeprefix('Bearer ')}"
            return 401, {"error": {"message": message, "code": "invalid_api_key"}}
        if path == "/v1/models":
            if self.list_error:
                return self.list_error
            if self.page is not None:
                return 200, self.page
            rows = [{"id": name, "object": "model", **self.row} for name in self.models]
            return 200, {"object": "list", "data": rows}
        if not path.endswith(_CHATS):
            return 404, {"error": {"message": "not found"}}
        return self.chat_error or (200, None)


class _Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def do_GET(self) -> None:
        self._respond(None)

    def do_POST(self) -> None:
        length = int(self.headers.get("content-length") or 0)
        self._respond(json.loads(self.rfile.read(length) or b"{}"))

    def _respond(self, body: dict[str, Any] | None) -> None:
        fake: FakeModelServer = self.server.fake
        auth = self.headers.get("authorization", "")
        if own := self.headers.get("x-api-key"):
            auth = f"Bearer {own}"
        fake.requests.append((self.path, auth, body))
        status, data = fake.answer(self.path, auth)
        if data is None and body is None:
            status, data = 404, {"error": {"message": "not found"}}
        if data is None:
            if fake.hold is not None:
                fake.hold.wait(30)
            model = (body or {}).get("model")
            lines = [
                (
                    f"event: {row['type']}\ndata: {json.dumps(row)}"
                    if "type" in row
                    else f"data: {json.dumps(row)}"
                )
                for row in _chunks(self.path, model, fake.reply)
            ]
            last = ["data: [DONE]"] if self.path.endswith("/completions") else []
            payload = "\n\n".join([*lines, *last, ""]).encode()
            kind = "text/event-stream"
        else:
            payload, kind = json.dumps(data).encode(), "application/json"
        try:
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(payload)))
            for name, value in fake.headers.items():
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(payload)
        except ConnectionError:
            self.close_connection = True

    def log_message(self, format: str, *args: Any) -> None:
        return


@contextmanager
def fake_model_server():
    """Run a :class:`FakeModelServer` for the block."""
    fake = FakeModelServer()
    server = LocalHTTPServer(("127.0.0.1", 0), _Handler)
    server.daemon_threads = True
    server.fake = fake
    fake.port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True)
    thread.start()
    try:
        yield fake
    finally:
        if fake.hold is not None:
            fake.hold.set()
        server.shutdown()
        server.server_close()
