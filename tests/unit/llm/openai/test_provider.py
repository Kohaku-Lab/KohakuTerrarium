"""``llm/openai/provider.py`` through the real SDK and an in-memory HTTP transport."""

import asyncio
import base64
import io
import json
import random
from contextlib import asynccontextmanager
from types import SimpleNamespace

import httpx
import pytest
from openai import APIStatusError
from PIL import Image

from kohakuterrarium.errors import LLMError
from kohakuterrarium.llm.openai import provider as provider_module
from kohakuterrarium.llm.openai.provider import OPENROUTER_BASE_URL as OPENROUTER
from kohakuterrarium.llm.openai.provider import OpenAIProvider
from kohakuterrarium.llm.presets.catalog import PRESETS
from kohakuterrarium.llm.recovery.errors import RetryPolicy
from tests.helpers.chat_answers import answer, attach_transport

pytestmark = pytest.mark.real_llm_provider

MESSAGES = [{"role": "user", "content": "inspect the image"}]
LOCAL_MEDIA_ERROR = "Cannot load local files without --allowed-local-media-path"
both_ways = pytest.mark.parametrize("streaming", [False, True])


def quick(retries):
    return RetryPolicy(max_retries=retries, base_delay=0, jitter=0)


@asynccontextmanager
async def connected(respond=lambda number, request: None, **settings):
    """A provider and the requests it sent.

    ``respond`` gets the number of the request, from 1, and answers it; ``None``
    stands for the answer "ok".
    """
    requests = []

    def network(request):
        requests.append(request)
        reply = respond(len(requests), request)
        return reply or answer(body_of(request).get("stream", False), content="ok")

    settings = {"api_key": "test-key", "model": "test", **settings}
    async with OpenAIProvider(**settings) as provider:
        await attach_transport(provider, network)
        yield provider, requests


def body_of(request):
    return json.loads(request.content)


async def turn(provider, streaming, messages=MESSAGES):
    if streaming:
        return "".join([chunk async for chunk in provider.chat(messages)])
    return (await provider.chat_complete(messages)).content


def error(status, message):
    return httpx.Response(
        status,
        json={"error": {"message": message, "type": "provider_error", "code": status}},
        headers={"retry-after-ms": "1"},
    )


@pytest.mark.parametrize(
    "host,dialect", [("opencode.ai", None), ("gateway.test", "opencode-go")]
)
async def test_go_knows_a_session_by_its_header_and_a_fork_is_another(host, dialect):
    url = f"https://{host}/inference/go/openai/v1"
    async with connected(base_url=url, api_dialect=dialect) as (provider, requests):
        provider.prompt_cache_key = "saved-session"
        async with provider.fork() as fork:
            for one in (provider, provider, fork, fork):
                assert await turn(one, len(requests) % 2 == 0) == "ok"
    for request in requests:
        assert request.url.path == "/inference/go/openai/v1/chat/completions"
        assert request.headers["user-agent"].startswith("KohakuTerrarium/")
    first, again, forked, forked_again = [
        request.headers["x-opencode-session"] for request in requests
    ]
    assert first == again == "saved-session"
    assert forked == forked_again != first


@pytest.mark.parametrize(
    "url,dialect,disabled,marked",
    [
        ("https://gateway.test", "anthropic", False, True),
        ("https://gateway.test", "anthropic", True, False),
        ("https://api.anthropic.com", "generic", False, False),
    ],
)
async def test_anthropic_cache_markers_follow_dialect(url, dialect, disabled, marked):
    extra = {"disable_prompt_caching": disabled}
    settings = {"base_url": url, "api_dialect": dialect, "extra_body": extra}
    async with connected(**settings) as (provider, requests):
        assert await turn(provider, False) == "ok"
    [message] = body_of(requests[0])["messages"]
    words = {"type": "text", "text": MESSAGES[0]["content"]}
    assert message["content"] == (
        [{**words, "cache_control": {"type": "ephemeral"}}] if marked else words["text"]
    )


