"""An OpenAI-compatible model server on a loopback port, scripted per test."""

import json
import threading
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any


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
            if path.endswith(("/completions", "/messages"))
        ]

    def answer(self, path: str, auth: str) -> tuple[int, Any]:
        """The status and JSON body for a request, ``None`` for a stream."""
        if path == "/api/ps" and self.loaded_context:
            rows = [
                {"name": name, "context_length": self.loaded_context}
                for name in self.models
            ]
            return 200, {"models": rows}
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
        if not path.endswith(("/completions", "/messages")):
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
        fake.requests.append((self.path, auth, body))
        status, data = fake.answer(self.path, auth)
        if data is None:
            if fake.hold is not None:
                fake.hold.wait(30)
            pieces = [{"content": fake.reply}, {}]
            lines = [
                "data: "
                + json.dumps(
                    {
                        "id": "c",
                        "object": "chat.completion.chunk",
                        "created": 1,
                        "model": (body or {}).get("model"),
                        "choices": [
                            {
                                "index": 0,
                                "delta": piece,
                                "finish_reason": None if piece else "stop",
                            }
                        ],
                    }
                )
                for piece in pieces
            ]
            payload = "\n\n".join([*lines, "data: [DONE]", ""]).encode()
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
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    server.daemon_threads = True
    server.fake = fake
    fake.port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield fake
    finally:
        if fake.hold is not None:
            fake.hold.set()
        server.shutdown()
        server.server_close()
