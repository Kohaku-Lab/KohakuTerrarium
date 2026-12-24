"""Exercise Codex authentication, request projection, and streaming transports."""

import asyncio
import base64
import inspect
import io
import json
import os
import random
import subprocess
import sys
import time
from copy import deepcopy
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
from openai.resources.responses import AsyncResponses
from openai.types.responses import ResponseUsage
from PIL import Image
from websockets import serve
from websockets.exceptions import ConnectionClosedError
from websockets.frames import Close

from kohakuterrarium.errors import LLMNotConfiguredError
from kohakuterrarium.llm.base import ToolSchema
from kohakuterrarium.llm.codex import provider as cp
from kohakuterrarium.llm.codex.auth import CodexTokens
from kohakuterrarium.llm.codex.provider import CODEX_BASE_URL, CodexOAuthProvider
from kohakuterrarium.llm.recovery.errors import ErrorClass, classify_openai_error
from kohakuterrarium.llm.responses.ws import ResponsesWSError
from kohakuterrarium.llm.stream.tool_progress import observe_tool_call_progress

pytestmark = [
    pytest.mark.skipif(not cp.HAS_OPENAI, reason="openai SDK not installed"),
    pytest.mark.real_llm_provider,
]


@dataclass
class _FakeTokens:
    access_token: str = "oauth-token-xyz"

    def is_expired(self) -> bool:
        return False


def test_provider_configuration_does_not_import_the_request_sdk():
    root = Path(__file__).resolve().parents[4]
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "import sys; from kohakuterrarium.llm.codex.provider import CodexOAuthProvider; "
            "p=CodexOAuthProvider(model='test-model',api_key='test-key'); "
            "assert p._client is None; assert 'openai' not in sys.modules",
        ],
        cwd=root,
        env={**os.environ, "PYTHONPATH": str(root / "src")},
        capture_output=True,
        text=True,
        check=True,
    )
    assert result.returncode == 0


class TestApiKeyMode:
    def test_missing_sdk_at_client_creation_keeps_no_partial_client(self, monkeypatch):
        def unavailable(name):
            assert name == "openai"
            raise ImportError("unavailable SDK")

        monkeypatch.setattr(cp, "AsyncOpenAI", None)
        monkeypatch.setattr(cp, "importlib", SimpleNamespace(import_module=unavailable))
        provider = CodexOAuthProvider(model="test-model", api_key="test-key")
        with pytest.raises(ImportError, match="openai not installed"):
            provider._rebuild_client()
        assert provider._client is None

    async def test_api_key_mode_skips_oauth_and_uses_base_url(self):

        p = CodexOAuthProvider(
            model="gpt-x", api_key="sk-custom", base_url="https://my.host/v1"
        )
        await p.ensure_authenticated()

        assert p._tokens is None  # no OAuth token loaded
        assert p._client is not None
        assert "my.host/v1" in str(p._client.base_url)

    async def test_ensure_valid_token_builds_client_without_tokens(self):
        p = CodexOAuthProvider(model="gpt-x", api_key="sk-custom")
        await p._ensure_valid_token()
        assert p._client is not None

    def test_with_model_preserves_api_key_and_base_url(self):
        p = CodexOAuthProvider(
            model="a", api_key="sk-custom", base_url="https://my.host/v1"
        )
        clone = p.with_model("b")
        assert clone._api_key == "sk-custom"
        assert clone._base_url == "https://my.host/v1"
        assert clone._token_lock is p._token_lock


class TestOAuthMode:
    async def test_oauth_mode_uses_codex_base_url_and_token(self, monkeypatch):
        # No api_key -> OAuth path. Stub token load so no disk login is read.
        monkeypatch.setattr(
            cp.CodexTokens, "load", classmethod(lambda cls, path=None: _FakeTokens())
        )

        p = CodexOAuthProvider(model="gpt-x")  # no api_key
        await p.ensure_authenticated()

        assert p._api_key is None
        assert isinstance(p._tokens, _FakeTokens)
        assert str(p._client.base_url).rstrip("/") == CODEX_BASE_URL.rstrip("/")


class TestNotSignedIn:
    """A request never starts a login; it says how to sign in."""

    async def test_a_missing_login_is_a_typed_error_and_is_not_retried(self):
        provider = CodexOAuthProvider(model="gpt-x")
        with pytest.raises(LLMNotConfiguredError, match="kt login codex") as error:
            await provider._ensure_valid_token()
        assert "Not signed in" in str(error.value)
        assert classify_openai_error(error.value) is ErrorClass.USER_ERROR
        with pytest.raises(LLMNotConfiguredError):
            provider.check_credentials()

    async def test_an_expired_login_that_cannot_be_renewed_says_so(self, monkeypatch):
        old = CodexTokens(
            access_token="old", refresh_token="r", expires_at=time.time() - 60
        )

        async def refused(_tokens):
            raise RuntimeError("refresh refused")

        monkeypatch.setattr(
            cp.CodexTokens, "load", classmethod(lambda cls, path=None: old)
        )
        monkeypatch.setattr(cp, "refresh_tokens", refused)
        with pytest.raises(LLMNotConfiguredError, match="expired.*refresh refused"):
            await CodexOAuthProvider(model="gpt-x").ensure_authenticated()

    def test_an_api_key_needs_no_login(self):
        CodexOAuthProvider(model="gpt-x", api_key="sk-custom").check_credentials()