CACHED = {"cache_control": {"type": "ephemeral"}}


@both_ways
@pytest.mark.parametrize(
    "url,dialect,extra_body,kept",
    [
        (
            OPENROUTER,
            None,
            PRESETS[("openrouter", "claude-haiku-5.5")]["extra_body"],
            True,
        ),
        (OPENROUTER, None, PRESETS[("openrouter", "gpt-5.5")]["extra_body"], False),
        ("https://compatible.example/v1", None, {}, False),
        (OPENROUTER, None, {**CACHED, "disable_prompt_caching": True}, False),
        # This dialect places its own marks, and an endpoint takes only four.
        ("https://gateway.test", "anthropic", CACHED, False),
    ],
)
async def test_own_cache_mark_reaches_only_models_that_cache_by_marks(
    url, dialect, extra_body, kept, streaming
):
    """A caller marks the end of a fixed text inside a message."""
    plain = {"type": "text", "text": "fixed"}
    mark = {"cache_control": {"type": "ephemeral", "ttl": "1h"}}
    fixed = {**plain, **mark, "meta": 1}
    messages = [
        {"role": "system", "content": [fixed, {"type": "text", "text": "new"}]},
        {"role": "user", "content": "hello"},
    ]
    settings = {"base_url": url, "api_dialect": dialect, "extra_body": extra_body}
    async with connected(**settings) as (provider, requests):
        assert await turn(provider, streaming, messages) == "ok"
    sent = body_of(requests[0])["messages"][0]["content"][0]
    assert sent == ({**plain, **mark} if kept else plain)
    assert fixed == {**plain, **mark, "meta": 1}


def tool_round(parts):
    call = {"id": "c1", "type": "function", "function": {"name": "read"}}
    return [
        {"role": "user", "content": "read the scans"},
        {"role": "assistant", "content": "", "tool_calls": [call]},
        {"role": "tool", "tool_call_id": "c1", "content": parts},
    ]


def noise(seed):
    pixels = random.Random(seed).randbytes(700 * 700 * 3)
    stream = io.BytesIO()
    Image.frombytes("RGB", (700, 700), pixels).save(stream, "PNG")
    url = "data:image/png;base64," + base64.b64encode(stream.getvalue()).decode()
    return {"type": "image_url", "image_url": {"url": url}}


class TestContentRejection:
    @both_ways
    async def test_a_missing_local_image_is_an_error_before_anything_is_sent(
        self, tmp_path, streaming
    ):
        url = (tmp_path / "invalid_image.png").as_uri()
        image = {"type": "image_url", "image_url": {"url": url}}
        repairs = []
        async with connected() as (provider, requests):
            provider.on_context_repair(repairs.append)
            with pytest.raises(LLMError, match="Required local media is unavailable"):
                await turn(provider, streaming, [{"role": "user", "content": [image]}])
            assert requests == [] and repairs == []
            assert image["image_url"]["url"] == url
            assert await turn(provider, streaming) == "ok"

    @both_ways
    async def test_rejected_tool_image_is_removed_and_the_model_told(self, streaming):
        def respond(number, _request):
            if number == 1:
                return error(400, "Invalid image: the image could not be decoded")

        image = {"type": "image_url", "image_url": {"url": "data:image/png;base64,AA"}}
        repairs = []
        async with connected(respond) as (provider, requests):
            provider.on_context_repair(repairs.append)
            assert await turn(provider, streaming, tool_round([image])) == "ok"
        first, second = (json.dumps(body_of(request)) for request in requests)
        assert "image_url" in first and "image_url" not in second
        assert "could not be decoded" in second
        assert [(r.kind, r.scope) for r in repairs] == [("strip_media", "newest")]

    async def test_unrelated_bad_request_is_raised_untouched(self):
        repairs = []
        async with connected(lambda *_: error(400, "Unrecognized: foo")) as (
            provider,
            requests,
        ):
            provider.on_context_repair(repairs.append)
            with pytest.raises(APIStatusError):
                await turn(provider, False)
        assert len(requests) == 1 and repairs == []


