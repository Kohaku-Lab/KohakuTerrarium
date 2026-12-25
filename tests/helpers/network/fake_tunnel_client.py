"""Stands in for OpenAI's ``tunnel-client``: takes its arguments and has its local pages.

``POST /ask`` there plays a request that comes from ChatGPT. The folder named by
``FAKE_TUNNEL_CLIENT``, or the one a copy of this file is in, gets ``client-seen.json``,
how it was started, and may hold ``openai-answers.json``, what OpenAI answers it instead
of "ok", or ``says-nothing``, with which the program runs and never answers.
"""

import json
import os
import sys
import threading
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from socketserver import TCPServer

FOLDER = Path(os.environ.get("FAKE_TUNNEL_CLIENT") or Path(__file__).parent)
KEY = "sk-stand-in-0123456789"


def launcher(folder: Path) -> Path:
    """A program that behaves like ``tunnel-client``, kept in ``folder``.

    It is a wrapper that waits for the program itself, as npm installs some.
    """
    folder.mkdir(parents=True, exist_ok=True)
    start = f'"{sys.executable}" "{__file__}"'
    if os.name == "nt":
        path = folder / "tunnel-client.cmd"
        about = f"@set FAKE_TUNNEL_CLIENT={folder}\r\n"
        path.write_text(f"{about}@{start} %*\r\n", encoding="utf-8")
    else:
        path = folder / "tunnel-client"
        about = f'#!/bin/sh\nexport FAKE_TUNNEL_CLIENT="{folder}"\n'
        path.write_text(f'{about}{start} "$@"\n', encoding="utf-8")
        path.chmod(0o755)
    return path


def _forward(body: bytes) -> bytes:
    """Hand a request on as the real one does, with the header it was given."""
    name, reference = os.environ["MCP_EXTRA_HEADERS"].split(": ")
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
        name: os.environ[reference.removeprefix("env:")],
    }
    request = urllib.request.Request(os.environ["MCP_SERVER_URL"], body, headers)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    return opener.open(request, timeout=30).read()


class _Pages(BaseHTTPRequestHandler):
    def _reply(self, body: bytes) -> None:
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        if self.path == "/readyz":
            return self._reply(b"ready")
        answers = FOLDER / "openai-answers.json"
        refused = (
            json.loads(answers.read_text(encoding="utf-8")) if answers.exists() else {}
        )
        page = {"component": "control-plane", "status": "ok", "state": "idle"}
        if refused:
            page.update(status="degraded", state="backoff")
        self._reply(json.dumps({**page, "details": refused}).encode())

    def do_POST(self) -> None:
        body = self.rfile.read(int(self.headers["Content-Length"]))
        self._reply(_forward(body))

    def log_message(self, *args) -> None:
        pass


class _Server(ThreadingHTTPServer):
    """One that does not look up the name of its address, which some computers wait for."""

    def server_bind(self) -> None:
        TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]


def main() -> None:
    pairs = (arg.lstrip("-").split("=", 1) for arg in sys.argv[1:] if "=" in arg)
    given = dict(pairs)
    seen = {"argv": sys.argv, "env": dict(os.environ)}
    (FOLDER / "client-seen.json").write_text(json.dumps(seen), encoding="utf-8")
    assert "log.level" not in given or "log.format" in given
    print(
        "Probing MCP server", os.environ["MCP_SERVER_URL"], file=sys.stderr, flush=True
    )
    kind, _, key_file = given["control-plane.api-key"].partition(":")
    assert kind == "file" and Path(key_file).read_text(encoding="utf-8").strip() == KEY
    host, port = given["health.listen-addr"].rsplit(":", 1)
    if (FOLDER / "says-nothing").exists():
        threading.Event().wait()
    server = _Server((host, int(port)), _Pages)
    url_file = Path(given["health.url-file"])
    url_file.write_text(f"http://{host}:{server.server_port}", encoding="utf-8")
    server.serve_forever()


if __name__ == "__main__":
    main()
