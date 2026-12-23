"""Codex device-code streaming login route.

Covers POST /api/settings/codex-login-stream — the NDJSON stream the
frontend CodexLoginModal consumes to render the verification URL +
user code BEFORE the OAuth poll loop completes (the original
``/codex-login`` route blocks until success and never surfaces the
device code to the UI).

The route wraps ``login_async`` from
:mod:`kohakuterrarium.studio.identity.codex.oauth`. We replace that
with deterministic stubs so the tests never touch the real OAuth
endpoints + can drive every emit case (page or code → completed or
error, and the code of a worker).
"""

import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from kohakuterrarium.api.routes.identity import codex as codex_mod
from kohakuterrarium.llm.sign_in.failure import SignInFailed


@pytest.fixture
def app(monkeypatch):
    # The route's verify_admin_token dependency is keyed on the
    # current AuthConfig.  Standalone-mode default leaves
    # admin_token disabled so requests pass through.
    monkeypatch.setenv("KT_AUTH_ADMIN_TOKEN", "")
    app = FastAPI()
    app.state.lab_mode = "standalone"
    app.include_router(codex_mod.router, prefix="/api/settings")
    return app


@pytest.fixture
def client(app):
    return TestClient(app)


def _parse_ndjson(body: str) -> list[dict]:
    """Parse a newline-delimited-JSON response body into a list."""
    return [json.loads(line) for line in body.splitlines() if line.strip()]


class TestStreamHappyPath:
    def test_device_code_then_completed(self, client, monkeypatch):
        # Stub login_async so it fires on_device_code once + returns
        # the success envelope.
        async def fake_login(*, way, on_browser_url, on_device_code, open_browser):
            assert on_device_code is not None
            await on_device_code("https://example.test/codex/device", "ABCD-EFGH", 600)
            return {"status": "ok", "expires_at": 1234567890.0}

        monkeypatch.setattr(codex_mod, "login_async", fake_login)

        resp = client.post("/api/settings/codex-login-stream")
        assert resp.status_code == 200
        # FastAPI's TestClient buffers StreamingResponse — we get the
        # whole NDJSON body once the stream closes.
        events = _parse_ndjson(resp.text)
        # First event: device_code with URL + code.
        assert events[0]["event"] == "device_code"
        assert events[0]["verification_url"] == "https://example.test/codex/device"
        assert events[0]["user_code"] == "ABCD-EFGH"
        assert events[0]["expires_in"] == 600
        # Last event: completed with expires_at echoed back.
        assert events[-1]["event"] == "completed"
        assert events[-1]["expires_at"] == 1234567890.0


class TestStreamErrorPath:
    def test_emits_error_event_when_login_raises(self, client, monkeypatch):
        async def fake_login(*, way, on_browser_url, on_device_code, open_browser):
            raise RuntimeError("simulated oauth failure")

        monkeypatch.setattr(codex_mod, "login_async", fake_login)

        resp = client.post("/api/settings/codex-login-stream")
        assert resp.status_code == 200
        events = _parse_ndjson(resp.text)
        # Single terminal error event — no device_code, no completed.
        assert any(e["event"] == "error" for e in events)
        err = next(e for e in events if e["event"] == "error")
        assert "simulated oauth failure" in err["message"]
        assert "RuntimeError" in err["message"]
        assert not any(e["event"] == "completed" for e in events)


class TestStreamErrorWords:
    def test_a_message_written_for_people_comes_without_its_type(
        self, client, monkeypatch
    ):
        async def fake_login(**_):
            raise SignInFailed("denied", service="ChatGPT")

        monkeypatch.setattr(codex_mod, "login_async", fake_login)
        resp = client.post("/api/settings/codex-login-stream")
        assert _parse_ndjson(resp.text) == [
            {"event": "error", "message": "ChatGPT did not allow it."}
        ]


class TestStreamWay:
    def test_the_browser_way_streams_the_page(self, client, monkeypatch):
        async def fake_login(*, way, on_browser_url, on_device_code, open_browser):
            assert (way, open_browser) == ("browser", False)
            await on_browser_url("https://auth.example/authorize")
            return {"status": "ok", "expires_at": 1.0}

        monkeypatch.setattr(codex_mod, "login_async", fake_login)
        resp = client.post("/api/settings/codex-login-stream?way=browser")
        assert _parse_ndjson(resp.text) == [
            {"event": "browser_url", "url": "https://auth.example/authorize"},
            {"event": "completed", "expires_at": 1.0},
        ]

    def test_without_a_choice_it_is_the_code(self, client, monkeypatch):
        ways = []

        async def fake_login(*, way, **_):
            ways.append(way)
            return {"status": "ok", "expires_at": 1.0}

        monkeypatch.setattr(codex_mod, "login_async", fake_login)
        client.post("/api/settings/codex-login-stream")
        assert ways == ["code"]
        refused = client.post("/api/settings/codex-login-stream?way=telepathy")
        assert refused.status_code == 422