class TestTokenReload:
    async def test_expired_token_reloads_newer_disk_login(self, monkeypatch):
        stale = CodexTokens(
            access_token="stale", refresh_token="", expires_at=time.time() - 60
        )
        fresh = CodexTokens(
            access_token="fresh", refresh_token="rotated", expires_at=time.time() + 3600
        )
        p = CodexOAuthProvider(model="gpt-x")
        p._tokens = stale
        rebuilds: list[bool] = []
        p._rebuild_client = lambda: rebuilds.append(True)

        async def _boom(*args, **kwargs):
            raise AssertionError(
                "refresh_tokens must not run when disk has a fresh login"
            )

        monkeypatch.setattr(
            cp.CodexTokens, "load", classmethod(lambda cls, path=None: fresh)
        )
        monkeypatch.setattr(cp, "refresh_tokens", _boom)

        await p._ensure_valid_token()

        assert p._tokens is fresh
        assert rebuilds == [True]

    async def test_refresh_failure_recovers_from_newer_disk_login(self, monkeypatch):
        stale = CodexTokens(
            access_token="stale", refresh_token="old", expires_at=time.time() - 60
        )
        fresh = CodexTokens(
            access_token="fresh", refresh_token="new", expires_at=time.time() + 3600
        )
        p = CodexOAuthProvider(model="gpt-x")
        p._tokens = stale
        p._rebuild_client = lambda: None
        loads = iter([stale, fresh])
        refresh_calls: list[CodexTokens] = []

        def _load(cls, path=None):
            return next(loads)

        async def _refresh(tokens):
            refresh_calls.append(tokens)
            raise RuntimeError("invalid_grant")

        monkeypatch.setattr(cp.CodexTokens, "load", classmethod(_load))
        monkeypatch.setattr(cp, "refresh_tokens", _refresh)

        await p._ensure_valid_token()

        assert p._tokens is fresh
        assert refresh_calls == [stale]

    async def test_refresh_failure_without_new_login_propagates(self, monkeypatch):
        stale = CodexTokens(
            access_token="stale", refresh_token="", expires_at=time.time() - 60
        )
        p = CodexOAuthProvider(model="gpt-x")
        p._tokens = stale
        p._rebuild_client = lambda: None

        async def _refresh(tokens):
            raise RuntimeError("No refresh token available - please re-authenticate")

        monkeypatch.setattr(
            cp.CodexTokens, "load", classmethod(lambda cls, path=None: stale)
        )
        monkeypatch.setattr(cp, "refresh_tokens", _refresh)

        with pytest.raises(LLMNotConfiguredError, match="No refresh token available"):
            await p._ensure_valid_token()

    async def test_refresh_success_rebuilds_client(self, monkeypatch):
        stale = CodexTokens(
            access_token="stale", refresh_token="old", expires_at=time.time() - 60
        )
        fresh = CodexTokens(
            access_token="fresh", refresh_token="new", expires_at=time.time() + 3600
        )
        p = CodexOAuthProvider(model="gpt-x")
        p._tokens = stale
        rebuilds: list[bool] = []
        p._rebuild_client = lambda: rebuilds.append(True)

        async def _refresh(tokens):
            return fresh

        monkeypatch.setattr(
            cp.CodexTokens, "load", classmethod(lambda cls, path=None: stale)
        )
        monkeypatch.setattr(cp, "refresh_tokens", _refresh)

        await p._ensure_valid_token()

        assert p._tokens is fresh
        assert rebuilds == [True]

    async def test_concurrent_refresh_runs_once(self, monkeypatch):
        stale = CodexTokens(
            access_token="stale", refresh_token="old", expires_at=time.time() - 60
        )
        fresh = CodexTokens(
            access_token="fresh", refresh_token="new", expires_at=time.time() + 3600
        )
        p = CodexOAuthProvider(model="gpt-x")
        p._tokens = stale
        p._rebuild_client = lambda: None
        refresh_calls = 0

        async def _refresh(tokens):
            nonlocal refresh_calls
            refresh_calls += 1
            await asyncio.sleep(0)
            return fresh

        monkeypatch.setattr(
            cp.CodexTokens, "load", classmethod(lambda cls, path=None: stale)
        )
        monkeypatch.setattr(cp, "refresh_tokens", _refresh)

        await asyncio.gather(p._ensure_valid_token(), p._ensure_valid_token())

        assert p._tokens is fresh
        assert refresh_calls == 1

    async def test_token_reload_resets_ws_session(self, monkeypatch):
        stale = CodexTokens(
            access_token="stale", refresh_token="", expires_at=time.time() - 60
        )
        fresh = CodexTokens(
            access_token="fresh", refresh_token="new", expires_at=time.time() + 3600
        )

        p = CodexOAuthProvider(model="gpt-x", websocket_mode=True)
        p._tokens = stale
        p._rebuild_client = lambda: None
        session = _FakeWSSession()
        p._ws_session = session

        monkeypatch.setattr(
            cp.CodexTokens, "load", classmethod(lambda cls, path=None: fresh)
        )

        await p._ensure_valid_token()

        assert session.closed is True
        assert p._ws_session is None


class _FakeResponses:
    def __init__(self):
        self.kwargs = None

    async def create(self, **kwargs):
        self.kwargs = kwargs

        async def _completed():
            yield SimpleNamespace(
                type="response.completed",
                response=SimpleNamespace(status="completed"),
            )

        return _completed()


class _FakeClient:
    def __init__(self):
        self.responses = _FakeResponses()


class _TokenExpiredError(Exception):
    def __init__(self):
        super().__init__("Error code: 401 - Provided authentication token is expired.")
        self.status_code = 401
        self.body = {
            "error": {
                "code": "token_expired",
                "message": "Provided authentication token is expired.",
            }
        }


async def _completed_stream():
    yield SimpleNamespace(
        type="response.completed",
        response=SimpleNamespace(status="completed"),
    )


class _ScriptedResponses:
    def __init__(self, outcomes):
        self._outcomes = list(outcomes)
        self.calls = 0

    async def create(self, **kwargs):
        self.calls += 1
        outcome = self._outcomes.pop(0)
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome()


class _ScriptedClient:
    def __init__(self, outcomes):
        self.responses = _ScriptedResponses(outcomes)


class _FakeWSSession:
    def __init__(self):
        self.closed = False

    def invalidate(self):
        pass

    async def close(self):
        self.closed = True


