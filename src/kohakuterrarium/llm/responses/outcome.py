"""How one Responses API answer ended, and whether the turn may use it."""

from typing import Any

from kohakuterrarium.errors import CutCallError
from kohakuterrarium.llm.recovery.outcome import (
    declined_reason,
    output_limit_reached,
    provider_declined,
)
from kohakuterrarium.llm.responses.wire import event_field


class ResponsesOutcome:
    """Collect refusals and output from the events of one answer.

    Only documented statuses, reasons and error codes have an effect; anything
    else is left to the caller.
    """

    def __init__(self) -> None:
        self._refusal = ""
        self._answered = False
        # Output index or item id -> name and arguments of a call that is not whole yet.
        self._open: dict[Any, tuple[str, list[str]]] = {}

    def consume(self, event: Any) -> None:
        """Read one stream event."""
        match event_field(event, "type"):
            case "response.refusal.delta":
                self._refusal += str(event_field(event, "delta") or "")
            case "response.output_text.delta":
                if str(event_field(event, "delta") or "").strip():
                    self._answered = True
            case "response.output_item.added":
                self._open_call(_key(event), event_field(event, "item"))
            case "response.function_call_arguments.delta":
                if (call := self._open.get(_key(event))) is not None:
                    call[1].append(str(event_field(event, "delta") or ""))
            case "response.output_item.done":
                item = event_field(event, "item")
                self._open.pop(_key(event), None)
                if event_field(item, "status") == "incomplete":
                    self._open_call(_key(event), item)
                self._read_item(item)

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
            if reason == "max_output_tokens" and self._open and not self._refusal:
                name, pieces = list(self._open.values())[-1]
                raise CutCallError(model, reason, name, "".join(pieces))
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

    def _open_call(self, key: Any, item: Any) -> None:
        if event_field(item, "type") in ("function_call", "custom_tool_call"):
            written = event_field(item, "arguments") or event_field(item, "input")
            name = str(event_field(item, "name") or "")
            self._open[key] = (name, [str(written or "")])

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


def _key(event: Any) -> Any:
    """What the events of one output item have in common."""
    index = event_field(event, "output_index")
    if index is not None:
        return index
    return event_field(event, "item_id") or event_field(
        event_field(event, "item"), "id"
    )