def too_large(limit):
    """A proxy that refuses requests of more than ``limit`` bytes."""

    def respond(_number, request):
        if len(request.content) > limit:
            page = "<html><title>413 Request Entity Too Large</title></html>"
            return httpx.Response(413, text=page, headers={"content-type": "text/html"})

    return respond


class TestOversizeRejection:
    @both_ways
    async def test_images_shrink_under_a_ceiling_that_later_turns_know(self, streaming):
        limit, messages = 1_200_000, tool_round([noise(seed) for seed in range(3)])
        repairs, drops = [], []
        async with connected(too_large(limit)) as (provider, requests):
            provider.on_context_repair(repairs.append)
            provider.on_emergency_drop(drops.append)
            assert await turn(provider, streaming, messages) == "ok"
            sizes = [len(request.content) for request in requests]
            for one in (provider, provider.with_model("other"), provider.fork()):
                assert await turn(one, streaming, messages) == "ok"
            assert len(requests) == len(sizes) + 3
        assert len(sizes) >= 2 and sizes[0] > limit >= sizes[-1]
        assert sizes == sorted(sizes, reverse=True)
        assert repairs == [] and drops == []

    async def test_text_only_413_drops_the_tool_round_with_a_note(self):
        repairs = []
        async with connected(too_large(4000)) as (provider, requests):
            provider.on_context_repair(repairs.append)
            messages = tool_round([{"type": "text", "text": "x" * 5000}])
            assert await turn(provider, False, messages) == "ok"
            assert provider.request_ceiling().max_bytes is None
        assert [(r.kind, r.scope) for r in repairs] == [("drop_tool_round", "newest")]
        assert len(requests) == 2
        assert "413 Request Entity Too Large" in requests[1].content.decode()

    async def test_endless_413_is_bounded_then_raised(self):
        async with connected(too_large(0)) as (provider, requests):
            with pytest.raises(APIStatusError):
                await turn(provider, False, tool_round([noise(1), noise(2)]))
        assert len(requests) <= 1 + 3 + 3 + 1


@pytest.mark.parametrize(("settings", "seconds"), [({}, 300), ({"timeout": 45}, 45)])
async def test_how_long_a_reply_may_stay_silent(settings, seconds):
    async with connected(**settings) as (provider, requests):
        assert await turn(provider, True) == "ok"
    assert set(requests[0].extensions["timeout"].values()) == {seconds}


