"""Signing in to ChatGPT over HTTP."""

import asyncio
import json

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
    async with asyncio.timeout(30):
        # A slow machine keeps the line alive before the code is there, too.
        while (first := await anext(lines)) == {"event": "ping"}:
            pass
    assert first == {
        "event": "device_code",
        "verification_url": "https://x/device",
        "user_code": "AB-12",
        "expires_in": 600,
    }
    assert await asyncio.wait_for(anext(lines), 30) == {"event": "ping"}
    allowed.set()
    rest = [line async for line in lines if line["event"] != "ping"]
    assert rest == [{"event": "completed", "expires_at": 7.0}]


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
    told = client.post("/codex-login-stream").json()
    assert (told["event"], told["message"]) == ("error", words)
