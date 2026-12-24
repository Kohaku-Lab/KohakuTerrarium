"""Requests whose replayed thinking blocks no longer match their conversation."""

from typing import Any

from kohakuterrarium.llm.anthropic.models import THINKING_OFF_TYPES

BINDING_BETA = "thinking-binding-controls-2026-08-01"
BINDING_REFUSAL = "bound to a different conversation"
BETA_HEADER = "anthropic-beta"
THINKING_BLOCK_TYPES = {"thinking", "redacted_thinking"}


def is_binding_refusal(exc: BaseException) -> bool:
    """Whether the API rejected a thinking block bound to a different conversation."""
    return getattr(exc, "status_code", None) == 400 and BINDING_REFUSAL in str(exc)


def tolerate_stale_thinking(
    create_kwargs: dict[str, Any], default_headers: dict[str, str]
) -> dict[str, Any]:
    """Return request arguments the API accepts despite stale thinking blocks.

    With thinking on, the API is asked to drop the blocks that fail its check.
    With thinking off it refuses that setting, so no thinking block is replayed.
    An explicit ``block_binding`` choice is left as configured.
    """
    thinking = create_kwargs.get("thinking") or {"type": "adaptive"}
    if thinking.get("type") in THINKING_OFF_TYPES:
        return {
            **create_kwargs,
            "messages": _without_thinking(create_kwargs["messages"]),
        }
    if "block_binding" in thinking:
        return create_kwargs
    return {
        **with_beta(create_kwargs, default_headers, BINDING_BETA),
        "thinking": {
            **thinking,
            "block_binding": {"prefix_mismatch_behavior": "drop_block"},
        },
    }


def with_beta(
    create_kwargs: dict[str, Any], default_headers: dict[str, str], beta: str
) -> dict[str, Any]:
    """Request arguments that also name ``beta`` in the header of beta features."""
    headers = dict(create_kwargs.get("extra_headers") or {})
    merged = {k.lower(): v for k, v in {**default_headers, **headers}.items()}
    headers = {k: v for k, v in headers.items() if k.lower() != BETA_HEADER}
    headers[BETA_HEADER] = ",".join(filter(None, (merged.get(BETA_HEADER), beta)))
    return {**create_kwargs, "extra_headers": headers}


def _without_thinking(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    for message in messages:
        content = message.get("content")
        if message.get("role") == "assistant" and isinstance(content, list):
            content = [
                block
                for block in content
                if block.get("type") not in THINKING_BLOCK_TYPES
            ]
            if not content:
                continue
            message = {**message, "content": content}
        result.append(message)
    return result
