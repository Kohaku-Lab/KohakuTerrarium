"""Finished Messages responses that hold nothing the turn may use."""

from typing import Any

from kohakuterrarium.errors import UnusableResponseError
from kohakuterrarium.llm.anthropic.format import block_to_dict
from kohakuterrarium.llm.recovery.outcome import (
    context_window_filled,
    declined_response,
    output_limit_reached,
)

TRUNCATED = {"max_tokens", "model_context_window_exceeded"}


def ensure_usable(
    stop_reason: str | None,
    stop_details: Any,
    blocks: list[dict[str, Any]],
    *,
    model: str,
    max_tokens: int,
) -> None:
    """Raise :class:`UnusableResponseError` unless the response can be used.

    A declined response and one that broke its schema are unusable even with text
    or complete tool calls in them; a truncated one only when it has neither.
    """
    match stop_reason:
        case "refusal":
            raise _declined(model, block_to_dict(stop_details))
        case "schema_enforcement_failed":
            raise UnusableResponseError(
                f"The output of {model} never matched the requested schema, so it "
                "was discarded. Sending the request again can succeed.",
                reason=stop_reason,
            )
    if stop_reason not in TRUNCATED or any(map(_answers, blocks)):
        return
    if stop_reason == "max_tokens":
        raise output_limit_reached(model, stop_reason, max_tokens)
    raise context_window_filled(model, stop_reason)


def _answers(block: dict[str, Any]) -> bool:
    kind = block.get("type")
    return kind == "tool_use" or (
        kind == "text" and bool(str(block.get("text") or "").strip())
    )


def _declined(model: str, details: dict[str, Any]) -> UnusableResponseError:
    category = str(details.get("category") or "")
    return declined_response(
        f"The safeguards of {model} declined this request",
        reason="refusal",
        label=category,
        category=category,
        explanation=str(details.get("explanation") or ""),
    )
