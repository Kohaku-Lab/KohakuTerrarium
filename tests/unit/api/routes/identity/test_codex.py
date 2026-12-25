"""Signing in to ChatGPT over HTTP, and what a refused reset says."""

import asyncio
import json

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from kohakuterrarium.api.routes.identity import codex
from kohakuterrarium.llm.sign_in.failure import SignInFailed


@pytest.fixture
def client():
    app = FastAPI()
    app.include_router(codex.router)
    return TestClient(app)


def _events(answer) -> list[dict]:
    return [json.loads(line) for line in answer.text.splitlines()]


async def test_the_code_is_shown_while_the_sign_in_still_waits(monkeypatch):
    """And the line is kept alive meanwhile: a phone drops one that says nothing."""
    monkeypatch.setattr(codex, "HEARTBEAT_INTERVAL", 0.001)
    allowed = asyncio.Event()

    async def signs_in(*, way, on_device_code, open_browser, **_):
        assert (way, open_browser) == ("code", False)
        await on_device_code("https://x/device", "AB-12", 600)
        await allowed.wait()
        return {"status": "ok", "expires_at": 7.0}

    monkeypatch.setattr(codex, "login_async", signs_in)
    answer = await codex.codex_login_stream(node="", way="code", service=None)
    lines = (json.loads(line) async for line in answer.body_iterator)
    async with asyncio.timeout(5):
        # A slow machine keeps the line alive before the code is there, too.
        while (first := await anext(lines)) == {"event": "ping"}:
            pass
    assert first == {
        "event": "device_code",
        "verification_url": "https://x/device",
        "user_code": "AB-12",
        "expires_in": 600,
    }
    assert await asyncio.wait_for(anext(lines), 5) == {"event": "ping"}
    allowed.set()
    rest = [line async for line in lines if line["event"] != "ping"]
    assert rest == [{"event": "completed", "expires_at": 7.0}]


def test_the_page_way_gives_the_address_and_opens_nothing(client, monkeypatch):
    async def signs_in(*, way, on_browser_url, open_browser, **_):
        assert (way, open_browser) == ("browser", False)
        await on_browser_url("https://auth.example/authorize")
        return {"expires_at": 1.0}

    monkeypatch.setattr(codex, "login_async", signs_in)
    assert _events(client.post("/codex-login-stream?way=browser")) == [
        {"event": "browser_url", "url": "https://auth.example/authorize"},
        {"event": "completed", "expires_at": 1.0},
    ]
    assert client.post("/codex-login-stream?way=telepathy").status_code == 422


@pytest.mark.parametrize(
    "error, words",
    [
        (RuntimeError("no line"), "RuntimeError: no line"),
        (SignInFailed("denied", service="ChatGPT"), "ChatGPT did not allow it."),
    ],
)
def test_a_sign_in_that_fails_says_why(client, monkeypatch, error, words):
    async def fails(**_):
        raise error

    monkeypatch.setattr(codex, "login_async", fails)
    answer = client.post("/codex-login-stream")
    [told] = _events(answer)
    assert (told["event"], told["message"]) == ("error", words)


def _refused(status: int) -> httpx.HTTPStatusError:
    request = httpx.Request("POST", "https://chatgpt.com")
    answer = httpx.Response(status, request=request)
    return httpx.HTTPStatusError("refused", request=request, response=answer)


@pytest.mark.parametrize(
    "error, status",
    [
        (PermissionError("not signed in"), 401),
        (_refused(401), 401),
        (_refused(500), 502),
        (RuntimeError("network"), 502),
    ],
)
def test_a_reset_that_fails(client, monkeypatch, error, status):
    async def fails(**_):
        raise error

    monkeypatch.setattr(codex, "consume_reset_credit_async", fails)
    assert client.post("/codex-reset-consume", json={}).status_code == status
