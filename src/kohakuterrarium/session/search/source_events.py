"""Recorded events as the history index reads them, with their physical keys."""

from collections.abc import Sequence
from typing import Any

from kohakuterrarium.session.store.events.paths import share_branch_paths
from kohakuterrarium.session.store.events.values import _iter_event_rows
from kohakuterrarium.session.vault.io import key_text


class SourcedEvent(dict):
    """A Store event with its physical key."""

    def __init__(self, data: dict, source_ref: str):
        super().__init__(data)
        self.source_ref = source_ref


def _sourced(key: Any, event: Any, *, strict: bool = False) -> Any:
    ref = key_text(key)
    if (
        not isinstance(ref, str)
        or (isinstance(key, bytes) and ref.encode("utf-8") != key)
        or not isinstance(event, dict)
    ):
        if strict:
            raise ValueError("Unrepresentable physical event row")
        return event
    return SourcedEvent(event, ref)


def sourced_events(store, agent: str, *, strict: bool = False) -> list[dict]:
    """Read indexed events with physical provenance, independent of lineage proof."""
    rows = store._event_rows(agent, strict=strict)
    return [_sourced(key, event, strict=strict) for key, event in rows]


class ListedEvents:
    """An agent's events given as one list."""

    def __init__(self, events: Sequence[dict]) -> None:
        self._events = events
        self.sourced = all(getattr(event, "source_ref", "") for event in events)

    def __len__(self) -> int:
        return len(self._events)

    def read(self, start: int, stop: int) -> list[dict]:
        """The events at positions ``start`` to ``stop``."""
        return list(self._events[start:stop])

    def look_again(self) -> None:
        """A list does not grow."""


class StoredEvents:
    """An agent's events in a session store, read a range at a time.

    A position counts the agent's event keys. A row that cannot be read keeps
    its position as an empty event.
    """

    sourced = True

    def __init__(self, store: Any, agent: str) -> None:
        self._store = store
        self._agent = agent
        self._count = store.event_count(agent)
        # How many of them are another creature's, under whose name they are indexed.
        self.shared = store.shared_count(agent)

    def __len__(self) -> int:
        return self._count

    def look_again(self) -> None:
        """Count events that another process has recorded since."""
        self._count = self._store.event_count(self._agent, rescan=True)

    def read(self, start: int, stop: int) -> list[dict]:
        """The events at positions ``start`` to ``stop``."""
        keys = self._store.event_keys(self._agent, start, min(stop, self._count))
        found = {
            key_text(key): event
            for key, event in _iter_event_rows(self._store.events, keys)
            if isinstance(event, dict)
        }
        rows = share_branch_paths(found.get(key, {}) for key in keys)
        return [_sourced(key, event) for key, event in zip(keys, rows)]