class TestUnauthorizedRecovery:
    async def _drive(self, provider):
        return [
            chunk
            async for chunk in provider._stream_chat(
                [{"role": "user", "content": "hi"}]
            )
        ]

    async def test_server_401_reloads_disk_login_and_retries(self, monkeypatch):
        stale = CodexTokens(
            access_token="stale", refresh_token="old", expires_at=time.time() + 3600
        )
        fresh = CodexTokens(
            access_token="fresh", refresh_token="new", expires_at=time.time() + 3600
        )
        p = CodexOAuthProvider(model="gpt-x")
        p._tokens = stale
        p._rebuild_client = lambda: None
        p._client = _ScriptedClient([_TokenExpiredError(), _completed_stream])
        session = _FakeWSSession()
        p._ws_session = session

        async def _boom(*args, **kwargs):
            raise AssertionError(
                "refresh_tokens must not run when disk has a fresh login"
            )

        monkeypatch.setattr(
            cp.CodexTokens, "load", classmethod(lambda cls, path=None: fresh)
        )
        monkeypatch.setattr(cp, "refresh_tokens", _boom)

        chunks = await self._drive(p)

        assert chunks == []
        assert p._tokens is fresh
        assert p._client.responses.calls == 2
        assert session.closed is True
        assert p._ws_session is None

    async def test_server_401_refreshes_cached_token_and_retries(self, monkeypatch):
        stale = CodexTokens(
            access_token="stale", refresh_token="old", expires_at=time.time() + 3600
        )
        fresh = CodexTokens(
            access_token="fresh", refresh_token="new", expires_at=time.time() + 3600
        )
        p = CodexOAuthProvider(model="gpt-x")
        p._tokens = stale
        p._rebuild_client = lambda: None
        p._client = _ScriptedClient([_TokenExpiredError(), _completed_stream])
        refresh_calls: list[CodexTokens] = []

        async def _refresh(tokens):
            refresh_calls.append(tokens)
            return fresh

        monkeypatch.setattr(
            cp.CodexTokens, "load", classmethod(lambda cls, path=None: stale)
        )
        monkeypatch.setattr(cp, "refresh_tokens", _refresh)

        chunks = await self._drive(p)

        assert chunks == []
        assert p._tokens is fresh
        assert refresh_calls == [stale]
        assert p._client.responses.calls == 2

    async def test_server_401_retries_credentials_once(self, monkeypatch):
        stale = CodexTokens(
            access_token="stale", refresh_token="old", expires_at=time.time() + 3600
        )
        fresh = CodexTokens(
            access_token="fresh", refresh_token="new", expires_at=time.time() + 3600
        )
        p = CodexOAuthProvider(model="gpt-x")
        p._tokens = stale
        p._rebuild_client = lambda: None
        p._client = _ScriptedClient([_TokenExpiredError(), _TokenExpiredError()])
        refresh_calls = 0

        async def _refresh(tokens):
            nonlocal refresh_calls
            refresh_calls += 1
            return fresh

        monkeypatch.setattr(
            cp.CodexTokens, "load", classmethod(lambda cls, path=None: stale)
        )
        monkeypatch.setattr(cp, "refresh_tokens", _refresh)

        with pytest.raises(_TokenExpiredError):
            await self._drive(p)

        assert p._client.responses.calls == 2
        assert refresh_calls == 1

    async def test_server_401_without_recoverable_credentials_reraises(
        self, monkeypatch
    ):
        stale = CodexTokens(
            access_token="stale", refresh_token="old", expires_at=time.time() + 3600
        )
        p = CodexOAuthProvider(model="gpt-x")
        p._tokens = stale
        p._rebuild_client = lambda: None
        p._client = _ScriptedClient([_TokenExpiredError()])
        refresh_calls: list[CodexTokens] = []

        async def _refresh(tokens):
            refresh_calls.append(tokens)
            raise RuntimeError("invalid_grant")

        monkeypatch.setattr(
            cp.CodexTokens, "load", classmethod(lambda cls, path=None: stale)
        )
        monkeypatch.setattr(cp, "refresh_tokens", _refresh)

        with pytest.raises(_TokenExpiredError):
            await self._drive(p)

        assert p._client.responses.calls == 1
        assert refresh_calls == [stale]

    async def test_server_401_after_output_does_not_retry(self, monkeypatch):
        stale = CodexTokens(
            access_token="stale", refresh_token="old", expires_at=time.time() + 3600
        )

        async def _chunk_then_401():
            yield _Ev(type="response.output_text.delta", delta="hello")
            raise _TokenExpiredError()

        p = CodexOAuthProvider(model="gpt-x")
        p._tokens = stale
        p._rebuild_client = lambda: None
        p._client = _ScriptedClient([_chunk_then_401])

        async def _boom(*args, **kwargs):
            raise AssertionError("recovery must not run after output was emitted")

        monkeypatch.setattr(
            cp.CodexTokens, "load", classmethod(lambda cls, path=None: stale)
        )
        monkeypatch.setattr(cp, "refresh_tokens", _boom)

        chunks: list[str] = []
        with pytest.raises(_TokenExpiredError):
            async for chunk in p._stream_chat([{"role": "user", "content": "hi"}]):
                chunks.append(chunk)

        assert chunks == ["hello"]
        assert p._client.responses.calls == 1


class TestSessionIdHeaderGating:
    """``session_id`` is a ChatGPT/Codex-internal routing header: it must
    be sent in OAuth mode and OMITTED in API-key mode (so a third-party
    OpenAI-compatible Responses endpoint doesn't reject the request)."""

    async def _drive(self, provider):
        async for _ in provider._raw_stream_chat([{"role": "user", "content": "hi"}]):
            pass

    async def test_api_key_mode_omits_session_id(self):
        p = CodexOAuthProvider(model="m", api_key="sk", base_url="https://h/v1")
        p._client = _FakeClient()
        await self._drive(p)
        assert "extra_headers" not in p._client.responses.kwargs

    async def test_oauth_mode_sends_session_id(self):
        p = CodexOAuthProvider(model="m")  # OAuth mode (no api_key)
        p._tokens = _FakeTokens()
        p._client = _FakeClient()
        await self._drive(p)
        kw = p._client.responses.kwargs
        assert "extra_headers" in kw
        assert "session_id" in kw["extra_headers"]


async def _http_turn(
    tools=None,
    usage=None,
    *,
    response_fields=None,
    messages=None,
    service_tier=None,
    model="m",
) -> tuple[dict, dict]:
    """Run one Codex HTTP turn through the real SDK; return (request body, usage)."""
    bodies = []

    def respond(request: httpx.Request) -> httpx.Response:
        bodies.append(json.loads(request.content))
        response = {"id": "r1", "output": [], **(response_fields or {})}
        if usage is not None:
            response["usage"] = usage
        completed = {"type": "response.completed", "response": response}
        sse = f"event: response.completed\ndata: {json.dumps(completed)}\n\n"
        return httpx.Response(
            200, headers={"content-type": "text/event-stream"}, content=sse
        )

    p = CodexOAuthProvider(
        model=model, api_key="sk", base_url="https://h/v1", service_tier=service_tier
    )
    await p.ensure_authenticated()
    p._client = p._client.with_options(
        http_client=httpx.AsyncClient(transport=httpx.MockTransport(respond))
    )
    try:
        turn = messages or [{"role": "user", "content": "hi"}]
        async for _ in p.chat(turn, tools=tools):
            pass
    finally:
        await p.close()
        assert len(bodies) == 1
    return bodies[0], p.last_usage


_BOOK_ROOM = ToolSchema(
    name="book_room",
    description="Book a hotel room.",
    parameters={
        "type": "object",
        "properties": {
            "city": {"type": "string"},
            "nights": {"type": "integer", "description": "Optional; default 1"},
        },
        "required": ["city"],
    },
)


class TestHttpToolsField:
    """The HTTP request body carries ``tools`` only when there are tools."""

    async def test_toolless_request_omits_tools_field(self):
        body, _ = await _http_turn()
        assert "tools" not in body
        assert body["input"]

    async def test_request_with_tools_sends_tools_array(self):
        body, _ = await _http_turn(
            tools=[ToolSchema(name="lookup", description="Find a thing.")]
        )
        assert [t["name"] for t in body["tools"]] == ["lookup"]
        assert body["tools"][0]["type"] == "function"

    async def test_function_tools_are_sent_non_strict(self):
        body, _ = await _http_turn(tools=[_BOOK_ROOM])
        assert body["tools"] == [
            {
                "type": "function",
                "name": "book_room",
                "description": "Book a hotel room.",
                "parameters": _BOOK_ROOM.parameters,
                "strict": False,
            }
        ]


class TestHttpInstructions:
    """Every non-blank system message reaches ``instructions``, in order."""

    async def test_multiple_system_messages_are_joined(self):
        body, _ = await _http_turn(
            messages=[
                {"role": "system", "content": "PRIMARY"},
                {"role": "system", "content": "SECONDARY"},
                {"role": "user", "content": "hi"},
                {"role": "system", "content": [{"type": "text", "text": "LATE"}]},
                {"role": "system", "content": "  "},
                {"role": "system", "content": None},
            ]
        )
        assert body["instructions"] == "PRIMARY\n\nSECONDARY\n\nLATE"
        assert [i["role"] for i in body["input"]] == ["user"]

    async def test_a_model_that_caches_no_instructions_has_them_in_the_input(self):
        """With an API key the prompt would cost the full price every time."""
        messages = [
            {"role": "system", "content": "PRIMARY"},
            {"role": "user", "content": "hi"},
        ]
        body, _ = await _http_turn(messages=messages, model="gpt-6.2-sol")
        assert "instructions" not in body
        assert [i["role"] for i in body["input"]] == ["developer", "user"]
        assert "PRIMARY" in str(body["input"][0])


