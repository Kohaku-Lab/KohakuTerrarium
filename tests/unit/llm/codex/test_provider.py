"""The Codex provider over HTTP: whose login is used, what is sent, how it ends."""

import asyncio
import json
import time
from types import SimpleNamespace

import httpx
import pytest
from openai import AsyncOpenAI, AuthenticationError, BadRequestError

from kohakuterrarium.errors import LLMNotConfiguredError
from kohakuterrarium.llm.base import ToolSchema
from kohakuterrarium.llm.codex import auth
from kohakuterrarium.llm.codex import provider as cp
from kohakuterrarium.llm.codex.auth import CodexTokens
from kohakuterrarium.llm.codex.provider import CODEX_BASE_URL, CodexOAuthProvider
from kohakuterrarium.llm.recovery.errors import ErrorClass, classify_openai_error
from tests.helpers.models.chat_answers import attach_transport, sse
from tests.helpers.models.response_socket import (
    Ev,
    SocketClient,
    completed,
    over_ws,
    said,
    turn,
)

pytestmark = pytest.mark.real_llm_provider

ASK = [{"role": "user", "content": "hi"}]
DONE = {"type": "response.completed", "response": {"id": "r1", "output": []}}
HOUR = 3600


def login(access, hours=1):
    CodexTokens(access, "refresh", expires_at=time.time() + hours * HOUR).save()


@pytest.fixture
def backend(monkeypatch):
    """The server behind every client the provider builds; ``refused`` are its 401s."""
    made = SimpleNamespace(requests=[], refused=set(), renewed=[], renewal=None)

    def respond(request):
        made.requests.append(request)
        if request.headers["authorization"] in made.refused:
            error = {"code": "token_expired", "message": "The token is expired."}
            return httpx.Response(401, json={"error": error})
        return sse(DONE)

    def client(*, http_client, **options):
        transport = httpx.MockTransport(respond)
        return AsyncOpenAI(
            http_client=httpx.AsyncClient(transport=transport), **options
        )

    async def refresh(tokens):
        made.renewed.append(tokens.access_token)
        await asyncio.sleep(0)
        if made.renewal is None:
            raise RuntimeError("invalid_grant")
        return made.renewal()

    made.tokens = lambda: [
        request.headers["authorization"].removeprefix("Bearer ")
        for request in made.requests
    ]
    monkeypatch.setattr(cp, "AsyncOpenAI", client)
    monkeypatch.setattr(cp, "refresh_tokens", refresh)
    return made


@pytest.fixture
def later(monkeypatch):
    """Let the given number of hours pass for a login."""

    def pass_by(hours):
        now = time.time() + hours * HOUR
        monkeypatch.setattr(auth, "time", SimpleNamespace(time=lambda: now))

    return pass_by


def renewed_token():
    return CodexTokens("new", "refresh", expires_at=time.time() + 9 * HOUR)


def renewed_by_another_program():
    renewed_token().save()
    raise RuntimeError("invalid_grant")


async def test_the_login_goes_only_to_openai_and_a_key_only_to_its_own_server(backend):
    login("mine")
    await turn(CodexOAuthProvider(model="m"), ASK)
    custom = CodexOAuthProvider(model="m", api_key="sk", base_url="https://my.host/v1")
    await turn(custom, ASK)
    await turn(custom.with_model("other"), ASK)
    assert backend.tokens() == ["mine", "sk", "sk"]
    urls = [str(request.url) for request in backend.requests]
    assert urls[0].startswith(CODEX_BASE_URL)
    assert all(url.startswith("https://my.host/v1/") for url in urls[1:])
    # A header of Codex, which another server may refuse.
    routed = ["session_id" in request.headers for request in backend.requests]
    assert routed == [True, False, False]


async def test_without_a_login_the_command_is_named_and_nothing_is_tried(backend):
    provider = CodexOAuthProvider(model="m")
    with pytest.raises(LLMNotConfiguredError, match="kt login codex") as caught:
        await turn(provider, ASK)
    assert classify_openai_error(caught.value) is ErrorClass.USER_ERROR
    with pytest.raises(LLMNotConfiguredError):
        provider.check_credentials()
    CodexOAuthProvider(model="m", api_key="sk").check_credentials()
    login("old", hours=-1)
    with pytest.raises(LLMNotConfiguredError, match="expired.*invalid_grant"):
        await turn(provider, ASK)
    assert backend.requests == []


