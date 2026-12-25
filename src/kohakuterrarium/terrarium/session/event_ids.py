"""Translate event ids between a session store and the copy of its log."""

from bisect import bisect_left, bisect_right
from typing import Any


def _is_id(value: Any) -> bool:
    return type(value) is int


class EventIdMap:
    """Source event id → destination event id for one copied agent log."""

    def __init__(self) -> None:
        self._ids: dict[int, int] = {}
        self._order: list[int] = []
        # True while both id sequences rise together.
        self._rising = True

    def __len__(self) -> int:
        return len(self._ids)

    def add(self, source: Any, destination: int) -> None:
        """Record where one copied event landed."""
        if not _is_id(source):
            return
        if self._order:
            last = self._order[-1]
            if source <= last or destination <= self._ids[last]:
                self._rising = False
        self._ids[source] = destination
        self._order.append(source)

    def up_to(self, event_id: int) -> "EventIdMap":
        """The part for the source events with an id of at most ``event_id``."""
        found = EventIdMap()
        for source in self._order:
            if source <= event_id:
                found.add(source, self._ids[source])
        return found

    def exact(self, event_id: Any) -> int | None:
        """The copy of one event, or None when it was not copied."""
        return self._ids.get(event_id) if _is_id(event_id) else None

    def span(self, first: int, last: int) -> tuple[int, int] | None:
        """Destination bounds of the copied events with ids in ``first..last``."""
        self._sort()
        low, high = bisect_left(self._order, first), bisect_right(self._order, last)
        if low >= high:
            return None
        if self._rising:
            return self._ids[self._order[low]], self._ids[self._order[high - 1]]
        found = [self._ids[source] for source in self._order[low:high]]
        return min(found), max(found)

    def through(self, event_id: int) -> int:
        """The newest copied event at or below ``event_id``; 0 when there is none."""
        self._sort()
        if not self._order:
            return 0
        found = self.span(min(self._order[0], event_id), event_id)
        return found[1] if found is not None else 0

    def _sort(self) -> None:
        if not self._rising:
            self._order = sorted(self._ids)


def remap_references(record: dict, ids: EventIdMap) -> dict:
    """Copy an event or message metadata with its event references translated.

    References to events that were not copied are dropped, so they cannot name
    an unrelated destination event.
    """
    copied = dict(record)
    if copied.get("type") == "assistant_message" and "round_start_event_id" in copied:
        copied["round_start_event_id"] = ids.exact(copied["round_start_event_id"])
    first, last = (
        copied.get("replaced_from_event_id"),
        copied.get("replaced_to_event_id"),
    )
    if _is_id(first) and _is_id(last):
        # An empty range covers nothing; null would mean "unknown".
        found = ids.span(first, last) or (0, 0)
        copied["replaced_from_event_id"], copied["replaced_to_event_id"] = found
    if isinstance(copied.get("compact_result_event_ids"), (list, tuple)):
        copied["compact_result_event_ids"] = sorted(
            found
            for item in copied["compact_result_event_ids"]
            if (found := ids.exact(item)) is not None
        )
    if "result_event_id" in copied:
        found = ids.exact(copied["result_event_id"])
        if found is None:
            del copied["result_event_id"]
        else:
            copied["result_event_id"] = found
    return copied


def remap_messages(messages: Any, ids: EventIdMap) -> Any:
    """Copy saved conversation messages with their metadata references translated."""
    if not isinstance(messages, list):
        return messages
    return [
        (
            {**message, "metadata": remap_references(message["metadata"], ids)}
            if isinstance(message, dict) and isinstance(message.get("metadata"), dict)
            else message
        )
        for message in messages
    ]


def _remap_through(record: dict, field: str, ids: EventIdMap) -> None:
    if _is_id(record.get(field)):
        record[field] = ids.through(record[field])


def remap_checkpoint(record: Any, ids: EventIdMap) -> Any:
    """Copy one branch checkpoint or snapshot tag into the destination id space."""
    if not isinstance(record, dict):
        return record
    copied = dict(record)
    _remap_through(copied, "watermark", ids)
    _remap_through(copied, "context_cutoff_event_id", ids)
    if "messages" in copied:
        copied["messages"] = remap_messages(copied["messages"], ids)
    return copied


def remap_state(suffix: str, value: Any, ids: EventIdMap) -> Any:
    """Translate the agent state stored under ``<agent>:<suffix>``."""
    match suffix:
        case "snapshot_event_id":
            return ids.through(value) if _is_id(value) else value
        case "snapshot_branch":
            return remap_checkpoint(value, ids)
        case _:
            return value
