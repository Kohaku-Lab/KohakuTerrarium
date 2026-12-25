"""``llm/anthropic/provider.py``: what is sent, and what happens when it is refused.

The SDK 1.x takes ``temperature``, ``top_p`` and ``top_k`` only inside ``extra_body``
and raises for them as keywords, so the requests here go through the real SDK.
"""

import base64
import io
import random

import httpx2
import pytest
from PIL import Image

from kohakuterrarium.llm.recovery.errors import RetryPolicy
from tests.helpers.models.anthropic_stream import (
    ANSWER,
    MESSAGE,
    anthropic_provider,
    stream_body,
)

pytestmark = pytest.mark.real_llm_provider

MODEL = "claude-sonnet-4-6"
MESSAGES = [
    {"role": "system", "content": "sys"},
    {"role": "user", "content": "hi"},
]
QUICK = RetryPolicy(max_retries=2, base_delay=0, jitter=0)


async def ask(provider, streaming, messages=MESSAGES, **call):
    if streaming:
        return "".join([part async for part in provider.chat(messages, **call)])
    return (await provider.chat_complete(messages, **call)).content


async def request_of(model=MODEL, call=None, **settings):
    """The body that asks ``model`` with these settings and arguments of the call."""
    sent = []
    provider = anthropic_provider(model, sent, **settings)
    assert await ask(provider, False, **(call or {})) == ANSWER
    return sent[0]


@pytest.mark.parametrize(
    ("model", "settings", "call", "sent"),
    [
        (MODEL, {}, {}, {}),
        (
            MODEL,
            {"temperature": 0.7, "extra_body": {"top_p": 0.9, "top_k": 5}},
            {},
            {"temperature": 0.7, "top_p": 0.9, "top_k": 5},
        ),
        (MODEL, {"temperature": 0.7}, {"temperature": 0.2}, {"temperature": 0.2}),
        (
            MODEL,
            {"temperature": 0.7, "extra_body": {"temperature": 0.4}},
            {},
            {"temperature": 0.4},
        ),
        (
            "claude-opus-4-8",
            {"temperature": 0.7, "extra_body": {"top_p": 0.9, "custom_flag": True}},
            {},
            {"custom_flag": True},
        ),
        (
            MODEL,
            {"extra_body": {"service_tier": "auto", "custom_flag": True}},
            {"stop": ["END"]},
            {"service_tier": "auto", "custom_flag": True, "stop_sequences": ["END"]},
        ),
        (MODEL, {"extra_body": {"request_max_bytes": 2_000_000}}, {}, {}),
        (MODEL, {"extra_body": {"prompt_cache_ttl": "1h"}}, {}, {}),
        (MODEL, {"extra_body": {"disable_prompt_caching": True}}, {}, {}),
    ],
)
async def test_settings_reach_the_request_or_stay_in_kt(model, settings, call, sent):
    body = await request_of(model, call, **settings)
    for field in ("model", "messages", "system", "max_tokens", "stream"):
        body.pop(field, None)
    assert body == sent


FIVE_MINUTES, HOUR = {"type": "ephemeral"}, {"type": "ephemeral", "ttl": "1h"}


@pytest.mark.parametrize(
    ("configured", "of_the_call", "mark"),
    [
        ({}, {}, FIVE_MINUTES),
        ({"prompt_cache_ttl": "1h"}, {}, HOUR),
        ({"prompt_cache_ttl": "1h"}, {"prompt_cache_ttl": "5m"}, FIVE_MINUTES),
        ({"prompt_cache_ttl": "1h", "disable_prompt_caching": True}, {}, None),
    ],
)
async def test_how_long_the_prompt_is_cached(configured, of_the_call, mark):
    body = await request_of(call={"extra_body": of_the_call}, extra_body=configured)
    if mark is None:
        assert (body["system"], body["messages"]) == ("sys", MESSAGES[1:])
        return
    [system], [message] = body["system"], body["messages"]
    assert system["cache_control"] == mark
    assert message["content"][0]["cache_control"] == mark


async def test_an_unknown_lifetime_fails_the_request():
    with pytest.raises(ValueError, match="prompt_cache_ttl"):
        await request_of(extra_body={"prompt_cache_ttl": "90m"})