@pytest.mark.parametrize(
    ("on_disk", "renewal", "renewed", "used"),
    [
        ("new", None, [], "new"),
        ("old", renewed_token, ["old"], "new"),
        ("old", renewed_by_another_program, ["old"], "new"),
        ("old", None, ["old"], None),
    ],
)
async def test_a_login_that_ends_while_kt_runs(
    backend, later, on_disk, renewal, renewed, used
):
    login("old")
    provider = CodexOAuthProvider(model="m", retry_policy={"max_retries": 0})
    await turn(provider, ASK)
    login(on_disk, hours=9 if on_disk == "new" else 1)
    later(2)
    backend.renewal = renewal
    if used is None:
        with pytest.raises(LLMNotConfiguredError, match="invalid_grant"):
            await turn(provider, ASK)
        assert backend.tokens() == ["old"]
    else:
        await asyncio.gather(turn(provider, ASK), turn(provider, ASK))
        assert backend.tokens() == ["old", used, used]
    assert backend.renewed == renewed


@pytest.mark.parametrize(
    ("on_disk", "renewal", "refused", "tokens"),
    [
        ("new", None, ["old"], ["old", "new"]),
        ("old", renewed_token, ["old"], ["old", "new"]),
        ("old", renewed_token, ["old", "new"], ["old", "new"]),
        ("old", None, ["old"], ["old"]),
    ],
)
async def test_a_login_the_server_refuses_is_replaced_once(
    backend, on_disk, renewal, refused, tokens
):
    login("old")
    provider = CodexOAuthProvider(model="m")
    await provider.ensure_authenticated()
    login(on_disk)
    backend.renewal = renewal
    backend.refused = {f"Bearer {token}" for token in refused}
    if tokens[-1] in refused:
        with pytest.raises(AuthenticationError):
            await turn(provider, ASK)
    else:
        await turn(provider, ASK)
    assert backend.tokens() == tokens
    assert backend.renewed == (["old"] if on_disk == "old" else [])


async def test_the_chatgpt_login_is_sent_no_output_limit(backend):
    login("mine")
    provider = CodexOAuthProvider(model="m", output_limit=900)
    await turn(provider, ASK)
    assert "max_output_tokens" not in json.loads(backend.requests[0].content)
    assert provider.unsent_output_limit == 900


@pytest.mark.parametrize("own", [True, False])
async def test_an_output_limit_that_a_service_refuses_is_left_out(own):
    """Not one of the user's own request body, which they are told of."""
    asked = []

    def respond(request):
        asked.append(json.loads(request.content).get("max_output_tokens"))
        if asked[-1]:
            said = "Unsupported parameter: max_output_tokens"
            return httpx.Response(400, json={"error": {"message": said}})
        return sse(DONE)

    limit = {"extra_body": {"max_output_tokens": 9}} if own else {"output_limit": 9}
    provider = CodexOAuthProvider(
        model="m", api_key="sk", base_url="https://h/v1", **limit
    )
    await provider.ensure_authenticated()
    await attach_transport(provider, respond)
    if own:
        with pytest.raises(BadRequestError):
            await turn(provider, ASK)
        assert asked == [9]
    else:
        await turn(provider, ASK)
        await turn(provider, ASK)
        assert asked == [9, None, None]
    await provider.close()


async def test_a_new_login_gets_a_new_socket(monkeypatch, later):
    clients = []

    def client(*, http_client, api_key, **_options):
        clients.append(SocketClient())
        clients[-1].key = api_key
        clients[-1].connection.scripts = [[completed()]]
        return clients[-1]

    monkeypatch.setattr(cp, "AsyncOpenAI", client)
    login("old")
    provider = CodexOAuthProvider(model="m", websocket_mode=True)
    await turn(provider, ASK)
    login("new", hours=9)
    later(2)
    await turn(provider, ASK)
    old, new = clients
    assert (old.key, new.key) == ("old", "new")
    assert old.connection.closed
    assert "previous_response_id" not in new.connection.sent[0]


async def _http_turn(
    tools=None,
    usage=None,
    *,
    response_fields=None,
    messages=None,
    service_tier=None,
    model="m",
    **settings,
) -> tuple[dict, dict]:
    """Run one Codex HTTP turn through the real SDK; return (request body, usage)."""
    bodies = []

    def respond(request: httpx.Request) -> httpx.Response:
        bodies.append(json.loads(request.content))
        response = {**DONE["response"], **(response_fields or {})}
        if usage is not None:
            response["usage"] = usage
        return sse({**DONE, "response": response})

    p = CodexOAuthProvider(
        model=model,
        api_key="sk",
        base_url="https://h/v1",
        service_tier=service_tier,
        **settings,
    )
    await p.ensure_authenticated()
    await attach_transport(p, respond)
    try:
        await turn(p, messages or ASK, tools=tools)
    finally:
        await p.close()
        assert len(bodies) == 1
    return bodies[0], p.last_usage


