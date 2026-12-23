"""Tool-call arguments of a Responses stream while they are written."""

from typing import Any

from kohakuterrarium.llm.responses.ws_recovery import event_field
from kohakuterrarium.llm.stream.tool_progress import ToolCallProgress


class ResponsesCallProgress:
    """Report the function calls of one response from its stream events."""

    def __init__(self, progress: ToolCallProgress | None = None) -> None:
        self._progress = progress or ToolCallProgress()
        # Output index -> [name, characters so far, pieces]
        self._calls: dict[int, list[Any]] = {}

    async def consume(self, event: Any) -> None:
        """Take one stream event; events about anything else are ignored."""
        kind = event_field(event, "type")
        slot = event_field(event, "output_index")
        if not isinstance(slot, int):
            return
        if kind == "response.output_item.added":
            item = event_field(event, "item")
            if event_field(item, "type") != "function_call":
                return
            started = event_field(item, "arguments") or ""
            name = event_field(item, "name") or ""
            self._calls[slot] = [name, len(started), [started]]
        elif kind == "response.function_call_arguments.delta" and slot in self._calls:
            piece = event_field(event, "delta") or ""
            self._calls[slot][1] += len(piece)
            self._calls[slot][2].append(piece)
        else:
            return
        name, chars, pieces = self._calls[slot]
        await self._progress.update(slot, name, chars, lambda: "".join(pieces))
