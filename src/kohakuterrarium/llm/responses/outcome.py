"""How one Responses API answer ended, and whether the turn may use it."""

from typing import Any

from kohakuterrarium.llm.recovery.outcome import (
    declined_reason,
    output_limit_reached,
    provider_declined,
)
from kohakuterrarium.llm.responses.ws_recovery import event_field


class ResponsesOutcome:
    """Collect refusals and output from the events of one answer.

    Only documented statuses, reasons and error codes have an effect; anything
    else is left to the caller.
    """

    def __init__(self) -> None:
        self._refusal = ""
        self._answered = False

    def consume(self, event: Any) -> None:
        """Read one stream event."""
        match event_field(event, "type"):
            case "response.refusal.delta":
                self._refusal += str(event_field(event, "delta") or "")
            case "response.output_text.delta":
                if str(event_field(event, "delta") or "").strip():
                    self._answered = True
            case "response.output_item.done":
                self._read_item(event_field(event, "item"))

    def ensure_usable(
        self, event: Any, model: str, max_tokens: int | None = None
    ) -> None:
        """Raise when the event that ended the answer leaves nothing to use."""
        kind = event_field(event, "type")
        response = event_field(event, "response")
        output = event_field(response, "output")
        for item in output if isinstance(output, list) else []:
            self._read_item(item)
        status = event_field(response, "status")
        reason = explanation = ""
        if kind == "response.incomplete" or status == "incomplete":
            details = event_field(response, "incomplete_details")
            reason = event_field(details, "reason")
            if reason == "max_output_tokens" and not (self._refusal or self._answered):
                raise output_limit_reached(model, reason, max_tokens)
            reason = reason if reason == "content_filter" else ""
        elif kind in ("response.failed", "error") or status == "failed":
            error = event_field(response, "error") or event_field(event, "error")
            error = error or event
            reason = declined_reason(
                event_field(error, "code"),
                event_field(response, "error_type") or event_field(event, "error_type"),
            )
            explanation = str(event_field(error, "message") or "")
        if reason or self._refusal.strip():
            raise provider_declined(
                model,
                reason or "refusal",
                explanation=self._refusal.strip() or explanation,
            )

    def _read_item(self, item: Any) -> None:
        match event_field(item, "type"):
            case "message":
                content = event_field(item, "content")
                parts = content if isinstance(content, list) else []
                refusals = [
                    str(event_field(part, "refusal") or "")
                    for part in parts
                    if event_field(part, "type") == "refusal"
                ]
                self._refusal = "\n".join(filter(None, refusals)) or self._refusal
            case "function_call" | "custom_tool_call" | "image_generation_call":
                self._answered = True