async def test_a_sibling_gets_a_thinking_setting_its_model_accepts():
    sent = []
    parent = anthropic_provider(
        "claude-sonnet-5-5",
        sent,
        extra_body={"thinking": {"type": "between_tools"}},
    )
    await ask(parent.with_model("claude-sonnet-5-6"), False)
    await ask(parent, False)
    assert sent[0]["thinking"] == {"type": "adaptive"}
    assert sent[0]["output_config"] == {"effort": "low"}
    assert sent[1]["thinking"] == {"type": "between_tools"}
    assert "output_config" not in sent[1]


@pytest.mark.parametrize("streaming", [True, False])
async def test_a_refused_image_is_replaced_by_the_reason(streaming):
    image = {"type": "image_url", "image_url": {"url": "data:image/png;base64,AA"}}
    messages = [{"role": "user", "content": [{"type": "text", "text": "x"}, image]}]
    sent, repairs = [], []

    def refuse(_request, _body):
        if len(sent) == 1:
            return "messages.0.content.1.image.source.base64: image exceeds 5 MB"

    provider = anthropic_provider(MODEL, sent, refuse=refuse)
    provider.on_context_repair(repairs.append)
    assert await ask(provider, streaming, messages) == ANSWER
    [refused], [repaired] = (body["messages"] for body in sent)
    assert [part["type"] for part in refused["content"]] == ["text", "image"]
    assert [part["type"] for part in repaired["content"]] == ["text", "text"]
    assert "image exceeds 5 MB" in repaired["content"][1]["text"]
    assert len(repairs) == 1


def _noise(seed):
    pixels = random.Random(seed).randbytes(700 * 700 * 3)
    stream = io.BytesIO()
    Image.frombytes("RGB", (700, 700), pixels).save(stream, "PNG")
    data = base64.b64encode(stream.getvalue()).decode()
    return {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{data}"}}


async def test_images_are_made_smaller_after_a_request_was_too_large():
    limit, sizes, repairs = 1_200_000, [], []

    def refuse(request, _body):
        sizes.append(len(request.content))
        if sizes[-1] > limit:
            error = {"type": "request_too_large", "message": "Request exceeds the size"}
            return httpx2.Response(413, json={"type": "error", "error": error})

    provider = anthropic_provider(MODEL, refuse=refuse)
    provider.on_context_repair(repairs.append)
    scans = [{"type": "text", "text": "scans"}, *map(_noise, range(3))]
    messages = [{"role": "user", "content": scans}]
    assert await ask(provider, False, messages) == ANSWER
    assert len(sizes) >= 2 and sizes[0] > limit >= sizes[-1]
    assert repairs == []
    learned = len(sizes)
    assert await ask(provider.with_model("claude-opus-4-8"), False, messages) == ANSWER
    assert len(sizes) == learned + 1


class _Dropped(httpx2.AsyncByteStream):
    """The start of an answer, then a lost connection."""

    def __init__(self, words):
        message = {**MESSAGE, "content": [{"type": "text", "text": words}]}
        self.start = stream_body(message).split("event: content_block_stop")[0]

    async def __aiter__(self):
        yield self.start.encode()
        raise httpx2.ReadError("connection dropped mid-stream")


@pytest.mark.parametrize(
    ("answer", "shown"), [("Hello", "Hello"), ("Sure thing", "HelSure thing")]
)
async def test_a_dropped_stream_is_asked_again_without_repeating_words(answer, shown):
    sent = []

    def drop_first(_request, _body):
        if len(sent) == 1:
            headers = {"content-type": "text/event-stream"}
            return httpx2.Response(200, headers=headers, stream=_Dropped("Hel"))

    provider = anthropic_provider(
        MODEL, sent, answer=answer, refuse=drop_first, retry_policy=QUICK
    )
    assert await ask(provider, True) == shown
    assert len(sent) == 2


async def test_a_connection_that_never_works_is_given_up():
    tries = []

    def fail(_request, _body):
        tries.append(1)
        raise httpx2.ReadError("connection refused")

    provider = anthropic_provider(MODEL, refuse=fail, retry_policy=QUICK, max_retries=0)
    with pytest.raises(Exception, match="(?i)connection"):
        await ask(provider, True)
    assert len(tries) == 3


async def test_a_closed_client_is_made_again_for_the_next_request():
    provider = anthropic_provider(MODEL)
    closed = provider._client
    await provider.close()
    assert closed.is_closed()
    provider._new_client = lambda: anthropic_provider(MODEL)._client
    assert await ask(provider, False) == ANSWER
    assert await ask(provider, True) == ANSWER
    await provider.close()
