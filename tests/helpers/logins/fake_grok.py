"""xAI on a loopback port, and a Grok CLI that keeps its own login."""

import json
import os
import sys
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response, StreamingResponse

from kohakuterrarium.llm.grok import auth
from kohakuterrarium.llm.grok.video import GrokVideoClient
from tests.helpers.logins.grok_usage_script import BILLING_HOST, billing_body
from tests.helpers.network.local_server import lead_hosts_to, serving

FILES = "vidgen.x.ai"
VIDEO = b"\0\0\0\x18ftypmp42"
# ``grok models`` puts the login that waits in ``next.json`` in its place.
PROGRAM = """\
import os, sys
home = os.environ["GROK_HOME"]
if sys.argv[1] == "--version":
    print("grok 1.2.3")
elif os.path.exists(os.path.join(home, "next.json")):
    os.replace(os.path.join(home, "next.json"), os.path.join(home, "auth.json"))
"""


class FakeGrok:
    """Answers chats in the given order and accepts the access tokens in ``good``."""

    def __init__(self, folder: Path) -> None:
        self.home = folder / "grok"
        self.home.mkdir(parents=True)
        self.good: set[str] = set()
        # A text, or (tool, arguments).
        self.turns: list[str | tuple[str, dict[str, Any]]] = []
        self.chats: list[dict[str, Any]] = []
        # (host, path, access token, body) of every request.
        self.requests: list[tuple[str, str, str, dict[str, Any]]] = []
        self.versions: set[str] = set()
        self.used = 12.5
        self.picture = ""
        # What each question about a video is answered: a body or an HTTP status.
        self.video: list[dict[str, Any] | int] = []
        self.failed_downloads = 0

    def signs_in(self, access: str, file: str = "auth.json") -> None:
        """The CLI holds this login (or gets it when it renews the present one)."""
        login = {"key": access, "expires_at": time.time() + 40 * 86400}
        text = json.dumps({"issuer/client": login})
        (self.home / file).write_text(text, encoding="utf-8")

    def ends_login(self, access: str) -> None:
        """Only ``access`` is good from now on; the CLI gets it when asked."""
        self.good = {access}
        self.signs_in(access, "next.json")

    def install_program(self, monkeypatch) -> None:
        folder = self.home / "programs"
        folder.mkdir()
        script = folder / "grok_program.py"
        script.write_text(PROGRAM, encoding="utf-8")
        start = f'"{sys.executable}" -I -S "{script}"'
        if os.name == "nt":
            (folder / "grok.cmd").write_text(f"@{start} %*\r\n", encoding="utf-8")
        else:
            (folder / "grok").write_text(f'#!/bin/sh\nexec {start} "$@"\n')
            (folder / "grok").chmod(0o755)
        monkeypatch.setenv("PATH", str(folder), prepend=os.pathsep)

    def _answer(self, body: dict[str, Any]) -> Iterator[str]:
        self.chats.append(body)
        turn = self.turns.pop(0)
        if isinstance(turn, str):
            delta, end = {"content": turn}, "stop"
        else:
            name, arguments = turn
            called = {"name": name, "arguments": json.dumps(arguments)}
            call = {"index": 0, "id": f"c{len(self.chats)}", "type": "function"}
            delta, end = {"tool_calls": [{**call, "function": called}]}, "tool_calls"
        for piece, reason in ((delta, None), ({}, end)):
            choice = {"index": 0, "delta": piece, "finish_reason": reason}
            head = {"id": "r", "object": "chat.completion.chunk", "created": 1}
            chunk = {**head, "model": body["model"], "choices": [choice]}
            yield f"data: {json.dumps(chunk)}\n\n"
        yield "data: [DONE]\n\n"

    def app(self) -> FastAPI:
        app = FastAPI()

        @app.middleware("http")
        async def signed_in(request: Request, call_next):
            host = request.headers["host"]
            token = request.headers.get("authorization", "").removeprefix("Bearer ")
            raw = await request.body()
            body = json.loads(raw) if raw else {}
            self.requests.append((host, request.url.path, token, body))
            self.versions.add(request.headers.get("x-grok-client-version", ""))
            if host != FILES and token not in self.good:
                return JSONResponse({"error": {"code": "bad_token"}}, 401)
            return await call_next(request)

        @app.post("/v1/chat/completions")
        async def chat(request: Request):
            answer = self._answer(await request.json())
            return StreamingResponse(answer, media_type="text/event-stream")

        @app.get("/v1/billing")
        async def billing():
            return billing_body(self.used)

        @app.post("/v1/images/{what}")
        async def draw(what: str):
            drawn = {"b64_json": self.picture, "mime_type": "image/png"}
            # 0.04 dollars.
            return {"data": [drawn], "usage": {"cost_in_usd_ticks": 400_000_000}}

        @app.post("/v1/videos/generations")
        async def film():
            return {"request_id": "video-1"}

        @app.get("/v1/videos/video-1")
        async def progress():
            now = self.video.pop(0)
            return Response(status_code=now) if isinstance(now, int) else now

        @app.get("/video.mp4")
        async def file():
            if self.failed_downloads:
                self.failed_downloads -= 1
                return Response(status_code=502)
            return Response(VIDEO, media_type="video/mp4")

        return app


@contextmanager
def fake_grok(monkeypatch, folder: Path) -> Iterator[FakeGrok]:
    """KT talks to a local xAI and finds a Grok CLI, which nobody chose yet."""
    fake = FakeGrok(folder)
    monkeypatch.setenv("GROK_HOME", str(fake.home))
    monkeypatch.setenv("OPENCODE_AUTH_FILE", str(folder / "opencode.json"))
    auth._grok_version_cache.clear()
    fake.install_program(monkeypatch)
    monkeypatch.setitem(GrokVideoClient.__init__.__kwdefaults__, "poll_interval", 0)
    with serving(fake.app()) as url:
        lead_hosts_to(monkeypatch, url, auth.XAI_HOST, BILLING_HOST, FILES)
        yield fake
