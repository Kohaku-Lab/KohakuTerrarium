"""Tool-call arguments of a Responses stream while they are written."""

from typing import Any

from kohakuterrarium.llm.responses.ws_recovery import event_field
from kohakuterrarium.llm.stream.tool_progress import ToolCallProgress


class ResponsesCallProgress:
    """Report the function calls of one response from its stream events."""

    def __init__(self, progress: ToolCallProgress | None = None) -> None:
        self._progress = progress or ToolCallProgress()
        # Output index or item id -> [slot, name, characters so far, pieces]
        self._calls: dict[int | str, list[Any]] = {}

    async def consume(self, event: Any) -> None:
        """Take one stream event; events about anything else are ignored."""
        kind = event_field(event, "type")
        key = event_field(event, "output_index")
        if kind == "response.output_item.added":
            item = event_field(event, "item")
            if event_field(item, "type") != "function_call":
                return
            if key is None:
                key = event_field(item, "id")
            if key is None:
                return
            started = event_field(item, "arguments") or ""
            name = event_field(item, "name") or ""
            slot = key if isinstance(key, int) else len(self._calls)
            if key in self._calls:
                slot = self._calls[key][0]
            self._calls[key] = [slot, name, len(started), [started]]
        elif kind == "response.function_call_arguments.delta":
            if key is None:
                key = event_field(event, "item_id")
            if key not in self._calls:
                return
            piece = event_field(event, "delta") or ""
            self._calls[key][2] += len(piece)
            self._calls[key][3].append(piece)
        else:
            return
        slot, name, chars, pieces = self._calls[key]
        await self._progress.update(slot, name, chars, lambda: "".join(pieces))