class TestHttpRequest:
    @pytest.mark.parametrize("tier", ["ultrafast", "priority", None])
    async def test_fields_are_sent_only_when_there_is_something_to_say(self, tier):
        body, _ = await _http_turn(service_tier=tier)
        assert body.get("service_tier") == tier
        assert "tools" not in body and body["input"]

    @pytest.mark.parametrize(
        ("configured", "sent"),
        [
            # Modes of the program Codex, which its server refuses.
            ("ultra", {"effort": "max"}),
            ("persistent", None),
            ("high", {"effort": "high"}),
            ("none", None),
        ],
    )
    async def test_an_effort_is_sent_as_the_server_knows_it(self, configured, sent):
        body, _ = await _http_turn(reasoning_effort=configured)
        assert body.get("reasoning") == sent

    @pytest.mark.parametrize(
        ("body", "sent"), [(None, 900), ({"max_output_tokens": 7}, 7)]
    )
    async def test_an_output_limit_is_sent_unless_the_body_has_its_own(
        self, body, sent
    ):
        request, _ = await _http_turn(output_limit=900, extra_body=body)
        assert request["max_output_tokens"] == sent

    async def test_function_tools_are_sent_non_strict(self):
        schema = {"type": "object", "properties": {"city": {"type": "string"}}}
        tool = ToolSchema(name="book", description="Book.", parameters=schema)
        body, _ = await _http_turn(tools=[tool])
        assert body["tools"] == [
            {
                "type": "function",
                "name": "book",
                "description": "Book.",
                "parameters": schema,
                "strict": False,
            }
        ]

    @pytest.mark.parametrize("replay", [True, False])
    async def test_settings_of_kt_are_followed_and_not_sent(self, replay):
        thought = {"role": "assistant", "content": "", "reasoning_content": "Think"}
        body, _ = await _http_turn(
            messages=[*ASK, thought],
            reasoning_effort="low",
            extra_body={
                "reasoning": {"mode": "pro"},
                "responses_reasoning_replay": replay,
                "websocket_connection_options": {"ping_timeout": None},
            },
        )
        assert body["reasoning"] == {"effort": "low", "mode": "pro"}
        assert ("reasoning" in [item.get("type") for item in body["input"]]) is replay
        assert not {"responses_reasoning_replay", "websocket_connection_options"} & set(
            body
        )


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


@pytest.mark.parametrize(
    ("reported", "kept"),
    [
        (
            {
                "input_tokens_details": {"cached_tokens": 64},
                "output_tokens_details": {"reasoning_tokens": 21},
            },
            {"cached_tokens": 64, "reasoning_tokens": 21},
        ),
        (
            {"output_tokens_details": {"reasoning_tokens": 0}},
            {"cached_tokens": 0, "reasoning_tokens": 0},
        ),
        ({}, {"cached_tokens": 0}),
    ],
)
async def test_usage_names_reasoning_tokens_only_when_the_server_does(reported, kept):
    counts = {"input_tokens": 95, "output_tokens": 40, "total_tokens": 135}
    _, usage = await _http_turn(usage={**counts, **reported})
    assert usage == {
        "prompt_tokens": 95,
        "completion_tokens": 40,
        "total_tokens": 135,
        **kept,
    }


