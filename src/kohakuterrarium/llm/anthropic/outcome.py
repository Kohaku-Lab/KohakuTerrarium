"""Finished Messages responses that hold nothing the turn may use."""

from typing import Any

from kohakuterrarium.errors import UnusableResponseError
from kohakuterrarium.llm.anthropic.format import block_to_dict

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
        message = (
            f"{model} used its whole output limit of {max_tokens} tokens before it "
            "wrote an answer. Raise that limit, or lower the reasoning effort."
        )
    else:
        message = f"{model} filled its context window before it wrote an answer."
    raise UnusableResponseError(
        message,
        reason=stop_reason,
        context_overflow=stop_reason == "model_context_window_exceeded",
    )


def _answers(block: dict[str, Any]) -> bool:
    kind = block.get("type")
    return kind == "tool_use" or (
        kind == "text" and bool(str(block.get("text") or "").strip())
    )


def _declined(model: str, details: dict[str, Any]) -> UnusableResponseError:
    category = str(details.get("category") or "")
    explanation = str(details.get("explanation") or "").strip()
    message = f"The safeguards of {model} declined this request"
    message += f" ({category})." if category else "."
    if explanation:
        message += f" {explanation}"
    message += (
        " The same request is usually declined again: edit the message, or switch "
        "to another model."
    )
    return UnusableResponseError(message, reason="refusal", category=category)
