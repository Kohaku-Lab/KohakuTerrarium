"""Scripted Chat Completions answers for a real provider and SDK, without a network."""

import json
from typing import Any

import httpx

from kohakuterrarium.llm.openai.provider import OpenAIProvider
from kohakuterrarium.llm.recovery.errors import RetryPolicy

TOOL_CALL = {
    "index": 0,
    "id": "c1",
    "type": "function",
    "function": {
        "name": "scratchpad",
        "arguments": '{"action": "set", "key": "ran", "value": "yes"}',
    },
}
USAGE = {"prompt_tokens": 3, "completion_tokens": 5, "total_tokens": 8}


def sse(*events: Any) -> httpx.Response:
    """A server-sent-event response that ends with ``[DONE]``."""
    lines = [f"data: {json.dumps(event)}\n\n" for event in events]
    return httpx.Response(
        200,
        text="".join(lines) + "data: [DONE]\n\n",
        headers={"content-type": "text/event-stream"},
    )


def _envelope(kind: str, choice: dict[str, Any] | None, **extra: Any) -> dict[str, Any]:
    choices = [] if choice is None else [{"index": 0, **choice}]
    return {
        "id": "r",
        "object": kind,
        "created": 0,
        "model": "test",
        "choices": choices,
        **extra,
    }


def answer(
    streaming: bool, *, error: Any = None, choice_error: Any = None, **choice: Any
) -> httpx.Response:
    """One answer; ``choice`` mixes message fields with fields of the choice.

    ``error`` replaces the answer or ends its stream; ``choice_error`` sits on the
    choice itself.
    """
    if choice_error is not None:
        choice["error"] = choice_error
    message = {
        key: choice.pop(key)
        for key in ("content", "refusal", "tool_calls")
        if key in choice
    }
    if not streaming:
        if error is not None:
            return httpx.Response(200, json={"id": "r", "error": error})
        body = {"message": {"role": "assistant", "content": None, **message}, **choice}
        return httpx.Response(200, json=_envelope("chat.completion", body, usage=USAGE))
    kind = "chat.completion.chunk"
    events = [
        _envelope(kind, {"delta": {key: value}, "finish_reason": None})
        for key, value in message.items()
    ]
    if error is not None:
        choice = {"finish_reason": "error"}
    ending = {"delta": {"content": ""}, **choice}
    extra = {} if error is None else {"error": error}
    events.append(_envelope(kind, ending, **extra))
    events.append(_envelope(kind, None, usage=USAGE))
    return sse(*events)


async def attach_transport(provider: Any, respond: Any) -> None:
    """Replace the network of the provider's SDK client with ``respond``."""
    previous = provider._client
    provider._client = previous.with_options(
        http_client=httpx.AsyncClient(transport=httpx.MockTransport(respond))
    )
    await previous.close()


def replying(replies: list[dict[str, Any]], requests: list[dict[str, Any]]) -> Any:
    """A network that gives each reply once, and the last one from then on."""

    def respond(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        requests.append(body)
        reply = replies[min(len(requests), len(replies)) - 1]
        return answer(body.get("stream", False), **reply)

    return respond


async def chat_provider(
    replies: list[dict[str, Any]], requests: list[dict[str, Any]], **kwargs: Any
) -> OpenAIProvider:
    """A provider that gives each reply once, and the last one from then on."""
    provider = OpenAIProvider(
        api_key="test-key",
        model="test-model",
        retry_policy=RetryPolicy(max_retries=2, base_delay=0, jitter=0),
        **kwargs,
    )
    await attach_transport(provider, replying(replies, requests))
    return provider
