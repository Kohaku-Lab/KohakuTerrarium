"""The web of these tests: a transport that records each request and answers it."""

import json
from types import SimpleNamespace

import httpx
import pytest

from kohakuterrarium.builtins.tools.web import ddgs_package
from kohakuterrarium.builtins.tools.web import deepseek as deepseek_web
from kohakuterrarium.builtins.tools.web import search as web_search
from kohakuterrarium.builtins.tools.web.page import ways


class Web(SimpleNamespace):
    """``answer`` replies to a request; ``requests`` are those that were made."""

    @property
    def asked(self) -> list[str]:
        """The host of each request."""
        return [request.url.host for request in self.requests]

    @property
    def bodies(self) -> list:
        return [json.loads(request.content) for request in self.requests]

    def says(self, status=200, **response) -> None:
        self.answer = lambda _request: httpx.Response(status, **response)


@pytest.fixture
def web(monkeypatch):
    """The web without a browser and the search package, with a DeepSeek key and no waiting."""
    site = Web(requests=[], answer=lambda _request: httpx.Response(404))
    original = httpx.AsyncClient

    async def handle(request):
        site.requests.append(request)
        reply = site.answer(request)
        return await reply if hasattr(reply, "__await__") else reply

    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        lambda **kw: original(**{**kw, "transport": httpx.MockTransport(handle)}),
    )
    for module in (deepseek_web, web_search):
        monkeypatch.setattr(module, "get_api_key", lambda _provider: "test-secret")
    monkeypatch.setattr(deepseek_web, "_NEXT_REQUEST", {})
    monkeypatch.setattr(deepseek_web, "_pace_delay", lambda _endpoint: 0)
    monkeypatch.setattr(deepseek_web, "MAX_ATTEMPTS", 1)
    monkeypatch.setattr(ddgs_package, "DDGS", None)
    monkeypatch.setattr(ways.browser_program.PROGRAM, "uses", lambda: "")
    return site