class TestHttpTerminalStatus:
    """The terminal event confirms completion unless its status contradicts it."""

    @pytest.mark.parametrize("status", [None, "completed"])
    async def test_optional_status_accepts_completion(self, status):
        await _http_turn(response_fields={"status": status})

    @pytest.mark.parametrize(
        "status,code",
        [
            ("failed", "response_failed"),
            ("incomplete", "response_incomplete"),
            ("cancelled", "response_unconfirmed"),
            ("queued", "response_unconfirmed"),
            ("in_progress", "response_unconfirmed"),
            ("unexpected", "response_unconfirmed"),
        ],
    )
    async def test_conflicting_status_is_not_success(self, status, code):
        with pytest.raises(cp.ResponseStreamError) as caught:
            await _http_turn(response_fields={"status": status})
        assert caught.value.code == code
        assert caught.value.response_outcome["retry_safety"] == "no_retry"


class TestHttpUsage:
    """``response.completed`` usage becomes the provider's token-usage dict."""

    async def test_reasoning_tokens_are_copied_from_output_details(self):
        _, usage = await _http_turn(
            usage={
                "input_tokens": 95,
                "input_tokens_details": {"cached_tokens": 64},
                "output_tokens": 40,
                "output_tokens_details": {"reasoning_tokens": 21},
                "total_tokens": 135,
            }
        )
        assert usage == {
            "prompt_tokens": 95,
            "completion_tokens": 40,
            "total_tokens": 135,
            "cached_tokens": 64,
            "reasoning_tokens": 21,
        }

    async def test_reported_zero_reasoning_tokens_is_kept(self):
        _, usage = await _http_turn(
            usage={
                "input_tokens": 5,
                "input_tokens_details": {"cached_tokens": 0},
                "output_tokens": 2,
                "output_tokens_details": {"reasoning_tokens": 0},
                "total_tokens": 7,
            }
        )
        assert usage["reasoning_tokens"] == 0

    async def test_reasoning_tokens_absent_when_not_reported(self):
        _, usage = await _http_turn(
            usage={"input_tokens": 5, "output_tokens": 2, "total_tokens": 7}
        )
        assert usage == {
            "prompt_tokens": 5,
            "completion_tokens": 2,
            "total_tokens": 7,
            "cached_tokens": 0,
        }


class TestReasoningReplay:
    @pytest.mark.parametrize("log_level", [10, 20])
    @pytest.mark.parametrize("websocket", [False, True])
    async def test_image_limit_preserves_history_on_both_transports(
        self, websocket, monkeypatch, caplog, log_level
    ):
        p = CodexOAuthProvider(model="m", websocket_mode=websocket)
        p._tokens = _FakeTokens()
        p._client = _FakeWSClient() if websocket else _FakeClient()
        if websocket:
            p._client.responses.connection.scripts = [[_ws_completed()]]
        parts = [
            {
                "type": "image_url",
                "image_url": (
                    "data:image/png;base64," + "A" * (2 * 1024 * 1024)
                    if i == 50
                    else f"https://example.invalid/{i}.png"
                ),
            }
            for i in range(51)
        ]
        messages = [{"role": "user", "content": parts}]
        original = deepcopy(messages)
        serialized = []
        dumps = json.dumps

        def record(value, *args, **kwargs):
            serialized.append(value)
            return dumps(value, *args, **kwargs)

        monkeypatch.setattr(json, "dumps", record)
        with caplog.at_level(log_level, logger=cp.logger.name):
            _ = [chunk async for chunk in p._raw_stream_chat(messages)]
        request = (
            p._client.responses.connection.sent[-1]
            if websocket
            else p._client.responses.kwargs
        )
        images = [
            part["image_url"]
            for part in request["input"][0]["content"]
            if part["type"] == "input_image"
        ]
        assert images == [part["image_url"] for part in parts[1:]]
        assert messages == original
        assert not any(value == request["input"] for value in serialized)

    @pytest.mark.parametrize(
        "model, replay, expected",
        [
            ("slurm/ds", True, True),
            ("kimi-k2", True, True),
            ("glm-5", True, True),
            ("deepseek-flash", False, False),
        ],
    )
    @pytest.mark.parametrize("websocket", [False, True])
    async def test_explicit_replay_capability_is_applied_and_not_sent(
        self, model, replay, expected, websocket
    ):
        p = CodexOAuthProvider(
            model=model,
            api_key="sk",
            extra_body={"responses_reasoning_replay": replay},
            websocket_mode=websocket,
        )
        p._client = _FakeWSClient() if websocket else _FakeClient()
        if websocket:
            p._client.responses.connection.scripts = [[_ws_completed()]]
        messages = [{"role": "assistant", "content": "", "reasoning_content": "Think"}]
        _ = [chunk async for chunk in p._raw_stream_chat(messages)]
        body = (
            p._client.responses.connection.sent[-1]
            if websocket
            else p._client.responses.kwargs
        )
        assert bool(body["input"]) is expected
        if expected:
            assert body["input"][0]["content"] == [
                {"type": "reasoning_text", "text": "Think"}
            ]
        assert "responses_reasoning_replay" not in body
        assert "responses_reasoning_replay" not in body.get("extra_body", {})

    @pytest.mark.parametrize(
        "model", ["gpt-6-astra", "deepseek-flash", "deepseek/deepseek-flash"]
    )
    async def test_reasoning_replay_follows_target_model(self, model):
        p = CodexOAuthProvider(model=model, api_key="sk", base_url="https://h/v1")
        p._client = _FakeClient()
        messages = [
            {
                "role": "assistant",
                "content": "Done",
                "reasoning_content": "Inspect files",
            }
        ]
        async for _ in p._raw_stream_chat(messages):
            pass
        items = p._client.responses.kwargs["input"]
        expected = [
            {"role": "assistant", "content": [{"type": "output_text", "text": "Done"}]}
        ]
        if model.startswith("deepseek"):
            expected.insert(
                0,
                {
                    "type": "reasoning",
                    "summary": [],
                    "content": [{"type": "reasoning_text", "text": "Inspect files"}],
                },
            )
        assert items == expected
        assert messages[0]["reasoning_content"] == "Inspect files"


class _Ev:
    def __init__(self, **kwargs):
        self.__dict__.update(kwargs)


