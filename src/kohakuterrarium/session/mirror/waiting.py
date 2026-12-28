"""Events for the host's copy of a session, from their arrival until they are written."""

from collections import deque
from collections.abc import Iterable
from typing import Any

from kohakuterrarium.core.memory.team.board import keep_from_events
from kohakuterrarium.errors import SessionLockedError
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.lifecycle.alone import write_alone

# The agent, the type and the data of an event.
Event = tuple[str, str, dict[str, Any]]

# How many are written at once.
_WRITE_BATCH = 256


class WaitingEvents:
    """The events for one open store, in their order.

    Every event has a :meth:`write` of its own, which writes all that wait, up to a limit.
    Once one was refused, the store writes none of them any more. The store itself is
    not kept here: these events are filed weakly under it.
    """

    def __init__(self) -> None:
        self._events: deque[Event] = deque()
        self._refused = False

    def __len__(self) -> int:
        return len(self._events)

    def add(self, event: Event) -> None:
        self._events.append(event)

    def write(self, store: SessionStore, sender: str) -> None:
        """Write what waits into its ``store`` (requires blocking).

        The first ``sender`` that brought something is kept as the machine of the session.
        Raises :class:`SessionLockedError` when somebody else has the file open to write,
        or wrote there since this store counts its events.
        """
        if self._refused:
            raise SessionLockedError(f"Not written to {store.path}")
        if not self._events:
            return
        try:
            write_alone(store, self._write, store, sender)
        except SessionLockedError:
            self._refused = True
            raise

    def _write(self, store: SessionStore, sender: str) -> None:
        events = [self._events[at] for at in range(min(len(self), _WRITE_BATCH))]
        write_events(store, events, sender)
        for _ in events:
            self._events.popleft()

    def take_all(self) -> list[Event]:
        """What was not written, which does not wait here any more."""
        left = list(self._events)
        self._events.clear()
        return left


def write_events(store: SessionStore, events: Iterable[Event], sender: str) -> None:
    """Append events of ``sender``, for a caller that is the only writer of the file.

    Raises :class:`SessionLockedError` when the file has events that ``store`` does not
    count: a number is used once.
    """
    events = list(events)
    if any(map(store.is_behind, {agent for agent, *_ in events})):
        raise SessionLockedError(f"Somebody else has written to {store.path}")
    store.append_together(events)
    keep_from_events(store, [{**data, "type": kind} for _, kind, data in events])
    if sender:
        store.meta.setdefault("on_node", sender)


__all__ = ["Event", "WaitingEvents", "write_events"]
