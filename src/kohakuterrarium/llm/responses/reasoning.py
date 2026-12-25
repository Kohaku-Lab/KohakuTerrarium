"""Shared Responses-API reasoning and text event collection.

Both Codex and the OpenAI-compatible WebSocket path speak the Responses
API; keep their stream handling in one place.
"""

from typing import Any

from kohakuterrarium.llm.responses.messages import MESSAGE_PHASES, ResponsesMessages
from kohakuterrarium.llm.responses.sealed import SEALED_REASONING, OutputLayout
from kohakuterrarium.llm.responses.wire import event_field
from kohakuterrarium.llm.stream.segments import TurnSegmentsBuilder
from kohakuterrarium.llm.stream.signs import Sign, tell_sign


def _parts_text(parts: Any) -> str:
    """Join Responses reasoning content/summary parts into plain text."""
    if parts is None:
        return ""
    if isinstance(parts, str):
        return parts
    if isinstance(parts, dict):
        parts = [parts]
    if not isinstance(parts, list):
        return ""
    pieces: list[str] = []
    for part in parts:
        if isinstance(part, dict):
            value = part.get("text") or part.get("content") or ""
        else:
            value = getattr(part, "text", None) or getattr(part, "content", None) or ""
        if isinstance(value, str) and value:
            pieces.append(value)
    return "\n".join(pieces)


def _join(existing: str, addition: str) -> str:
    return "\n".join(part for part in (existing, addition) if part)


class ResponsesReasoningCollector:
    """Accumulate the reasoning and the visible text of one Responses answer."""

    def __init__(self) -> None:
        self._text_by_item: dict[str | None, str] = {}
        self.summary = ""
        self.segments = TurnSegmentsBuilder()
        self._messages = ResponsesMessages()
        self._layout = OutputLayout()
        self._seen_reasoning_item_ids: set[str] = set()

    @property
    def text(self) -> str:
        return "\n".join(self._text_by_item.values())

    def consume(self, event: Any) -> None:
        """Fold one Responses stream event into the collector."""
        self._messages.consume(event)
        self._layout.consume(event)
        match getattr(event, "type", ""):
            case "response.output_item.added":
                if event_field(event_field(event, "item"), "type") == "reasoning":
                    tell_sign(Sign.THINKS)
            case "response.reasoning_text.delta":
                piece = getattr(event, "delta", None)
                tell_sign(Sign.THINKS)
                if isinstance(piece, str):
                    item_id = getattr(event, "item_id", None)
                    self._text_by_item[item_id] = (
                        self._text_by_item.get(item_id, "") + piece
                    )
                    self.segments.append_reasoning(
                        piece,
                        source="responses_text",
                        key=getattr(event, "item_id", None),
                    )
            case "response.reasoning_summary_text.delta":
                piece = getattr(event, "delta", None)
                tell_sign(Sign.THINKS)
                if isinstance(piece, str):
                    self.summary += piece
                    self.segments.append_reasoning(
                        piece,
                        source="responses_summary",
                        key=getattr(event, "item_id", None),
                    )
            case "response.reasoning_text.done":
                piece = getattr(event, "text", None) or getattr(event, "delta", None)
                if isinstance(piece, str) and piece:
                    self._text_by_item[getattr(event, "item_id", None)] = piece
                    self.segments.replace_reasoning(
                        piece,
                        source="responses_text",
                        key=getattr(event, "item_id", None),
                    )
                    item_id = getattr(event, "item_id", None)
                    if isinstance(item_id, str) and item_id:
                        self._seen_reasoning_item_ids.add(item_id)
            case "response.reasoning_summary_text.done":
                piece = getattr(event, "text", None) or getattr(event, "delta", None)
                if isinstance(piece, str) and piece:
                    self.summary = piece
                    self.segments.replace_reasoning(
                        piece,
                        source="responses_summary",
                        key=getattr(event, "item_id", None),
                    )
                    item_id = getattr(event, "item_id", None)
                    if isinstance(item_id, str) and item_id:
                        self._seen_reasoning_item_ids.add(item_id)
            case "response.output_item.done":
                item = getattr(event, "item", None)
                if getattr(item, "type", "") == "reasoning":
                    self.consume_item(item)

    def consume_item(self, item: Any) -> None:
        """Fold a completed ``reasoning`` output item into the collector."""
        item_id = getattr(item, "id", None)
        seen = item_id in self._seen_reasoning_item_ids
        if isinstance(item_id, str) and item_id:
            self._seen_reasoning_item_ids.add(item_id)
        summary = _parts_text(getattr(item, "summary", None))
        content = _parts_text(getattr(item, "content", None))
        if summary and not seen:
            self.summary = _join(self.summary, summary)
            self.segments.append_reasoning(
                summary, source="responses_summary", key=getattr(item, "id", None)
            )
        if content:
            if isinstance(item_id, str) and item_id:
                self._text_by_item[item_id] = content
                self.segments.replace_reasoning(
                    content, source="responses_text", key=item_id
                )
            else:
                self._text_by_item[None] = _join(
                    self._text_by_item.get(None, ""), content
                )
                self.segments.append_reasoning(content, source="responses_text")

    def consume_output_text(self, event: Any) -> str:
        """Record a text delta in its arrival position; return what to show."""
        piece = self._messages.read(event)
        self.segments.append_text(piece)
        return piece

    def consume_function_call(self, call_id: str) -> None:
        """Record a tool-call reference in its arrival position."""
        if call_id:
            self.segments.append_tool_call_ref(call_id)

    def fields(self) -> dict[str, Any]:
        """Return non-empty extra fields for conversation persistence."""
        packed: dict[str, Any] = {}
        if self.text:
            packed["reasoning_content"] = self.text
        if self.summary:
            packed["reasoning_summary"] = self.summary
        if phases := self._messages.phases():
            packed[MESSAGE_PHASES] = phases
        if layout := self._layout.items():
            packed[SEALED_REASONING] = layout
        return self.segments.inject_into(packed)
