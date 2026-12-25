"""Helper functions for OpenAI-compatible providers."""

from collections.abc import Collection
from typing import Any

from kohakuterrarium.llm.base import NativeToolCall
from kohakuterrarium.llm.media.played import PART_TYPES
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

TOOL_CALL_EXTRA_KEY = "_kt_tool_call_extra"
_CACHED = ("cached_tokens", "prompt_cache_hit_tokens")


def extract_usage(usage: Any) -> dict[str, int | float]:
    """Extract KT's standard token-usage dict from SDK usage objects."""
    if not usage:
        return {}
    details = delta_field(usage, "prompt_tokens_details")
    prompt = _tokens(usage, "prompt_tokens")
    total = _tokens(usage, "total_tokens")
    # xAI and Gemini count reasoning in the total alone.
    completion = max(_tokens(usage, "completion_tokens"), total - prompt)
    # Kimi and DeepSeek have names of their own for what was in the cache.
    cached = _tokens(details, "cached_tokens") or next(
        filter(None, (_tokens(usage, name) for name in _CACHED)), 0
    )
    result = {
        "prompt_tokens": prompt,
        "completion_tokens": completion,
        "total_tokens": total or prompt + completion,
        "cached_tokens": cached,
        "cache_write_tokens": _tokens(details, "cache_write_tokens"),
    }
    if heard := _tokens(details, "audio_tokens"):
        result["audio_tokens"] = heard
    completion_details = delta_field(usage, "completion_tokens_details")
    reasoning = delta_field(completion_details, "reasoning_tokens")
    if reasoning is not None:
        result["reasoning_tokens"] = reasoning
    dollars = _reported_dollars(usage)
    if dollars is not None:
        result["cost_usd"] = dollars
    return result


def _tokens(holder: Any, name: str) -> int:
    count = delta_field(holder, name)
    return count if type(count) is int and count > 0 else 0


def _reported_dollars(usage: Any) -> float | None:
    """The dollars an endpoint such as OpenRouter says the request cost.

    With a key of the user's own, the maker bills its part (``cost_details``)
    beside what the endpoint takes.
    """
    dollars = delta_field(usage, "cost")
    if isinstance(dollars, bool) or not isinstance(dollars, (int, float)):
        return None
    if delta_field(usage, "is_byok") is True:
        details = delta_field(usage, "cost_details")
        upstream = delta_field(details, "upstream_inference_cost") if details else None
        if isinstance(upstream, (int, float)):
            dollars += upstream
    return float(dollars)


def delta_field(obj: Any, name: str) -> Any:
    """Fetch provider-specific fields off SDK objects or test dicts."""
    extra = getattr(obj, "model_extra", None)
    if isinstance(extra, dict) and name in extra:
        return extra[name]
    if isinstance(obj, dict):
        return obj.get(name)
    return getattr(obj, name, None)


def delta_field_present(obj: Any, name: str) -> bool:
    """Detect explicit field presence, including empty stateful reasoning values."""
    extra = getattr(obj, "model_extra", None)
    if isinstance(extra, dict) and name in extra:
        return True
    if isinstance(obj, dict):
        return name in obj
    fields_set = getattr(obj, "model_fields_set", None)
    if fields_set is not None and name in fields_set:
        return True
    return getattr(obj, name, None) is not None


def delta_thinks(delta: Any) -> bool:
    """Whether a piece of a streamed answer carries thinking."""
    fields = ("reasoning_content", "reasoning_details", "reasoning")
    return any(delta_field(delta, field) for field in fields)


def merge_reasoning_detail_stream(
    accumulator: list[dict[str, Any]],
    piece: dict[str, Any],
) -> None:
    """Merge streamed reasoning fragments by type and index for lossless replay."""
    if not isinstance(piece, dict):
        return
    idx = piece.get("index")
    ptype = piece.get("type")
    pid = piece.get("id")
    for existing in accumulator[-1:]:
        if (
            existing.get("index") == idx
            and existing.get("type") == ptype
            and (pid is None or existing.get("id") in (None, pid))
        ):
            for field in ("text", "thinking"):
                value = piece.get(field)
                if isinstance(value, str) and value:
                    existing[field] = (existing.get(field, "") or "") + value
                elif field in piece and field not in existing:
                    existing[field] = piece[field]
            for field in ("signature", "data"):
                value = piece.get(field)
                if value:
                    existing[field] = value
            for field in ("format", "id"):
                if field in piece and field not in existing:
                    existing[field] = piece[field]
            return
    # Copy new entries so later merges never mutate the provider-owned delta.
    accumulator.append(dict(piece))


def pack_reasoning_fields(
    text: str,
    details: list[Any],
    extra: dict[str, Any],
    *,
    include_text: bool = False,
    include_details: bool = False,
) -> dict[str, Any]:
    """Pack reasoning fields while preserving explicitly emitted empty values."""
    packed: dict[str, Any] = {}
    if include_text or text:
        packed["reasoning_content"] = text
    if include_details or details:
        packed["reasoning_details"] = details
    for k, v in (extra or {}).items():
        packed[k] = v
    return packed