class TestHTTPResponseOutcomes:
    def _provider(self, create):
        provider = CodexOAuthProvider(
            model="test", api_key="test", base_url="https://test.invalid/v1"
        )
        provider._client = SimpleNamespace(responses=SimpleNamespace(create=create))
        return provider

    @pytest.mark.parametrize(
        "terminal,code",
        [
            ("eof", "response_unconfirmed"),
            ("done", "response_unconfirmed"),
            ("response.failed", "response_failed"),
            ("response.incomplete", "response_incomplete"),
        ],
    )
    @pytest.mark.parametrize("text", ["", "partial answer"])
    async def test_wire_failure_preserves_text_without_resubmission(
        self, terminal, code, text
    ):
        def sse(event):
            return f"event: {event['type']}\ndata: {json.dumps(event)}\n\n"

        payload = (
            sse({"type": "response.output_text.delta", "delta": text}) if text else ""
        )
        if terminal == "done":
            payload += "data: [DONE]\n\n"
        elif terminal != "eof":
            payload += sse(
                {
                    "type": terminal,
                    "response": {
                        "id": "r1",
                        "output": [],
                        "status": terminal.split(".")[1],
                    },
                }
            )
        submissions = []

        def respond(request):
            submissions.append(request.method)
            return httpx.Response(
                200, headers={"content-type": "text/event-stream"}, content=payload
            )

        provider = CodexOAuthProvider(model="m", api_key="sk", base_url="https://h/v1")
        await provider.ensure_authenticated()
        provider._client = provider._client.with_options(
            http_client=httpx.AsyncClient(transport=httpx.MockTransport(respond))
        )
        chunks = []
        try:
            with pytest.raises(cp.ResponseStreamError) as caught:
                async for chunk in provider.chat([{"role": "user", "content": "hi"}]):
                    chunks.append(chunk)
            assert caught.value.code == code
            assert caught.value.response_outcome["retry_safety"] == "no_retry"
            assert "".join(chunks) == text
            assert submissions == ["POST"]
            assert provider.last_usage == {}
        finally:
            await provider.close()

    @pytest.mark.parametrize("shape", ["response.failed", "error"])
    @pytest.mark.parametrize(
        ("before", "code", "recovers"),
        [
            ("response.created", "context_length_exceeded", True),
            ("response.reasoning_text.delta", "context_length_exceeded", False),
            ("response.created", "server_error", False),
        ],
    )
    async def test_overflow_before_output_reaches_context_recovery(
        self, shape, before, code, recovers
    ):
        error = {"code": code, "message": "refused"}
        failure = (
            _Ev(type=shape, **error)
            if shape == "error"
            else _Ev(type=shape, response=_Ev(status="failed", error=_Ev(**error)))
        )
        sent = []

        async def create(**kwargs):
            sent.append(str(kwargs["input"]))
            events = (
                [_Ev(type=before, delta="d"), failure]
                if len(sent) == 1
                else [
                    _Ev(type="response.output_text.delta", delta="ok"),
                    _Ev(type="response.completed", response=_Ev(status="completed")),
                ]
            )

            async def stream():
                for event in events:
                    yield event

            return stream()

        provider = self._provider(create)

        async def rescue():
            return [{"role": "user", "content": "short"}]

        provider._overflow_rescue = rescue
        history = [{"role": "user", "content": text} for text in ("old", "short")]
        if recovers:
            assert [chunk async for chunk in provider.chat(history)] == ["ok"]
            assert len(sent) == 2 and "old" not in sent[1]
            return
        with pytest.raises(cp.ResponseStreamError) as caught:
            _ = [chunk async for chunk in provider.chat(history)]
        assert caught.value.code == "response_failed"
        assert len(sent) == 1

    async def test_completed_without_usage_clears_previous_usage(self):
        streams = [
            [
                _Ev(
                    type="response.completed",
                    response=_Ev(
                        status="completed",
                        usage=_Ev(
                            input_tokens=10,
                            output_tokens=2,
                            total_tokens=12,
                            input_tokens_details=None,
                        ),
                    ),
                )
            ],
            [_Ev(type="response.completed", response=_Ev(status="completed"))],
        ]

        async def create(**kwargs):
            events = streams.pop(0)

            async def stream():
                for event in events:
                    yield event

            return stream()

        provider = self._provider(create)
        [chunk async for chunk in provider.chat([{"role": "user", "content": "hi"}])]
        assert provider.last_usage["total_tokens"] == 12
        [chunk async for chunk in provider.chat([{"role": "user", "content": "hi"}])]
        assert provider.last_usage == {}

    @pytest.mark.parametrize(
        "terminal,close_error,expected",
        [
            ("completed", None, None),
            ("eof", None, "response_unconfirmed"),
            ("failed", OSError, "response_failed"),
            ("incomplete", OSError, "response_incomplete"),
            ("eof", OSError, "response_unconfirmed"),
            ("completed", OSError, None),
            ("completed", asyncio.CancelledError, None),
            ("cancelled", OSError, "cancelled"),
            ("transport", OSError, "response_unconfirmed"),
            ("timeout", None, "response_unconfirmed"),
        ],
    )
    async def test_stream_cleanup_preserves_primary_outcome(
        self, terminal, close_error, expected, caplog
    ):
        terminals = {
            "completed": _Ev(
                type="response.completed", response=_Ev(status="completed")
            ),
            "failed": _Ev(type="response.failed"),
            "incomplete": _Ev(type="response.incomplete"),
            "eof": None,
            "cancelled": asyncio.CancelledError(),
            "transport": httpx.ReadError("read failed"),
            "timeout": TimeoutError("read timed out"),
        }

        class _ProbeStream:
            def __init__(self):
                self.events = iter(
                    [
                        _Ev(type="response.output_text.delta", delta="partial"),
                        terminals[terminal],
                    ]
                )
                self.closed = 0

            def __aiter__(self):
                return self

            async def __anext__(self):
                event = next(self.events, None)
                if isinstance(event, BaseException):
                    raise event
                if event is None:
                    raise StopAsyncIteration
                return event

            async def aclose(self):
                self.closed += 1
                if close_error is not None:
                    raise close_error("close failed")

        stream = _ProbeStream()
        calls = 0

        async def create(**kwargs):
            nonlocal calls
            calls += 1
            return stream

        provider = self._provider(create)
        chunks = []

        async def collect():
            async for chunk in provider.chat([{"role": "user", "content": "hi"}]):
                chunks.append(chunk)

        if expected == "cancelled":
            with pytest.raises(asyncio.CancelledError):
                await collect()
        elif expected is not None:
            with pytest.raises(cp.ResponseStreamError) as caught:
                await collect()
            assert caught.value.code == expected
            if terminal in {"transport", "timeout"}:
                assert caught.value.__cause__ is terminals[terminal]
        else:
            await collect()
        assert chunks == ["partial"]
        assert calls == stream.closed == 1
        if close_error is not None:
            assert "Codex response stream cleanup failed" in caplog.text


