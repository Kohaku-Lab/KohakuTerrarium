"""Attach physical Store keys to Memory's ordinary event projection."""

from collections.abc import Iterator, Sequence
from typing import Any

from kohakuterrarium.session.memory.blocks import _anchor
from kohakuterrarium.session.store.events.values import _iter_event_rows
from kohakuterrarium.session.vault.io import key_text, scan_keys


class SourcedEvent(dict):
    """A Store event with its physical key."""

    def __init__(self, data: dict, source_ref: str):
        super().__init__(data)
        self.source_ref = source_ref


def _sourced(rows, *, strict: bool = False) -> list[dict]:
    sourced = []
    for key, event in rows:
        ref = key_text(key)
        if (
            not isinstance(ref, str)
            or (isinstance(key, bytes) and ref.encode("utf-8") != key)
            or not isinstance(event, dict)
        ):
            if strict:
                raise ValueError("Unrepresentable physical event row")
            sourced.append(event)
            continue
        sourced.append(SourcedEvent(event, ref))
    return sourced


def sourced_events(store, agent: str, *, strict: bool = False) -> list[dict]:
    """Read indexed events with physical provenance, independent of lineage proof."""
    return _sourced(store._event_rows(agent, strict=strict), strict=strict)


class EventTail(Sequence):
    """An agent's event list that has read only the events from ``offset`` on.

    Lengths, indexes and slices at or past ``offset`` are answered from the
    tail; anything earlier, and iteration, reads the whole list once.
    """

    def __init__(self, store, agent: str, offset: int, tail: list[dict]):
        self._store = store
        self._agent = agent
        self._offset = offset
        self._tail = tail
        self._all: list[dict] | None = None

    def _everything(self) -> list[dict]:
        if self._all is None:
            self._all = sourced_events(self._store, self._agent)
        return self._all

    def __len__(self) -> int:
        if self._all is not None:
            return len(self._all)
        return self._offset + len(self._tail)

    def __iter__(self) -> Iterator[dict]:
        return iter(self._everything())

    def __getitem__(self, index: Any) -> Any:
        if self._all is not None:
            return self._all[index]
        if isinstance(index, slice):
            start, stop, step = index.indices(len(self))
            if step == 1 and start >= self._offset:
                return self._tail[
                    start - self._offset : max(stop, start) - self._offset
                ]
            return self._everything()[index]
        position = index + len(self) if index < 0 else index
        if self._offset <= position < len(self):
            return self._tail[position - self._offset]
        return self._everything()[index]


def unindexed_events(
    store, agent: str, checkpoints: list[dict | None]
) -> Sequence[dict]:
    """An agent's events for an index update, reading no more than it needs.

    ``checkpoints`` are the saved index cursors that will be extended. While
    the event at the oldest cursor still matches its anchor, only that event
    and the ones after it are read; otherwise every event is.
    """
    counts = [(c or {}).get("count", 0) for c in checkpoints]
    if not counts or min(counts) <= 0:
        return sourced_events(store, agent)
    oldest = checkpoints[counts.index(min(counts))]
    offset = min(counts) - 1
    store._flush_events_cache()
    keys = scan_keys(store.events, f"{agent}:e")
    if offset >= len(keys):
        return sourced_events(store, agent)
    tail = _sourced(_iter_event_rows(store.events, keys[offset:]))
    if len(tail) != len(keys) - offset or _anchor(tail[0]) != oldest.get("anchor"):
        return sourced_events(store, agent)
    return EventTail(store, agent, offset, tail)
