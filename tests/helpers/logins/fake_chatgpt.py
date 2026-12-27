"""The ChatGPT backend on a loopback port: a subscription as KT sees it."""

import json
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any

from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse, StreamingResponse

from kohakuterrarium.llm import model_registry
from kohakuterrarium.llm.codex import auth, provider, web_search
from kohakuterrarium.llm.codex.image import client as image_client
from kohakuterrarium.llm.codex.sign_in.flow import oauth_login
from kohakuterrarium.llm.discovery import discovery
from kohakuterrarium.studio.identity.codex import account, oauth
from kohakuterrarium.studio.setup.connect import attempt
from tests.helpers.logins.fake_codex_issuer import FakeIssuer, fake_codex_issuer
from tests.helpers.network.local_server import serving

PIXEL = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
USAGE = {
    "input_tokens": 120,
    "output_tokens": 8,
    "total_tokens": 128,
    "input_tokens_details": {"cached_tokens": 100},
    "output_tokens_details": {"reasoning_tokens": 0},
}

Output = list[dict[str, Any]]


def says(text: str, phase: str = "final_answer") -> Output:
    """The output of a turn that answers ``text``."""
    part = {"type": "output_text", "text": text, "annotations": []}
    message = {"type": "message", "role": "assistant", "phase": phase}
    return [{**message, "content": [part]}]


def calls(name: str, **arguments: Any) -> Output:
    """The output of a turn that calls one tool."""
    call = {"type": "function_call", "name": name, "call_id": f"call_{name}"}
    return [{**call, "arguments": json.dumps(arguments)}]


class FakeChatGPT:
    """Serves the login of ``issuer``; what a turn answers is given in advance."""

    def __init__(self, issuer: FakeIssuer) -> None:
        self.issuer = issuer
        # The access tokens that are good.
        self.good = {"access"}
        # Each an output, or a function that gives it when its turn has come.
        self.turns: list[Output | Callable[[], Output]] = []
        # (the way it came, its body), for every request of a turn.
        self.asked: list[tuple[str, dict[str, Any]]] = []
        # What a picture took, as the service counts it.
        self.drew = {"input_tokens": 100, "output_tokens": 1000}
        self.requests: list[tuple[str, dict[str, Any]]] = []
        # The models it lists, None for no list, and those of them it refuses all the same.
        self.models: list[str] | None = None
        self.withheld: set[str] = set()
        # Off: an open socket closes after its answer, and no new one opens.
        self.sockets = True
        self.headers: dict[str, str] = {}
        self.usage: dict[str, Any] | None = {}
        self.credits: dict[str, Any] | None = {}
        # What a request for a new limit is answered: a code, or an HTTP status.
        self.outcome: str | int | None = "reset"
        # The account that the last request over HTTP named.
        self.account: str | None = None
        # The account that each kind of picture request named last.
        self.accounts: dict[str, str | None] = {}

    def _refused(self, request: Request | WebSocket) -> bool:
        token = request.headers.get("authorization", "").removeprefix("Bearer ")
        return token not in self.good

    def _events(self, way: str, body: dict[str, Any]) -> Iterator[dict[str, Any]]:
        self.asked.append((way, body))
        output = self.turns.pop(0)
        if callable(output):
            output = output()
        for at, item in enumerate(output):
            item = {"id": f"item_{at}", "status": "completed", **item}
            for part in item.get("content") or ():
                delta = {"item_id": item["id"], "output_index": at, "content_index": 0}
                yield {
                    "type": "response.output_text.delta",
                    **delta,
                    "delta": part["text"],
                    "logprobs": [],
                }
            yield {
                "type": "response.output_item.done",
                "output_index": at,
                "item": item,
            }
        response = {
            "id": f"resp_{len(self.asked)}",
            "object": "response",
            "created_at": 1,
            "model": body["model"],
            "status": "completed",
            "output": output,
            "parallel_tool_calls": True,
            "tool_choice": "auto",
            "tools": [],
            "usage": USAGE,
        }
        yield {"type": "response.completed", "response": response}

    def app(self) -> FastAPI:
        app = FastAPI()

        @app.middleware("http")
        async def signed_in(request: Request, call_next):
            if self._refused(request):
                return JSONResponse({"error": {"message": "token expired"}}, 401)
            self.account = request.headers.get("chatgpt-account-id")
            return await call_next(request)

        @app.get("/codex/models")
        async def models():
            if self.models is None:
                return JSONResponse({"detail": "Not now"}, 503)
            rows = [{"slug": name, "display_name": name} for name in self.models]
            return {"models": rows}

        @app.post("/codex/responses")
        async def respond(request: Request):
            body = await request.json()
            if body["model"] in self.withheld:
                said = "The model is not supported when using Codex with a ChatGPT account."
                return JSONResponse({"detail": said}, 400)
            events = self._events("http", body)
            numbered = ({**e, "sequence_number": n} for n, e in enumerate(events))
            lines = (f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in numbered)
            return StreamingResponse(
                lines, media_type="text/event-stream", headers=self.headers
            )

        @app.websocket("/codex/responses")
        async def converse(ws: WebSocket):
            if self._refused(ws) or not self.sockets:
                refusal = 401 if self.sockets else 404
                await ws.send_denial_response(JSONResponse({}, refusal))
                return
            await ws.accept()
            try:
                while self.sockets:
                    body = await ws.receive_json()
                    for number, event in enumerate(self._events("socket", body)):
                        await ws.send_json({**event, "sequence_number": number})
                await ws.close()
            except WebSocketDisconnect:
                return

        @app.post("/codex/images/{what}")
        async def draw(what: str, request: Request):
            self.requests.append((what, await request.json()))
            self.accounts[what] = self.account
            picture = {"b64_json": PIXEL, "generation_id": "gen_1"}
            return {"data": [picture], "output_format": "png", "usage": self.drew}

        @app.get("/wham/usage")
        async def usage():
            return JSONResponse(self.usage or {}, 503 if self.usage is None else 200)

        @app.get("/wham/rate-limit-reset-credits")
        async def credits():
            return JSONResponse(
                self.credits or {}, 503 if self.credits is None else 200
            )

        @app.post("/wham/rate-limit-reset-credits/consume")
        async def consume(request: Request):
            self.requests.append(("consume", await request.json()))
            if isinstance(self.outcome, int):
                return JSONResponse({}, self.outcome)
            return {"code": self.outcome}

        return app


@contextmanager
def fake_chatgpt(monkeypatch) -> Iterator[FakeChatGPT]:
    """KT signs in, talks, searches, draws and reads its usage at a local server."""
    with fake_codex_issuer(monkeypatch) as issuer:
        fake = FakeChatGPT(issuer)
        monkeypatch.setattr(auth, "TOKEN_URL", f"{issuer.url}/oauth/token")
        # The login server is local, so the real sign-in may run.
        for module in (oauth, attempt):
            monkeypatch.setattr(module, "oauth_login", oauth_login)
        with serving(fake.app()) as url:
            for module in (provider, discovery, web_search, image_client):
                monkeypatch.setattr(module, "CODEX_BASE_URL", f"{url}/codex")
            # Nothing is known of the speeds of its models.
            monkeypatch.setattr(model_registry, "_MODELS_DEV_URL", f"{url}/api.json")
            credits_url = f"{url}/wham/rate-limit-reset-credits"
            monkeypatch.setattr(account, "USAGE_URL", f"{url}/wham/usage")
            monkeypatch.setattr(account, "RESET_CREDITS_URL", credits_url)
            monkeypatch.setattr(account, "CONSUME_URL", f"{credits_url}/consume")
            yield fake