class TestReasoningCapture:
    """Codex must retain Responses reasoning text for snapshot persistence."""

    def _provider(self) -> CodexOAuthProvider:
        return CodexOAuthProvider(model="m", api_key="sk", base_url="https://h/v1")

    def test_reasoning_delta_events_are_packed(self):
        p = self._provider()
        p._process_stream_event(
            _Ev(type="response.reasoning_text.delta", delta="think "), []
        )
        p._process_stream_event(
            _Ev(type="response.reasoning_text.delta", delta="hard"), []
        )
        p._process_stream_event(
            _Ev(type="response.reasoning_summary_text.delta", delta="summary"), []
        )
        assert p._reasoning.fields() == {
            "reasoning_content": "think hard",
            "reasoning_summary": "summary",
            "_kt_assistant_segments": [
                {"type": "reasoning", "source": "responses_text", "text": "think hard"},
                {"type": "reasoning", "source": "responses_summary", "text": "summary"},
            ],
        }

    def test_reasoning_done_event_replaces_accumulator(self):
        p = self._provider()
        p._process_stream_event(
            _Ev(type="response.reasoning_text.delta", delta="partial"), []
        )
        p._process_stream_event(
            _Ev(type="response.reasoning_text.done", text="complete"), []
        )
        assert p._reasoning.fields()["reasoning_content"] == "complete"

    def test_segments_preserve_reasoning_text_tool_order(self):
        p = self._provider()
        collected = []
        p._process_stream_event(
            _Ev(type="response.reasoning_text.delta", delta="think 1"), collected
        )
        p._process_stream_event(
            _Ev(type="response.output_text.delta", delta="answer 1"), collected
        )
        p._process_stream_event(
            _Ev(
                type="response.output_item.done",
                item=_Ev(
                    type="function_call", call_id="call_1", name="t", arguments="{}"
                ),
            ),
            collected,
        )
        p._process_stream_event(
            _Ev(type="response.reasoning_text.delta", delta="think 2"), collected
        )

        assert p._reasoning.fields()["_kt_assistant_segments"] == [
            {"type": "reasoning", "source": "responses_text", "text": "think 1"},
            {"type": "text", "text": "answer 1"},
            {"type": "tool_call_ref", "call_id": "call_1"},
            {"type": "reasoning", "source": "responses_text", "text": "think 2"},
        ]

    def test_reasoning_output_item_is_captured(self):
        p = self._provider()
        item = _Ev(
            type="reasoning",
            summary=[{"type": "summary_text", "text": "brief"}],
            content=[{"type": "text", "text": "private"}],
        )
        p._process_stream_event(_Ev(type="response.output_item.done", item=item), [])
        assert p._reasoning.fields() == {
            "reasoning_content": "private",
            "reasoning_summary": "brief",
            "_kt_assistant_segments": [
                {"type": "reasoning", "source": "responses_summary", "text": "brief"},
                {"type": "reasoning", "source": "responses_text", "text": "private"},
            ],
        }


class _FakeWSConnection:
    def __init__(self):
        self.sent = []
        self.scripts = []
        self.closed = False

    async def send(self, event):
        self.sent.append(event)

    def __aiter__(self):
        events = self.scripts.pop(0) if self.scripts else []

        async def gen():
            for e in events:
                if isinstance(e, BaseException):
                    raise e
                yield e

        return gen()

    async def close(self):
        self.closed = True


class _FakeWSManager:
    def __init__(self, connection):
        self.connection = connection

    async def enter(self):
        return self.connection


class _FakeWSResponses:
    """responses namespace exposing both connect() and create()."""

    def __init__(self):
        self.connection = _FakeWSConnection()
        self.connect_kwargs = None
        self.connect_exc: Exception | None = None
        self.connect_calls = 0
        self.kwargs = None

    def connect(self, **kwargs):
        self.connect_calls += 1
        if self.connect_exc is not None:
            raise self.connect_exc
        self.connect_kwargs = kwargs
        return _FakeWSManager(self.connection)

    async def create(self, **kwargs):
        self.kwargs = kwargs

        async def _completed():
            yield _Ev(type="response.completed", response=_Ev(status="completed"))

        return _completed()


class _FakeWSClient:
    def __init__(self):
        self.responses = _FakeWSResponses()

    def with_options(self, **kwargs):
        assert kwargs == {"max_retries": 0}
        return self


def _ws_completed(resp_id="r1", usage=None):
    usage = usage or _Ev(
        input_tokens=10,
        output_tokens=5,
        total_tokens=15,
        input_tokens_details=_Ev(cached_tokens=3),
    )
    return _Ev(
        type="response.completed",
        response=_Ev(id=resp_id, output=[], usage=usage),
    )


class _PayloadTooLarge(Exception):
    status_code = 413

    def __init__(self):
        super().__init__("Error code: 413 - Payload Too Large")


