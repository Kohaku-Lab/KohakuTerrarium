"""Responses-API WebSocket turn driver for the OpenAI-compatible provider.

Translates Chat-Completions-shaped conversations into Responses input items
and drives a persistent WebSocket session; the provider falls back to the
HTTP Chat Completions path when a turn cannot start over the socket.
"""

from contextlib import aclosing
from copy import deepcopy
from typing import Any, AsyncIterator

from kohakuterrarium.llm.base import NativeToolCall, ToolSchema
from kohakuterrarium.llm.codex.format import (
    extract_instructions,
    fix_tool_call_pairing,
    to_responses_input,
)
from kohakuterrarium.llm.openai.sanitize import strip_kt_extras
from kohakuterrarium.llm.responses.messages import host_takes_phases
from kohakuterrarium.llm.responses.models import model_caches_only_input
from kohakuterrarium.llm.responses.outcome import ResponsesOutcome
from kohakuterrarium.llm.responses.progress import ResponsesCallProgress
from kohakuterrarium.llm.responses.reasoning import ResponsesReasoningCollector
from kohakuterrarium.llm.responses.tools import function_tool
from kohakuterrarium.llm.responses.usage import responses_usage
from kohakuterrarium.llm.responses.ws import ResponsesWSSession
from kohakuterrarium.llm.responses.ws_recovery import ResponsesWSError, WSRecovery
from kohakuterrarium.llm.responses.ws_options import FRAMEWORK_KNOBS


def takes_sealed(provider: Any) -> bool:
    """Whether the endpoint gets the reasoning back that it handed over sealed."""
    return host_takes_phases(provider.base_url) and not provider.sealed_refused


def build_ws_request(
    provider: Any,
    messages: list[dict[str, Any]],
    tools: list[ToolSchema] | None,
    kwargs: dict[str, Any],
    *,
    extra_body: dict[str, Any] | None = None,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Build the ``response.create`` base body and the full input item list."""
    model = kwargs.get("model", provider.config.model)
    instructions, input_messages = "", strip_kt_extras(messages)
    if not model_caches_only_input(model):
        instructions, input_messages = extract_instructions(input_messages)
    merged_extra = (
        extra_body
        if extra_body is not None
        else {**provider.extra_body, **(kwargs.get("extra_body") or {})}
    )
    items = to_responses_input(
        input_messages,
        model=model,
        replay_reasoning=merged_extra.get("responses_reasoning_replay"),
        phases=host_takes_phases(provider.base_url),
        sealed=takes_sealed(provider),
    )

    event: dict[str, Any] = {
        "model": model,
        "store": False,
    }
    if instructions:
        event["instructions"] = instructions
    if tools:
        event["tools"] = [function_tool(t) for t in tools]
    temperature = kwargs.get("temperature", provider.config.temperature)
    if temperature is not None:
        event["temperature"] = temperature
    max_tokens = kwargs.get("max_tokens", provider.config.max_tokens)
    if max_tokens is not None:
        event["max_output_tokens"] = max_tokens
    if provider.prompt_cache_key and provider.api_dialect != "gemini":
        event["prompt_cache_key"] = provider.prompt_cache_key

    for key, value in merged_extra.items():
        if key in FRAMEWORK_KNOBS:
            continue
        if key == "reasoning" and isinstance(value, dict):
            # ``enabled`` is OpenRouter's unified knob; the Responses API
            # scale is effort/mode and rejects unknown reasoning fields.
            value = {k: v for k, v in value.items() if k != "enabled"}
            if not value:
                continue
        event[key] = value
    return event, items


def record_ws_assistant_echo(
    session: ResponsesWSSession,
    provider: Any,
    text: str,
    kwargs: dict[str, Any],
) -> None:
    """Record the exact assistant projection shared by Responses providers."""
    assistant = {
        "role": "assistant",
        "content": text,
        **provider.last_assistant_extra_fields,
    }
    assistant["tool_calls"] = [
        {
            "id": c.id,
            "type": "function",
            "function": {
                "name": c.name,
                "arguments": c.arguments,
            },
        }
        for c in provider.last_tool_calls
    ]
    items = to_responses_input(
        strip_kt_extras([assistant]),
        model=kwargs.get("model", provider.config.model),
        replay_reasoning=kwargs["extra_body"].get("responses_reasoning_replay"),
        phases=bool(kwargs.get("phases")),
        sealed=bool(kwargs.get("sealed")),
    )
    session.record_assistant_echo(items)


async def stream_ws_turn(
    provider: Any,
    session: ResponsesWSSession,
    messages: list[dict[str, Any]],
    tools: list[ToolSchema] | None,
    kwargs: dict[str, Any],
) -> AsyncIterator[str]:
    """Run one WebSocket turn, folding results into the provider state."""
    model = kwargs.get("model", provider.config.model)
    extra_body = deepcopy({**provider.extra_body, **(kwargs.get("extra_body") or {})})
    base_event, items = build_ws_request(
        provider, messages, tools, kwargs, extra_body=extra_body
    )
    items = (await provider._fit_request({"input": items}, "openai"))["input"]
    collected: list[NativeToolCall] = []
    output_text: list[str] = []
    reasoning = ResponsesReasoningCollector()
    outcome = ResponsesOutcome()
    progress = ResponsesCallProgress()
    limit = base_event.get("max_output_tokens")
    ending: Any = None
    recovery = kwargs.get("_ws_recovery") or WSRecovery(provider._retry_policy)

    def reset_attempt() -> None:
        nonlocal reasoning, outcome
        collected.clear()
        output_text.clear()
        reasoning = ResponsesReasoningCollector()
        outcome = ResponsesOutcome()
        provider._last_usage = {}
        provider._last_tool_calls = []
        provider._last_assistant_extra_fields = {}

    try:
        async with aclosing(
            session.stream_turn(
                base_event,
                items,
                fix_tool_call_pairing,
                recovery=recovery,
                reset_attempt=reset_attempt,
            )
        ) as stream:
            async for event in stream:
                reasoning.consume(event)
                outcome.consume(event)
                await progress.consume(event)
                etype = getattr(event, "type", "")
                if etype == "response.output_text.delta":
                    piece = reasoning.consume_output_text(event)
                    output_text.append(piece)
                    if piece:
                        recovery.delivered = True
                    yield piece
                elif etype == "response.output_item.done":
                    item = event.item
                    if getattr(item, "type", "") == "function_call":
                        call_id = getattr(item, "call_id", "")
                        reasoning.consume_function_call(call_id)
                        collected.append(
                            NativeToolCall(
                                id=call_id,
                                name=getattr(item, "name", "") or "",
                                arguments=getattr(item, "arguments", ""),
                            )
                        )
                elif etype == "response.completed":
                    ending = event
                    usage = getattr(getattr(event, "response", None), "usage", None)
                    if usage:
                        provider._last_usage = responses_usage(usage)
    except ResponsesWSError as exc:
        if exc.raw_event is not None:
            outcome.ensure_usable(exc.raw_event, model, limit)
        raise
    outcome.ensure_usable(ending, model, limit)
    provider._last_tool_calls = collected
    provider._last_assistant_extra_fields = reasoning.fields()
    record_ws_assistant_echo(
        session,
        provider,
        "".join(output_text),
        {
            "model": model,
            "extra_body": extra_body,
            "phases": host_takes_phases(provider.base_url),
            "sealed": takes_sealed(provider),
        },
    )