class TestOpenAIRetries:
    @both_ways
    async def test_socket_options_are_removed_from_http_requests(self, streaming):
        configured = {"websocket_connection_options": {"ping_timeout": None}}
        of_the_call = {"websocket_connection_options": {"max_size": 1}}
        async with connected(extra_body=configured) as (provider, requests):
            chunks = provider.chat(MESSAGES, stream=streaming, extra_body=of_the_call)
            assert [chunk async for chunk in chunks] == ["ok"]
        [request] = requests
        assert "websocket_connection_options" not in body_of(request)

    @both_ways
    @pytest.mark.parametrize(
        ("header", "expected_delay"),
        [("10", 10.0), ("Thu, 01 Jan 10000 00:00:00 GMT", 1.0)],
    )
    async def test_retry_after_is_observed(
        self, streaming, header, expected_delay, monkeypatch
    ):
        delays = []

        async def sleep(delay):
            delays.append(delay)

        def respond(number, _request):
            if number == 1:
                busy, after = {"error": {"message": "busy"}}, {"retry-after": header}
                return httpx.Response(429, json=busy, headers=after)

        monkeypatch.setattr(
            provider_module,
            "asyncio",
            SimpleNamespace(sleep=sleep, to_thread=asyncio.to_thread),
        )
        policy = RetryPolicy(jitter=0)
        async with connected(respond, retry_policy=policy) as (provider, requests):
            assert await turn(provider, streaming) == "ok"
        assert len(requests) == 2
        assert delays == [expected_delay]

    @both_ways
    @pytest.mark.parametrize(
        ("status", "message", "again"),
        [(422, "busy", True), (500, LOCAL_MEDIA_ERROR, False)],
    )
    async def test_a_server_that_asks_for_a_retry_gets_one_except_for_local_media(
        self, streaming, status, message, again
    ):
        def respond(number, _request):
            if number == 1:
                headers = {"x-should-retry": "true", "retry-after-ms": "1"}
                said = {"error": {"message": message}}
                return httpx.Response(status, json=said, headers=headers)

        async with connected(respond, retry_policy=quick(1)) as (provider, requests):
            if again:
                assert await turn(provider, streaming) == "ok"
            else:
                with pytest.raises(APIStatusError, match="allowed-local-media-path"):
                    await turn(provider, streaming)
        assert len(requests) == 1 + again

    @both_ways
    async def test_a_sibling_does_not_retry_for_local_media_either(self, streaming):
        async with connected(lambda *_: error(500, LOCAL_MEDIA_ERROR)) as (
            provider,
            requests,
        ):
            with pytest.raises(APIStatusError, match="allowed-local-media-path"):
                await turn(provider.with_model("other-model"), streaming)
        [request] = requests
        assert body_of(request)["model"] == "other-model"

    @both_ways
    @pytest.mark.parametrize("status", [408, 409, 429, 503])
    @pytest.mark.parametrize("budget", [0, 2])
    async def test_retry_policy_bounds_http_attempts(self, streaming, status, budget):
        async with connected(
            lambda *_: error(status, "unavailable"), retry_policy=quick(budget)
        ) as (provider, requests):
            with pytest.raises(APIStatusError):
                await turn(provider, streaming)
        assert len(requests) == budget + 1
        assert len({request.content for request in requests}) == 1

    @both_ways
    @pytest.mark.parametrize("status", [408, 409, 503])
    async def test_transient_failure_can_recover(self, streaming, status):
        async with connected(
            lambda number, _: error(status, "outage") if number == 1 else None,
            retry_policy=quick(1),
        ) as (provider, requests):
            assert await turn(provider, streaming) == "ok"
        assert len(requests) == 2

    @pytest.mark.parametrize(
        ("policy", "tries"),
        [(None, 1), ({"max_retries": 1, "base_delay": 0, "jitter": 0}, 2)],
    )
    async def test_the_older_max_retries_counts_when_no_policy_is_given(
        self, policy, tries
    ):
        async with connected(
            lambda *_: error(503, "outage"), max_retries=0, retry_policy=policy
        ) as (provider, requests):
            with pytest.raises(APIStatusError):
                await turn(provider, False)
        assert len(requests) == tries


class _Dropped(httpx.AsyncByteStream):
    """The start of an answer, then a lost connection."""

    async def __aiter__(self):
        start = answer(True, content="Hel").content.split(b"\n\n")[0]
        yield start + b"\n\n"
        raise httpx.ReadError("connection dropped mid-stream")


@pytest.mark.parametrize(
    ("words", "shown"), [("Hello", "Hello"), ("Sure thing", "HelSure thing")]
)
async def test_a_dropped_stream_is_asked_again_without_repeating_words(words, shown):
    def respond(number, _request):
        if number == 1:
            headers = {"content-type": "text/event-stream"}
            return httpx.Response(200, headers=headers, stream=_Dropped())
        return answer(True, content=words)

    async with connected(respond, retry_policy=quick(2)) as (provider, requests):
        assert await turn(provider, True) == shown
    assert len(requests) == 2


@both_ways
async def test_closed_client_is_rebuilt_for_the_next_request(streaming):
    async with connected() as (provider, requests):
        closed = provider._client
        await provider.close()
        assert closed.is_closed()
        network = httpx.MockTransport(lambda _: answer(streaming, content="again"))
        provider._new_client = lambda: closed.with_options(
            http_client=httpx.AsyncClient(transport=network)
        )
        assert await turn(provider, streaming) == "again"
        assert requests == []