class TestHowAnAnswerEnds:
    @pytest.mark.parametrize(
        ("status", "code"),
        [
            (None, None),
            ("completed", None),
            ("failed", "response_failed"),
            ("incomplete", "response_incomplete"),
            ("cancelled", "response_unconfirmed"),
            ("queued", "response_unconfirmed"),
            ("in_progress", "response_unconfirmed"),
            ("unexpected", "response_unconfirmed"),
        ],
    )
    async def test_an_end_that_contradicts_itself_is_no_success(self, status, code):
        if code is None:
            await _http_turn(response_fields={"status": status})
            return
        with pytest.raises(cp.ResponseStreamError) as caught:
            await _http_turn(response_fields={"status": status})
        assert caught.value.code == code
        assert caught.value.response_outcome["retry_safety"] == "no_retry"

    @pytest.mark.parametrize(
        ("end", "code"),
        [
            ([], "response_unconfirmed"),
            (["failed"], "response_failed"),
            (["incomplete"], "response_incomplete"),
        ],
    )
    @pytest.mark.parametrize("text", ["", "partial answer"])
    async def test_a_broken_answer_keeps_its_words_and_is_not_asked_again(
        self, end, code, text
    ):
        events = [
            {"type": f"response.{kind}", "response": {"id": "r1", "status": kind}}
            for kind in end
        ]
        if text:
            events.insert(0, {"type": "response.output_text.delta", "delta": text})
        asked, chunks = [], []

        def respond(request):
            asked.append(request)
            return sse(*events)

        provider = CodexOAuthProvider(model="m", api_key="sk", base_url="https://h/v1")
        await provider.ensure_authenticated()
        await attach_transport(provider, respond)
        with pytest.raises(cp.ResponseStreamError) as caught:
            async for chunk in provider.chat(ASK):
                chunks.append(chunk)
        await provider.close()
        assert caught.value.code == code
        assert caught.value.response_outcome["retry_safety"] == "no_retry"
        assert "".join(chunks) == text and len(asked) == 1
        assert provider.last_usage == {}

    @pytest.mark.parametrize("shape", ["response.failed", "error"])
    @pytest.mark.parametrize(
        ("before", "code", "recovers"),
        [
            ("response.created", "context_length_exceeded", True),
            ("response.reasoning_text.delta", "context_length_exceeded", False),
            ("response.created", "server_error", False),
        ],
    )
    async def test_too_long_a_conversation_is_shortened_until_an_answer_starts(
        self, shape, before, code, recovers
    ):
        error = {"code": code, "message": "refused"}
        failure = (
            Ev(type=shape, **error)
            if shape == "error"
            else Ev(type=shape, response=Ev(status="failed", error=Ev(**error)))
        )
        scripts = [[Ev(type=before, delta="d"), failure], [said("ok"), completed()]]
        provider, sent = answering(*(Stream(*script) for script in scripts))

        async def rescue():
            return [{"role": "user", "content": "short"}]

        provider._overflow_rescue = rescue
        history = [{"role": "user", "content": text} for text in ("old", "short")]
        if recovers:
            assert await turn(provider, history) == ["ok"]
            assert len(sent) == 2 and "old" not in str(sent[1]["input"])
            return
        with pytest.raises(cp.ResponseStreamError) as caught:
            await turn(provider, history)
        assert caught.value.code == "response_failed" and len(sent) == 1

    async def test_usage_of_the_turn_before_is_not_kept(self):
        usage = Ev(
            input_tokens=10, output_tokens=2, total_tokens=12, input_tokens_details=None
        )
        provider, _ = answering(Stream(completed(usage=usage)), Stream(completed()))
        await turn(provider, ASK)
        assert provider.last_usage["total_tokens"] == 12
        await turn(provider, ASK)
        assert provider.last_usage == {}

    @pytest.mark.parametrize(
        ("end", "trouble", "code"),
        [
            (completed(), None, None),
            (completed(), OSError, None),
            (completed(), asyncio.CancelledError, None),
            (None, OSError, "response_unconfirmed"),
            (Ev(type="response.failed"), OSError, "response_failed"),
            (Ev(type="response.incomplete"), OSError, "response_incomplete"),
            (httpx.ReadError("read failed"), OSError, "response_unconfirmed"),
            (TimeoutError("read timed out"), None, "response_unconfirmed"),
            (asyncio.CancelledError(), OSError, "cancelled"),
        ],
    )
    async def test_trouble_while_closing_does_not_hide_how_it_ended(
        self, end, trouble, code, caplog
    ):
        stream = Stream(said("partial"), *([] if end is None else [end]))
        stream.trouble = trouble
        provider, sent = answering(stream)
        chunks = []

        async def collect():
            async for chunk in provider.chat(ASK):
                chunks.append(chunk)

        if code == "cancelled":
            with pytest.raises(asyncio.CancelledError):
                await collect()
        elif code is not None:
            with pytest.raises(cp.ResponseStreamError) as caught:
                await collect()
            assert caught.value.code == code
            if isinstance(end, Exception):
                assert caught.value.__cause__ is end
        else:
            await collect()
        assert chunks == ["partial"]
        assert len(sent) == stream.closed == 1
        if trouble is not None:
            assert "Codex response stream cleanup failed" in caplog.text


class Stream:
    """An answer of the SDK; ``trouble`` is raised when it is closed."""

    def __init__(self, *events):
        self.events, self.closed, self.trouble = events, 0, None

    async def __aiter__(self):
        for event in self.events:
            if isinstance(event, BaseException):
                raise event
            yield event

    async def aclose(self):
        self.closed += 1
        if self.trouble is not None:
            raise self.trouble("close failed")


def answering(*streams):
    """A provider that gets these answers in turn, and the requests it sent."""
    provider = CodexOAuthProvider(model="m", api_key="sk", base_url="https://h/v1")
    client, _ = over_ws(provider)
    sent, left = [], list(streams)

    async def create(**kwargs):
        sent.append(kwargs)
        return left.pop(0)

    client.responses.create = create
    return provider, sent