_STATEFUL_ASSISTANT_FIELD_DEFAULTS: dict[str, Any] = {
    "reasoning_content": "",
    "reasoning_details": [],
    "reasoning": "",
}


def normalize_stateful_assistant_fields(
    messages: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Fill known stateful assistant fields after a conversation begins using them."""
    seen = {
        field
        for msg in messages
        if msg.get("role") == "assistant"
        for field in _STATEFUL_ASSISTANT_FIELD_DEFAULTS
        if field in msg
    }
    if not seen:
        return messages

    changed = False
    normalized: list[dict[str, Any]] = []
    for msg in messages:
        if msg.get("role") != "assistant":
            normalized.append(msg)
            continue
        missing = [field for field in seen if field not in msg]
        if not missing:
            normalized.append(msg)
            continue
        updated = dict(msg)
        for field in missing:
            default = _STATEFUL_ASSISTANT_FIELD_DEFAULTS[field]
            updated[field] = list(default) if isinstance(default, list) else default
        normalized.append(updated)
        changed = True
    return normalized if changed else messages


def tool_call_extra(tool_call: Any) -> dict[str, Any] | None:
    """Return a tool call's provider ``extra_content`` (Gemini thought signatures)."""
    value = delta_field(tool_call, "extra_content")
    return value if isinstance(value, dict) and value else None


def collect_tool_call_extra(calls: list[dict[str, Any]]) -> dict[str, Any]:
    """Map tool-call id to its ``extra_content`` for the assistant's round-trip state."""
    return {
        call["id"]: call["extra_content"]
        for call in calls
        if call.get("id") and call.get("extra_content")
    }


def restore_tool_call_extra(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Put each recorded ``extra_content`` back on its assistant tool call."""
    out: list[dict[str, Any]] = []
    changed = False
    for msg in messages:
        extra = msg.get(TOOL_CALL_EXTRA_KEY)
        if not isinstance(extra, dict) or not msg.get("tool_calls"):
            out.append(msg)
            continue
        calls = [
            (
                {**call, "extra_content": extra[call.get("id")]}
                if call.get("id") in extra
                else call
            )
            for call in msg["tool_calls"]
        ]
        out.append({**msg, "tool_calls": calls})
        changed = True
    return out if changed else messages


_IMAGES = ("image_url",)


def _split_tool_media(
    msg: dict[str, Any], types: Collection[str]
) -> tuple[dict[str, Any], list[dict]]:
    """Return a tool message without its parts of ``types``, and those parts."""
    content = msg.get("content")
    if msg.get("role") != "tool" or not isinstance(content, list):
        return msg, []
    moved = [p for p in content if isinstance(p, dict) and p.get("type") in types]
    if not moved:
        return msg, []
    what = "image" if types == _IMAGES else "recording"
    note = f"[{len(moved)} {what}(s) attached in the next user message]"
    left = [part for part in content if part not in moved]
    if any(isinstance(part, dict) and part.get("type") != "text" for part in left):
        return {**msg, "content": [*left, {"type": "text", "text": note}]}, moved
    texts = [part.get("text", "") for part in left if isinstance(part, dict)]
    text = "\n".join([*(t for t in texts if t.strip()), note])
    return {**msg, "content": text}, moved


def move_tool_result_images(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Carry tool-result images in a user message after each tool round."""
    return _move_tool_results(messages, _IMAGES)


def move_tool_result_recordings(
    messages: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """The same for sounds and videos, which no result of a tool may hold."""
    return _move_tool_results(messages, tuple(PART_TYPES))


def _move_tool_results(
    messages: list[dict[str, Any]], types: Collection[str]
) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    pending: list[dict] = []
    changed = False
    for msg in messages:
        if pending and msg.get("role") != "tool":
            out.append({"role": "user", "content": pending})
            pending = []
        stripped, moved = _split_tool_media(msg, types)
        out.append(stripped)
        if moved:
            changed = True
            what = "Image" if types == _IMAGES else "Recording"
            label = f"{what}(s) returned by tool call {msg.get('tool_call_id', '')}:"
            pending.extend([{"type": "text", "text": label}, *moved])
    if pending:
        out.append({"role": "user", "content": pending})
    return out if changed else messages


def tool_call_from_pending(call: dict[str, Any]) -> NativeToolCall:
    """Convert a streaming tool-call accumulator to a native call."""
    return NativeToolCall(
        id=call["id"],
        name=call["name"],
        arguments=call["arguments"],
    )


def tool_calls_from_message(tool_calls: Any) -> list[NativeToolCall]:
    """Convert SDK tool calls into framework-native calls."""
    return [
        NativeToolCall(
            id=tc.id,
            name=tc.function.name,
            arguments=tc.function.arguments,
        )
        for tc in tool_calls or []
    ]


def log_token_usage(usage: dict[str, int]) -> None:
    if usage:
        logger.info(
            "Token usage",
            prompt_tokens=usage.get("prompt_tokens", 0),
            completion_tokens=usage.get("completion_tokens", 0),
        )