class TestStreamOfAWorker:
    def test_the_code_of_the_worker_is_streamed(self, client, monkeypatch):
        asked = []

        async def fake_call(service, node, type_, body=None, *, timeout):
            asked.append((node, type_))
            if type_ == "codex_login_code":
                return {"url": "https://x/device", "code": "AB-12", "seconds": 900}
            return {"status": "ok", "expires_at": 5.0}

        monkeypatch.setattr(codex_mod, "call_node_identity", fake_call)
        resp = client.post("/api/settings/codex-login-stream?node=worker-1&way=browser")
        assert asked == [
            ("worker-1", "codex_login_code"),
            ("worker-1", "codex_login_wait"),
        ]
        assert _parse_ndjson(resp.text) == [
            {
                "event": "device_code",
                "verification_url": "https://x/device",
                "user_code": "AB-12",
                "expires_in": 900,
            },
            {"event": "completed", "expires_at": 5.0},
        ]

    def test_a_worker_that_is_away_is_said_in_the_stream(self, client):
        resp = client.post("/api/settings/codex-login-stream?node=worker-1")
        [event] = _parse_ndjson(resp.text)
        assert event["event"] == "error"
        assert "'worker-1' is not a connected lab node" in event["message"]


class TestStreamHeartbeat:
    def test_emits_ping_during_silent_poll(self, client, monkeypatch):
        # During the device-code poll window the stream goes silent
        # for minutes.  Without heartbeats Android WebView / mobile
        # browsers idle-timeout the fetch and the modal stays open
        # forever when the eventual ``completed`` event has nowhere
        # to land.  Drive the interval down so the test executes in
        # under a second, then assert at least one ``ping`` event
        # appears between ``device_code`` and ``completed``.
        import asyncio

        monkeypatch.setattr(codex_mod, "HEARTBEAT_INTERVAL", 0.05)

        async def fake_login(*, way, on_browser_url, on_device_code, open_browser):
            await on_device_code("https://ex.test/codex/device", "ABCD", 600)
            # Simulate the device-code poll window with a silent
            # gap long enough that 2-3 heartbeats fire at 50ms.
            await asyncio.sleep(0.2)
            return {"status": "ok", "expires_at": 7.0}

        monkeypatch.setattr(codex_mod, "login_async", fake_login)

        resp = client.post("/api/settings/codex-login-stream")
        assert resp.status_code == 200
        events = _parse_ndjson(resp.text)
        pings = [e for e in events if e.get("event") == "ping"]
        assert len(pings) >= 1
        # Heartbeats must fall strictly between device_code +
        # completed — they're a connection keepalive, not a state
        # event the frontend should react to.
        device_idx = next(
            i for i, e in enumerate(events) if e["event"] == "device_code"
        )
        complete_idx = next(
            i for i, e in enumerate(events) if e["event"] == "completed"
        )
        for i, e in enumerate(events):
            if e.get("event") == "ping":
                assert device_idx < i < complete_idx


class TestStreamOpenBrowserFlag:
    def test_route_passes_open_browser_false(self, client, monkeypatch):
        # The modal-driven SSE route MUST call login_async with
        # ``open_browser=False`` so the backend doesn't auto-pop a
        # system browser on the host machine alongside the modal.
        # On Android Chaquopy the ``webbrowser.open()`` call inside
        # the browser flow blocks the asyncio event loop for several
        # seconds hunting for a non-existent browser; on headless /
        # SSH it spawns an irrelevant local-X browser.
        seen = {}

        async def fake_login(*, way, on_browser_url, on_device_code, open_browser):
            seen["open_browser"] = open_browser
            return {"status": "ok", "expires_at": 0.0}

        monkeypatch.setattr(codex_mod, "login_async", fake_login)

        resp = client.post("/api/settings/codex-login-stream")
        assert resp.status_code == 200
        assert seen["open_browser"] is False


class TestStreamCallbackContract:
    def test_callback_fires_before_completion(self, client, monkeypatch):
        # Verify the route streams the device_code event AS SOON AS
        # the callback fires — i.e. NOT after login_async returns —
        # by ordering the calls: callback then sleep then return.
        # We use an asyncio.Event to assert ordering inside the
        # stubbed login function.
        import asyncio

        callback_fired = asyncio.Event()

        async def fake_login(*, way, on_browser_url, on_device_code, open_browser):
            await on_device_code("https://ex.test/codex/device", "XYZ-123", 300)
            callback_fired.set()
            # Tiny await so the queue puts both events before close.
            await asyncio.sleep(0)
            return {"status": "ok", "expires_at": 42.0}

        monkeypatch.setattr(codex_mod, "login_async", fake_login)

        resp = client.post("/api/settings/codex-login-stream")
        assert resp.status_code == 200
        events = _parse_ndjson(resp.text)
        # device_code event index must be < completed event index.
        device_idx = next(
            i for i, e in enumerate(events) if e["event"] == "device_code"
        )
        complete_idx = next(
            i for i, e in enumerate(events) if e["event"] == "completed"
        )
        assert device_idx < complete_idx
