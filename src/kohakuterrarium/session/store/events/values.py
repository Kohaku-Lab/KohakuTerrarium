"""Private event-value iteration within a store-owned read operation (blocking)."""

from collections.abc import Iterator, Sequence
from typing import Any

from kohakuterrarium.session.vault.io import read_values
from kohakuterrarium.utils.progress import work_done

# Rows between two reports of how far a read is.
_COUNTED_AT = 4096


def _iter_event_rows(
    table: Any,
    keys: Sequence[Any],
    since_event_id: int | None = None,
    *,
    strict: bool = False,
) -> Iterator[tuple[Any, dict]]:
    """Read physical event rows, optionally refusing incomplete reads."""
    count = 0
    total = len(keys)
    for key, evt in read_values(table, keys, what="event", strict=strict):
        count += 1
        if not count % _COUNTED_AT:
            work_done(count, total)
        if strict and not isinstance(evt, dict):
            raise ValueError("Non-event payload in event table")
        if since_event_id is not None:
            eid = evt.get("event_id") if isinstance(evt, dict) else None
            if not isinstance(eid, int) or eid <= since_event_id:
                continue
        yield key, evt
    if strict and count != total:
        raise ValueError("Incomplete physical event read")
