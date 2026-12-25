"""Token usage of a Responses-API response in KT's usage-dict shape."""

from typing import Any

from kohakuterrarium.llm.responses.wire import event_field


def responses_usage(usage: Any) -> dict[str, int]:
    """Map a Responses ``usage`` object to KT's token-usage dict.

    ``reasoning_tokens`` is present only when the response reports it.
    """
    if not usage:
        return {}
    input_details = event_field(usage, "input_tokens_details")
    result = {
        "prompt_tokens": event_field(usage, "input_tokens") or 0,
        "completion_tokens": event_field(usage, "output_tokens") or 0,
        "total_tokens": event_field(usage, "total_tokens") or 0,
        "cached_tokens": event_field(input_details, "cached_tokens") or 0,
    }
    written = event_field(input_details, "cache_write_tokens")
    if written:
        result["cache_write_tokens"] = written
    if heard := event_field(input_details, "audio_tokens"):
        result["audio_tokens"] = heard
    output_details = event_field(usage, "output_tokens_details")
    reasoning = event_field(output_details, "reasoning_tokens")
    if reasoning is not None:
        result["reasoning_tokens"] = reasoning
    return result


def note_usage(provider: Any, event: Any) -> None:
    """Keep what the event that ended an answer, also a failed one, says it used."""
    if usage := event_field(event_field(event, "response"), "usage"):
        provider._last_usage = responses_usage(usage)