def _noise_image(seed):
    pixels = random.Random(seed).randbytes(700 * 700 * 3)
    stream = io.BytesIO()
    Image.frombytes("RGB", (700, 700), pixels).save(stream, "PNG")
    data = base64.b64encode(stream.getvalue()).decode()
    return {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{data}"}}


class TestWebsocketMode:
    """websocket_mode drives turns over responses.connect with HTTP fallback."""

    async def test_receives_event_larger_than_one_mib_with_real_sdk(self):
        text = "x" * (1024 * 1024 + 1)
        submissions = []

        async def respond(socket):
            submissions.append(json.loads(await socket.recv()))
            await socket.send(
                json.dumps({"type": "response.output_text.delta", "delta": text})
            )
            await socket.send(
                json.dumps(
                    {
                        "type": "response.completed",
                        "response": {"id": "large-response", "output": []},
                    }
                )
            )
            await socket.wait_closed()

        async with serve(respond, "127.0.0.1", 0) as server:
            port = server.sockets[0].getsockname()[1]
            provider = CodexOAuthProvider(
                api_key="test",
                model="test",
                base_url=f"http://127.0.0.1:{port}/v1",
                websocket_mode=True,
            )
            try:
                await provider.ensure_authenticated()
                if not hasattr(provider._client.responses, "connect"):
                    pytest.skip(
                        "Installed OpenAI SDK has no Responses WebSocket support"
                    )
                chunks = [
                    chunk
                    async for chunk in provider.chat(
                        [{"role": "user", "content": "hi"}]
                    )
                ]
                assert chunks == [text]
                assert len(submissions) == 1
                assert submissions[0]["type"] == "response.create"
            finally:
                await provider.close()

    def _provider(self, extra_body=None) -> CodexOAuthProvider:
        p = CodexOAuthProvider(
            model="m",
            api_key="sk",
            base_url="https://h/v1",
            reasoning_effort="low",
            extra_body=extra_body or {"websocket_mode": True},
        )
        p._client = _FakeWSClient()
        return p

    async def _drive(self, provider):
        chunks = []
        async for chunk in provider._raw_stream_chat(
            [
                {"role": "system", "content": "SYS"},
                {"role": "user", "content": "hi"},
            ]
        ):
            chunks.append(chunk)
        return chunks

    @pytest.mark.parametrize("websocket", [True, False])
    async def test_a_call_is_reported_while_it_is_written(self, websocket):
        raw = json.dumps({"kind": "page", "content": "<p>" + "x" * 5000})
        item = _Ev(type="function_call", call_id="c", name="canvas", arguments="")
        events = [
            _Ev(type="response.output_item.added", output_index=1, item=item),
            *(
                _Ev(
                    type="response.function_call_arguments.delta",
                    output_index=1,
                    delta=raw[at : at + 1500],
                )
                for at in range(0, len(raw), 1500)
            ),
            _ws_completed(),
        ]
        p = self._provider({"websocket_mode": websocket})
        p._client.responses.connection.scripts = [events]

        async def create(**kwargs):
            async def stream():
                for event in events:
                    yield event

            return stream()

        if not websocket:
            p._client.responses.create = create
        seen = []

        async def record(report):
            seen.append(report)

        with observe_tool_call_progress(record, lambda name: name == "canvas"):
            await self._drive(p)
        assert [one["name"] for one in seen] == ["canvas"] * len(seen)
        assert len(seen) >= 2
        assert all(raw.startswith(one["arguments"]) for one in seen)
        assert seen[-1]["chars"] >= 3000

    async def test_ws_turn_streams_and_collects_state(self):
        p = self._provider()
        p._client.responses.connection.scripts = [
            [
                _Ev(type="response.output_text.delta", delta="hello"),
                _Ev(
                    type="response.output_item.done",
                    item=_Ev(
                        type="function_call", call_id="c9", name="t", arguments="{}"
                    ),
                ),
                _ws_completed(),
            ]
        ]

        chunks = await self._drive(p)

        assert chunks == ["hello"]
        assert [tc.name for tc in p.last_tool_calls] == ["t"]
        assert p._last_usage["prompt_tokens"] == 10
        assert p._last_usage["cached_tokens"] == 3
        assert "reasoning_tokens" not in p._last_usage
        # The HTTP path must not have run.
        assert p._client.responses.kwargs is None
        sent = p._client.responses.connection.sent[0]
        assert sent["model"] == "m"
        assert sent["instructions"] == "SYS"
        assert sent["store"] is False
        assert sent["reasoning"] == {"effort": "low"}
        assert "websocket_mode" not in sent

    async def test_extra_body_reasoning_merges_into_ws_event(self):
        p = self._provider(
            extra_body={"websocket_mode": True, "reasoning": {"mode": "pro"}}
        )
        p._client.responses.connection.scripts = [[_ws_completed()]]

        await self._drive(p)

        sent = p._client.responses.connection.sent[0]
        assert sent["reasoning"] == {"effort": "low", "mode": "pro"}

    async def test_connect_failure_falls_back_to_http(self):
        p = self._provider()
        p._client.responses.connect_exc = ConnectionError("no ws upgrade")

        await self._drive(p)

        kw = p._client.responses.kwargs
        assert kw is not None
        assert kw["model"] == "m"

    async def test_ws_usage_carries_reasoning_tokens(self):
        p = self._provider()
        usage = ResponseUsage.model_validate(
            {
                "input_tokens": 95,
                "input_tokens_details": {"cached_tokens": 64, "cache_write_tokens": 0},
                "output_tokens": 40,
                "output_tokens_details": {"reasoning_tokens": 21},
                "total_tokens": 135,
            }
        )
        p._client.responses.connection.scripts = [[_ws_completed(usage=usage)]]

        await self._drive(p)

        assert p._last_usage == {
            "prompt_tokens": 95,
            "completion_tokens": 40,
            "total_tokens": 135,
            "cached_tokens": 64,
            "reasoning_tokens": 21,
        }

    async def test_ws_function_tools_are_sent_non_strict(self):
        p = self._provider()
        p._client.responses.connection.scripts = [[_ws_completed()]]

        async for _ in p._raw_stream_chat(
            [{"role": "user", "content": "hi"}], tools=[_BOOK_ROOM]
        ):
            pass

        sent = p._client.responses.connection.sent[0]
        assert sent["tools"] == [
            {
                "type": "function",
                "name": "book_room",
                "description": "Book a hotel room.",
                "parameters": _BOOK_ROOM.parameters,
                "strict": False,
            }
        ]

    async def test_connect_kwargs_match_the_installed_sdk_signature(self):
        p = self._provider()
        p._client.responses.connection.scripts = [[_ws_completed()]]

        await self._drive(p)

        kwargs = p._client.responses.connect_kwargs
        assert kwargs["max_retries"] == 0
        inspect.signature(AsyncResponses.connect).bind(None, **kwargs)

    async def test_sdk_signature_mismatch_warns_once_and_moves_to_http(self, caplog):
        p = self._provider()
        p._client.responses.connect_exc = TypeError(
            "AsyncResponses.connect() got an unexpected keyword argument 'max_retries'"
        )

        await self._drive(p)
        await self._drive(p)

        assert p._client.responses.kwargs is not None
        assert p._ws_session.disabled
        mismatch = [
            r
            for r in caplog.records
            if r.levelname == "WARNING" and "openai>=2.32.0" in r.getMessage()
        ]
        assert len(mismatch) == 1
        assert p._client.responses.connect_calls == 1

    @pytest.mark.parametrize("started", [False, True])
    async def test_uncertain_replay_is_bounded_before_or_after_metadata(self, started):
        p = self._provider()
        connection = p._client.responses.connection
        events = [_Ev(type="response.created")] if started else []
        connection.scripts = [[*events, TimeoutError("upstream timeout")]]
        with pytest.raises(ResponsesWSError):
            async for _ in p.chat([{"role": "user", "content": "hi"}]):
                pass
        assert len(connection.sent) == 2
        assert p._client.responses.kwargs is None
        assert connection.closed

    async def test_cancelled_provider_turn_closes_without_http_fallback(self):
        p = self._provider()
        connection = p._client.responses.connection
        connection.scripts = [[asyncio.CancelledError()]]
        with pytest.raises(asyncio.CancelledError):
            async for _ in p.chat([{"role": "user", "content": "hi"}]):
                pass
        assert connection.closed
        assert len(connection.sent) == 1
        assert p._client.responses.kwargs is None

    async def test_closing_public_stream_closes_inflight_socket(self):
        p = self._provider()
        connection = p._client.responses.connection
        connection.scripts = [[_Ev(type="response.output_text.delta", delta="partial")]]
        stream = p.chat([{"role": "user", "content": "hi"}])
        assert await anext(stream) == "partial"
        session = p._ws_session
        await stream.aclose()
        assert connection.closed
        assert not session.busy
        assert len(connection.sent) == 1
        assert p._client.responses.kwargs is None

    @pytest.mark.parametrize(
        "edit", [None, "text", "reasoning", "tool", "missing", "model"]
    )
    async def test_continuation_requires_exact_assistant_echo(self, edit):
        p = self._provider()
        p.model = "deepseek-v4.1"
        connection = p._client.responses.connection
        connection.scripts = [
            [
                _Ev(type="response.reasoning_text.delta", delta="plan"),
                _Ev(type="response.output_text.delta", delta="answer"),
                _Ev(
                    type="response.output_item.done",
                    item=_Ev(
                        type="function_call",
                        call_id="c1",
                        name="lookup",
                        arguments="{}",
                    ),
                ),
                _ws_completed("r1"),
            ],
            [_ws_completed("r2")],
        ]
        messages = [{"role": "user", "content": "hi"}]
        async for _ in p._raw_stream_chat(messages):
            if edit == "model":
                p.model = "gpt-x"
        assistant = {
            "role": "assistant",
            "content": "answer",
            "reasoning_content": "plan",
            "tool_calls": [
                {
                    "id": "c1",
                    "type": "function",
                    "function": {"name": "lookup", "arguments": "{}"},
                }
            ],
        }
        if edit == "text":
            assistant["content"] = "edited"
        elif edit == "reasoning":
            assistant["reasoning_content"] = "edited"
        elif edit == "tool":
            assistant["tool_calls"][0]["function"]["arguments"] = '{"changed":true}'
        suffix = [
            {"role": "tool", "tool_call_id": "c1", "content": "result"},
            {"role": "user", "content": "next"},
        ]
        history = messages + ([] if edit == "missing" else [assistant]) + suffix
        async for _ in p._raw_stream_chat(history):
            pass
        sent = connection.sent[1]
        if edit is None:
            assert sent["previous_response_id"] == "r1"
            assert sent["input"] == cp.to_responses_input(suffix, model=p.model)
        else:
            assert "previous_response_id" not in sent
            assert sent["input"] == cp.fix_tool_call_pairing(
                cp.to_responses_input(history, model=p.model)
            )

    async def test_extra_body_reasoning_merges_on_http_path(self):
        p = CodexOAuthProvider(
            model="m",
            api_key="sk",
            base_url="https://h/v1",
            reasoning_effort="low",
            extra_body={
                "reasoning": {"mode": "pro"},
                "websocket_connection_options": {"ping_timeout": None},
            },
        )
        p._client = _FakeClient()
        async for _ in p._raw_stream_chat([{"role": "user", "content": "hi"}]):
            pass

        kw = p._client.responses.kwargs
        assert kw["reasoning"] == {"effort": "low", "mode": "pro"}
        assert "websocket_connection_options" not in kw.get("extra_body", {})

    def test_with_model_propagates_ws_mode_with_fresh_session(self):
        p = self._provider()
        p._ws_session = object()
        clone = p.with_model("m2")
        assert clone._websocket_mode is True
        assert clone.extra_body == p.extra_body
        assert clone._ws_session is None

    async def test_1009_sends_the_turn_over_http_and_keeps_it_there_while_too_big(
        self,
    ):
        p = self._provider()
        responses = p._client.responses
        connection = responses.connection
        connection.scripts = [
            [ConnectionClosedError(Close(1009, "message too big"), None)]
        ]
        big = [{"role": "user", "content": "x" * 5000}]
        assert [c async for c in p.chat(big)] == []
        assert len(connection.sent) == 1
        assert responses.kwargs is not None
        ceiling = p._ws_session.max_message_bytes
        assert ceiling is not None and ceiling < 6000
        # The same oversized history goes straight to HTTP; nothing is resent on WS.
        responses.kwargs = None
        assert [c async for c in p.chat(big)] == []
        assert len(connection.sent) == 1 and responses.kwargs is not None
        assert not p._ws_session.disabled
        # Once the conversation fits again (e.g. after compaction) WS resumes.
        responses.kwargs = None
        connection.scripts = [[_ws_completed("r9")]]
        await self._drive(p)
        assert responses.kwargs is None and len(responses.connection.sent) == 2

    async def test_1009_then_http_413_refits_images_under_a_learned_ceiling(self):
        p = self._provider()
        responses = p._client.responses
        connection = responses.connection
        connection.scripts = [
            [ConnectionClosedError(Close(1009, "message too big"), None)],
            [_Ev(type="response.output_text.delta", delta="ok"), _ws_completed()],
        ]
        limit = 1_200_000
        http_sizes = []
        create = responses.create

        async def guarded_create(**kwargs):
            size = len(json.dumps(kwargs["input"]).encode())
            http_sizes.append(size)
            if size > limit:
                raise _PayloadTooLarge()
            return await create(**kwargs)

        responses.create = guarded_create
        repairs = []
        p.on_context_repair(repairs.append)
        messages = [{"role": "user", "content": [_noise_image(s) for s in range(3)]}]
        assert [c async for c in p.chat(messages)] == ["ok"]
        # WS refused the frame, HTTP refused the body; the refit fits both.
        assert http_sizes and http_sizes[0] > limit
        assert len(connection.sent) == 2
        refit = len(json.dumps(connection.sent[1]["input"]).encode())
        assert refit <= p.request_ceiling().max_bytes < http_sizes[0]
        assert refit < p._ws_session.max_message_bytes
        assert repairs == []
        assert p.fork().request_ceiling() is p.request_ceiling()
        assert p.with_model("m2").request_ceiling() is p.request_ceiling()

    async def test_repeated_ws_failures_move_the_conversation_to_http(self):
        p = self._provider()
        p._client.responses.connect_exc = ConnectionError("no ws upgrade")
        for _ in range(3):
            await self._drive(p)
        assert p._ws_session.disabled
        p._client.responses.connect_exc = None
        await self._drive(p)
        assert p._client.responses.connect_kwargs is None

    async def test_ws_image_rejection_strips_the_image_and_tells_the_model(self):
        p = self._provider()
        connection = p._client.responses.connection
        connection.scripts = [
            [
                _Ev(
                    type="error",
                    error=_Ev(
                        code="invalid_image",
                        message="Invalid image: unsupported content",
                        status=400,
                    ),
                )
            ],
            [_Ev(type="response.output_text.delta", delta="ok"), _ws_completed()],
        ]
        repairs = []
        p.on_context_repair(repairs.append)
        image = {"type": "image_url", "image_url": {"url": "data:image/png;base64,AA"}}
        messages = [
            {"role": "user", "content": [{"type": "text", "text": "see"}, image]}
        ]
        assert [c async for c in p.chat(messages)] == ["ok"]
        assert len(connection.sent) == 2
        retried = connection.sent[1]["input"][0]["content"]
        assert [part["type"] for part in retried] == ["input_text", "input_text"]
        assert "Invalid image" in retried[1]["text"]
        assert [(r.kind, r.scope) for r in repairs] == [("strip_media", "newest")]
        assert messages[0]["content"][1] is image

    async def test_ws_transport_failure_never_takes_the_repair_path(self):
        p = self._provider(
            extra_body={"websocket_mode": True},
        )
        p._retry_policy = cp.RetryPolicy(max_retries=0)
        connection = p._client.responses.connection
        connection.scripts = [[TimeoutError("invalid image while reading")]]
        repairs = []
        p.on_context_repair(repairs.append)
        image = {"type": "image_url", "image_url": {"url": "data:image/png;base64,AA"}}
        with pytest.raises(ResponsesWSError):
            async for _ in p.chat([{"role": "user", "content": [image]}]):
                pass
        assert repairs == []

    def test_fork_has_its_own_session_and_keeps_the_client_open(self):
        p = self._provider()
        p._ws_session = object()
        fork = p.fork()
        assert fork._ws_session is None and fork._client is p._client
        assert (
            fork._borrowed_client and fork._ws_session_options == p._ws_session_options
        )


class TestHttpServiceTier:
    """The wire body carries the resolved ``service_tier`` value verbatim."""

    async def test_ultrafast_tier_is_sent_through_unchanged(self):
        body, _ = await _http_turn(service_tier="ultrafast")
        assert body["service_tier"] == "ultrafast"

    async def test_priority_tier_is_sent_through_unchanged(self):
        body, _ = await _http_turn(service_tier="priority")
        assert body["service_tier"] == "priority"

    async def test_no_tier_omits_the_field(self):
        body, _ = await _http_turn()
        assert "service_tier" not in body
