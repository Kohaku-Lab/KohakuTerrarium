"""Identity-aware accumulation of OpenAI-compatible streamed tool calls."""

import json
from copy import deepcopy
from typing import Any

from kohakuterrarium.llm.openai.helpers import delta_field, tool_call_extra


class ToolCallAccumulator:
    """Collect calls by ID, with index and positional aliases for continuations."""

    def __init__(self) -> None:
        self.calls: dict[int, dict[str, Any]] = {}
        self._ids: dict[str, int] = {}
        self._indexes: dict[int, set[int]] = {}
        self._positions: dict[int, int] = {}
        self._last: int | None = None

    def append(self, delta: Any, position: int, batch_size: int) -> int:
        """Append a delta and return its stable, response-local call slot."""
        call_id = delta_field(delta, "id") or ""
        index = delta_field(delta, "index")
        slot = self._ids.get(call_id) if call_id else None
        if slot is not None and self._is_another(slot, index, delta):
            slot = None
        if slot is None and call_id not in self._ids:
            candidate = self._candidate(index, position, batch_size, call_id, delta)
            if candidate is not None:
                existing_id = self.calls[candidate]["id"]
                if not call_id or not existing_id:
                    slot = candidate
        if slot is None:
            slot = len(self.calls)
            self.calls[slot] = {"id": "", "name": "", "arguments": ""}
        call = self.calls[slot]
        if call_id:
            call["id"] = call_id
            self._ids[call_id] = slot
        if index is not None:
            self._indexes.setdefault(index, set()).add(slot)
        if batch_size > 1:
            self._positions[position] = slot
        self._last = slot
        extra = tool_call_extra(delta)
        if extra:
            _merge_extra(call.setdefault("extra_content", {}), extra)
        function = delta_field(delta, "function")
        if function is not None:
            name = delta_field(function, "name")
            if name:
                call["name"] = name
            call["arguments"] += _arguments(function)
        return slot

    def _is_another(self, slot: int, index: int | None, delta: Any) -> bool:
        """Whether a delta with the id of ``slot`` begins a second call of that id."""
        if index is None or slot in self._indexes.get(index, ()):
            return False
        call = self.calls[slot]
        named = delta_field(delta_field(delta, "function"), "name")
        return bool(
            named
            and call["name"]
            and any(slot in slots for slots in self._indexes.values())
            and (not call["arguments"] or _complete(call))
        )

    def _follows(self, slot: int, delta: Any) -> bool:
        """Whether a delta is a whole call after the whole call in ``slot``."""
        function = delta_field(delta, "function")
        named = function is not None and delta_field(function, "name")
        told = {"arguments": _arguments(function)}
        return bool(named) and _complete(self.calls[slot]) and _complete(told)

    def _candidate(
        self,
        index: int | None,
        position: int,
        batch_size: int,
        call_id: str,
        delta: Any,
    ) -> int | None:
        slots = (
            self._indexes.get(index, set()) if index is not None else set(self.calls)
        )
        if index is not None and len(slots) <= 1:
            only = next(iter(slots), None)
            whole = only is not None and not call_id and self._follows(only, delta)
            return None if whole else only
        if batch_size > 1:
            candidate = self._positions.get(position)
            return candidate if candidate in slots else None
        if call_id:
            return None
        unfinished = [slot for slot in slots if not _complete(self.calls[slot])]
        if len(unfinished) > 1:
            raise ValueError(
                "Ambiguous tool-call delta: no unique ID, index or position"
            )
        if unfinished:
            return unfinished[0]
        return self._last if self._last in slots else None


def _arguments(function: Any) -> str:
    """The arguments of a piece as text; a few servers send the object itself."""
    given = delta_field(function, "arguments") if function is not None else None
    if isinstance(given, (dict, list)):
        return json.dumps(given, ensure_ascii=False)
    return given if isinstance(given, str) else ""


def _complete(call: dict[str, Any]) -> bool:
    try:
        json.loads(call["arguments"])
    except json.JSONDecodeError:
        return False
    return True


def _merge_extra(target: dict[str, Any], extra: dict[str, Any]) -> None:
    for key, value in extra.items():
        if isinstance(target.get(key), dict) and isinstance(value, dict):
            _merge_extra(target[key], value)
        else:
            target[key] = deepcopy(value)
