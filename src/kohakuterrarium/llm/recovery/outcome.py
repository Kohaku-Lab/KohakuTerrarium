"""Errors for answers and rejections that leave a turn nothing it may use."""

from kohakuterrarium.errors import CutThoughtError, UnusableResponseError
from kohakuterrarium.llm.recovery.errors import error_payload

# Error codes that OpenAI and Azure OpenAI document for a policy decision.
DECLINED_CODES = frozenset(
    {
        "bio_policy",
        "content_filter",
        "cyber_policy",
        "image_content_policy_violation",
        "misalignment_policy_violation",
    }
)
# OpenRouter's ``error_type`` values for a policy decision.
DECLINED_ERROR_TYPES = frozenset({"content_policy_violation", "refusal"})


def declined_response(
    lead: str,
    *,
    reason: str,
    label: str = "",
    category: str = "",
    explanation: str = "",
    keep_text: bool = False,
) -> UnusableResponseError:
    """Build the error for a declined request: who declined it, why, what helps."""
    message = f"{lead} ({label})." if label else f"{lead}."
    if explanation := explanation.strip():
        message += f" {explanation}"
    message += (
        " The same request is usually declined again: edit the message, or switch "
        "to another model."
    )
    return UnusableResponseError(
        message,
        reason=reason,
        category=category,
        keep_text=keep_text,
        declined=True,
    )


def provider_declined(
    model: str, reason: str, *, detail: str = "", explanation: str = ""
) -> UnusableResponseError:
    """A request to ``model`` that its provider, or a filter of it, declined."""
    label = ", ".join(dict.fromkeys(filter(None, (reason, detail))))
    return declined_response(
        f"The provider declined this request to {model}",
        reason=reason,
        label=label,
        explanation=explanation,
        keep_text=True,
    )


def output_limit_reached(
    model: str, reason: str, max_tokens: int | None = None
) -> CutThoughtError:
    """An answer that spent the output limit before any text or tool call."""
    limit = f" of {max_tokens} tokens" if max_tokens else ""
    return CutThoughtError(
        f"{model} used its whole output limit{limit} before it wrote an answer. "
        "Raise that limit, or lower the reasoning effort.",
        reason=reason,
    )


def context_window_filled(model: str, reason: str) -> UnusableResponseError:
    """An answer that ran out of context window before any text or tool call."""
    return UnusableResponseError(
        f"{model} filled its context window before it wrote an answer.",
        reason=reason,
        context_overflow=True,
    )


def declined_by_error(exc: BaseException, model: str) -> UnusableResponseError | None:
    """Read a documented policy decision out of a provider error, if it is one."""
    payload = error_payload(exc)
    metadata = payload.get("metadata")
    error_type = metadata.get("error_type") if isinstance(metadata, dict) else None
    reason = declined_reason(payload.get("code"), error_type)
    if not reason:
        return None
    return provider_declined(
        model, reason, explanation=str(payload.get("message") or "")
    )


def declined_reason(code: object, error_type: object) -> str:
    """The documented policy value among an error's code and type, or ``""``."""
    if isinstance(error_type, str) and error_type in DECLINED_ERROR_TYPES:
        return error_type
    return code if isinstance(code, str) and code in DECLINED_CODES else ""
