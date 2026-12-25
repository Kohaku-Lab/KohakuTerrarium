"""A real ``AnthropicProvider`` whose HTTP layer is an in-memory ``httpx2`` transport.

The Anthropic SDK 1.x runs on ``httpx2``. The provider, the SDK client and the
request builder run for real; only the network is replaced. Every request body
is captured so tests can assert on what would have reached the API.
"""

import json
from typing import Any, Callable

import httpx2

from kohakuterrarium.llm.anthropic.provider import AnthropicProvider
from kohakuterrarium.llm.recovery.errors import RetryPolicy

ANSWER = "The answer is 42."

MESSAGE = {
    "id": "msg_test",
    "type": "message",
    "role": "assistant",
    "model": "claude-test",
    "content": [{"type": "text", "text": ANSWER}],
    "stop_reason": "end_turn",
    "stop_sequence": None,
    "usage": {"input_tokens": 3, "output_tokens": 5},
}


def _sse(*events: dict[str, Any]) -> str:
    return "".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in events)


def _block_events(index: int, block: dict[str, Any]) -> list[dict[str, Any]]:
    """The start, delta and stop events that stream one content block."""
    match block["type"]:
        case "text":
            opened = {"text": ""}
            delta = {"type": "text_delta", "text": block["text"]}
        case "tool_use":
            opened = {"input": {}}
            delta = {
                "type": "input_json_delta",
                "partial_json": json.dumps(block["input"]),
            }
        case "thinking":
            opened = {"thinking": "", "signature": ""}
            delta = {"type": "signature_delta", "signature": block["signature"]}
    return [
        {
            "type": "content_block_start",
            "index": index,
            "content_block": {**block, **opened},
        },
        {"type": "content_block_delta", "index": index, "delta": delta},
        {"type": "content_block_stop", "index": index},
    ]


def stream_body(message: dict[str, Any]) -> str:
    """The event stream that delivers ``message``."""
    stop = {"stop_reason": message["stop_reason"], "stop_sequence": None}
    if "stop_details" in message:
        stop["stop_details"] = message["stop_details"]
    return _sse(
        {
            "type": "message_start",
            "message": {**MESSAGE, "content": [], "stop_reason": None},
        },
        *[
            event
            for index, block in enumerate(message["content"])
            for event in _block_events(index, block)
        ],
        {
            "type": "message_delta",
            "delta": stop,
            "usage": {"output_tokens": 5},
        },
        {"type": "message_stop"},
    )


def anthropic_provider(
    model: str,
    requests: list[dict[str, Any]] | None = None,
    answer: str = ANSWER,
    refuse: (
        Callable[[httpx2.Request, dict[str, Any]], str | httpx2.Response | None] | None
    ) = None,
    outcome: dict[str, Any] | None = None,
    **provider_kwargs: Any,
) -> AnthropicProvider:
    """Build an ``AnthropicProvider`` that answers every request with ``answer``.

    Request bodies are appended to ``requests`` when given. A message returned
    by ``refuse`` answers that request with a 400 error, a response is sent as it
    is. ``outcome`` replaces fields of the answered message, such as ``content``
    and ``stop_reason``.
    """

    def respond(request: httpx2.Request) -> httpx2.Response:
        body = json.loads(request.content)
        if requests is not None:
            requests.append(body)
        if refuse and (message := refuse(request, body)):
            if isinstance(message, httpx2.Response):
                return message
            error = {"type": "invalid_request_error", "message": message}
            return httpx2.Response(400, json={"type": "error", "error": error})
        content = [{"type": "text", "text": answer}]
        message = {**MESSAGE, "content": content, **(outcome or {})}
        if body.get("stream"):
            return httpx2.Response(
                200,
                headers={"content-type": "text/event-stream"},
                text=stream_body(message),
            )
        return httpx2.Response(200, json=message)

    provider_kwargs.setdefault("retry_policy", RetryPolicy(max_retries=0))
    provider = AnthropicProvider(api_key="test-key", model=model, **provider_kwargs)
    provider._client = provider._client.with_options(
        http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(respond))
    )
    return provider
