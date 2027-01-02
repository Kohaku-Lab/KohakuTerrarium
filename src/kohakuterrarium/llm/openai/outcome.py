"""How one Chat Completions answer ended, and whether the turn may use it."""

from typing import Any

from kohakuterrarium.errors import LLMError
from kohakuterrarium.llm.openai.helpers import delta_field
from kohakuterrarium.llm.recovery.outcome import (
    context_window_filled,
    output_limit_reached,
    provider_declined,
)

# How GLM and DeepSeek name an ending; the others use the words of OpenAI.
_ENDINGS = {
    "sensitive": "content_filter",
    "network_error": "error",
    "insufficient_system_resource": "error",
}


class ReportedStreamError(LLMError):
    """An error that a provider reported inside an answer it had started."""

    reported = True

    def __init__(self, error: Any) -> None:
        self.body = error if isinstance(error, dict) else {}
        message = self.body.get("message")
        super().__init__(
            str(message or "The provider stopped this answer with an error.")
        )
        code = self.body.get("code")
        self.status_code = code if isinstance(code, int) else None


class ChatOutcome:
    """Collect the ending of an answer from its message, or from its chunks.

    Only values that a provider documents have an effect; an unknown or missing
    ``finish_reason`` leaves the answer as it is.
    """

    def __init__(self) -> None:
        self._finish = ""
        self._native = ""
        self._refusal = ""
        self._answered = False
        self._error: Any = None

    def consume(self, choice: Any, message: Any) -> None:
        """Read one choice and its ``message`` or ``delta``."""
        finish = delta_field(choice, "finish_reason")
        if isinstance(finish, str) and finish and self._finish != "content_filter":
            finish, detail = _split_filtered(finish)
            self._finish = _ENDINGS.get(finish, finish)
            self._native = _native_reason(choice) or detail
            if finish == "model_context_window_exceeded":
                self._finish, self._native = "length", finish
            self._error = delta_field(choice, "error")
            if self._finish == "error" and self._error is None:
                said = f"The service ended the answer: {finish}"
                self._error = {"message": said, "code": "service_unavailable"}
        refusal = delta_field(message, "refusal")
        if isinstance(refusal, str):
            self._refusal += refusal
        content = delta_field(message, "content")
        if isinstance(content, list):
            content = "".join(
                str(p.get("text") or "") for p in content if isinstance(p, dict)
            )
        text = content.strip() if isinstance(content, str) else content
        if text or delta_field(message, "tool_calls"):
            self._answered = True

    @property
    def cut(self) -> bool:
        """Whether the answer ended at a limit for its length."""
        return self._finish == "length"

    def ensure_usable(
        self, model: str, max_tokens: int | None = None, *, only_thought: bool = False
    ) -> None:
        """Raise unless the turn may use the text and tool calls of the answer.

        ``only_thought``: all its text was thinking.
        """
        if self._finish == "error":
            raise ReportedStreamError(self._error)
        if self._finish == "content_filter" or self._refusal.strip():
            filtered = self._finish == "content_filter"
            raise provider_declined(
                model,
                self._finish if filtered else "refusal",
                detail=self._native if filtered else "",
                explanation=self._refusal,
            )
        if self._finish != "length" or (self._answered and not only_thought):
            return
        if self._native == "model_context_window_exceeded":
            raise context_window_filled(model, self._native)
        raise output_limit_reached(model, self._finish, max_tokens)


def ensure_answered(response: Any) -> None:
    """Raise the error that a non-streaming body holds in place of an answer."""
    error = delta_field(response, "error")
    if isinstance(error, dict) and error and not response.choices:
        raise ReportedStreamError(error)


def _split_filtered(finish: str) -> tuple[str, str]:
    """Part Gemini's ``content_filter: SAFETY`` into the ending and its detail."""
    ending, _, detail = finish.partition(":")
    if ending.strip() == "content_filter":
        return "content_filter", detail.strip()
    return finish, ""


def _native_reason(choice: Any) -> str:
    """The upstream finish reason that OpenRouter and LiteLLM pass along."""
    fields = delta_field(choice, "provider_specific_fields")
    native = delta_field(choice, "native_finish_reason") or (
        fields.get("native_finish_reason") if isinstance(fields, dict) else None
    )
    return native if isinstance(native, str) else ""
