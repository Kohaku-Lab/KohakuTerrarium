"""Disposable Codex response attempts on the shared WebSocket recovery path."""

from contextlib import aclosing
from typing import Any, AsyncIterator

from kohakuterrarium.errors import ResponseStreamError
from kohakuterrarium.llm.codex.format import (
    fix_tool_call_pairing,
    maybe_capture_stream_rate_limit,
)
from kohakuterrarium.llm.codex.image.gen import build_image_part
from kohakuterrarium.llm.base import NativeToolCall
from kohakuterrarium.llm.codex.rate_limits import (
    parse_rate_limit_event,
    UsageSnapshot,
    set_cached,
)
from kohakuterrarium.llm.openai.sanitize import strip_surrogates
from kohakuterrarium.llm.openai.ws import record_ws_assistant_echo
from kohakuterrarium.llm.recovery.errors import ErrorClass, classify_openai_error
from kohakuterrarium.llm.responses.outcome import ResponsesOutcome
from kohakuterrarium.llm.responses.progress import ResponsesCallProgress
from kohakuterrarium.llm.responses.reasoning import ResponsesReasoningCollector
from kohakuterrarium.llm.responses.usage import responses_usage
from kohakuterrarium.llm.responses.ws import ResponsesWSSession
from kohakuterrarium.llm.responses.ws_recovery import (
    ResponsesWSError,
    WSRecovery,
    event_field,
)

FINAL_EVENTS = frozenset(
    {"response.completed", "response.incomplete", "response.failed", "error"}
)


async def stream_codex_ws_turn(
    provider: Any,
    session: ResponsesWSSession,
    base_event: dict,
    items: list[dict],
    echo_options: dict,
    recovery: WSRecovery,
) -> AsyncIterator[str]:
    """Publish result state only after the successful attempt completes."""
    calls = []
    text = []
    image_parts = []
    progress = ResponsesCallProgress()

    def reset_attempt() -> None:
        calls.clear()
        text.clear()
        image_parts.clear()
        provider._reasoning = ResponsesReasoningCollector()
        provider._outcome = ResponsesOutcome()
        provider._last_usage = {}
        provider._last_tool_calls = []
        provider._last_assistant_parts = []
        provider._last_assistant_extra_fields = {}

    completed = False
    ending: Any = None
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
                ending = event
                await progress.consume(event)
                piece = provider._process_stream_event(event, calls, image_parts)
                if piece is not None:
                    text.append(piece)
                    if piece:
                        recovery.delivered = True
                    yield piece
        provider._outcome.ensure_usable(ending, provider.model)
        provider._last_assistant_extra_fields = provider._reasoning.fields()
        provider._last_tool_calls = calls
        provider._last_assistant_parts = list(image_parts)
        record_ws_assistant_echo(session, provider, "".join(text), echo_options)
        completed = True
    except ResponsesWSError as exc:
        if exc.raw_event is not None:
            provider._outcome.ensure_usable(exc.raw_event, provider.model)
        raise
    finally:
        if not completed:
            reset_attempt()


def _reported_failure(event: Any) -> ResponsesWSError:
    """What a failure event says went wrong, as an error that can be classified."""
    error = event_field(event_field(event, "response"), "error") or event
    return ResponsesWSError(
        str(event_field(error, "message") or ""),
        mid_stream=False,
        code=str(event_field(error, "code") or ""),
        raw_event=error,
        last_event_type="response.failed",
    )


def process_codex_event(
    provider: Any,
    event: Any,
    collected_tool_calls: list[NativeToolCall],
    image_parts: list | None = None,
    *,
    validate_outcome: bool = False,
    output_started: bool = True,
) -> str | None:
    """Fold one Responses stream event into provider state; return text."""
    # Generic SDK events may carry fresher inline rate-limit payloads.
    maybe_capture_stream_rate_limit(
        event, parse_rate_limit_event, UsageSnapshot, set_cached
    )
    provider._reasoning.consume(event)
    provider._outcome.consume(event)
    if validate_outcome and getattr(event, "type", "") in FINAL_EVENTS:
        provider._outcome.ensure_usable(event, provider.model)

    match getattr(event, "type", ""):
        case "response.failed" | "error" if validate_outcome:
            failure = _reported_failure(event)
            overflow = classify_openai_error(failure) is ErrorClass.OVERFLOW
            raise ResponseStreamError(
                "response_failed", context_overflow=not output_started and overflow
            ) from failure
        case "response.incomplete" if validate_outcome:
            raise ResponseStreamError("response_incomplete")
        case "response.output_text.delta":
            piece = strip_surrogates(event.delta)
            provider._reasoning.consume_output_text(piece)
            return piece
        case "response.output_item.done":
            item = event.item
            itype = getattr(item, "type", "")
            if itype == "function_call":
                call_id = getattr(item, "call_id", "")
                provider._reasoning.consume_function_call(call_id)
                collected_tool_calls.append(
                    NativeToolCall(
                        id=call_id,
                        name=getattr(item, "name", "") or "",
                        arguments=getattr(item, "arguments", ""),
                    )
                )
            elif itype == "image_generation_call":
                # Image bytes are available before the item status completes.
                part = build_image_part(
                    item, getattr(item, "output_format", None) or "png"
                )
                if part is not None:
                    target = (
                        provider._last_assistant_parts
                        if image_parts is None
                        else image_parts
                    )
                    target.append(part)
        case "response.completed":
            resp = getattr(event, "response", None)
            status = getattr(resp, "status", None)
            # The completed event is the confirmation; response.status is
            # optional. Only an explicit contradictory status invalidates it.
            if validate_outcome and status not in (None, "completed"):
                if status == "failed":
                    raise ResponseStreamError("response_failed")
                if status == "incomplete":
                    raise ResponseStreamError("response_incomplete")
                raise ResponseStreamError()
            if resp:
                u = getattr(resp, "usage", None)
                if u:
                    provider._last_usage = responses_usage(u)
    return None
