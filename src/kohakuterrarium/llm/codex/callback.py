"""The local address the browser returns to after a Codex sign-in."""

from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any
from urllib.parse import parse_qs, urlparse


class CallbackServer(HTTPServer):
    """Listens on ``port`` of this computer and keeps what the redirect brought."""

    def __init__(self, port: int) -> None:
        self.auth_code: str | None = None
        self.callback_state: str | None = None
        self.answered = False
        super().__init__(("127.0.0.1", port), CallbackHandler)


class CallbackHandler(BaseHTTPRequestHandler):
    """Capture the localhost OAuth redirect parameters."""

    # a connection opened ahead and never used gives way to the next one
    timeout = 5

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        qs = parse_qs(parsed.query)
        server: Any = self.server
        if not qs.keys() & {"code", "state", "error"}:
            self.send_error(404)
            return
        server.answered = True
        server.auth_code = qs.get("code", [None])[0]
        server.callback_state = qs.get("state", [None])[0]
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        self.wfile.write(
            b"<html><body>"
            b"<h2>Authentication successful!</h2>"
            b"<p>You can close this tab.</p>"
            b"</body></html>"
        )

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        pass
