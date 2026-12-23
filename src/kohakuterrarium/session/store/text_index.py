"""Keyword search over one open store, for ``SessionStore.search``."""

import threading
from collections.abc import Iterator
from typing import Any

from kohakuvault import TextVault

from kohakuterrarium.core.memory.model import CHANGED_EVENT
from kohakuterrarium.session.store.events.carried import is_carried
from kohakuterrarium.session.vault.handles import dispose
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# Shorter texts are not indexed.
MIN_CHARS = 11
# Events or messages read, and rows inserted, at a time.
STEP = 512

Row = tuple[str, dict[str, Any]]


def event_row(key: str, namespace: str, event: dict) -> Row | None:
    """The searchable text of an event and what a hit tells about it.

    A changed note is no message, so its text is left to the memory.
    """
    if event.get("type") == CHANGED_EVENT:
        return None
    text = event.get("content") or event.get("output") or event.get("text") or ""
    if not isinstance(text, str) or len(text) < MIN_CHARS or is_carried(event):
        return None
    return text, {
        "event_key": key,
        "agent": namespace,
        "type": event.get("type"),
        "event_id": event.get("event_id"),
    }


def message_row(key: str, channel: str, message: Any) -> Row | None:
    """The searchable text of a channel message and what a hit tells about it."""
    text = message.get("content", "") if isinstance(message, dict) else ""
    if not isinstance(text, str) or len(text) < MIN_CHARS:
        return None
    return text, {
        "channel_key": key,
        "channel": channel,
        "sender": message.get("sender", ""),
        "type": "channel",
    }


class TextIndex:
    """An index in memory; each search first adds what was recorded since the last."""

    def __init__(self, store: Any) -> None:
        self._store = store
        self._lock = threading.Lock()
        self._fts: TextVault | None = None
        # The next sequence to index, per event namespace and per channel.
        self._events: dict[str, int] = {}
        self._channels: dict[str, int] = {}

    def search(self, query: str, k: int) -> list[dict]:
        """The ``k`` best hits as ``{doc_id, score, meta}``."""
        with self._lock:
            if self._fts is None:
                self._fts = TextVault(":memory:", table="fts")
                self._fts.enable_auto_pack()
            self._extend(self._fts)
            hits = self._fts.search(query, k=k)
        return [{"doc_id": i, "score": score, "meta": meta} for i, score, meta in hits]

    def close(self) -> None:
        with self._lock:
            fts, self._fts = self._fts, None
            self._events.clear()
            self._channels.clear()
        if fts is not None:
            dispose(fts)

    def _extend(self, fts: TextVault) -> None:
        for done, name, start, end, read in self._pending():
            for at in range(start, end, STEP):
                stop = min(at + STEP, end)
                rows = [row for row in read(name, at, stop) if row is not None]
                if rows:
                    fts.insert_many(rows)
                done[name] = stop

    def _pending(self) -> Iterator[tuple]:
        """What is recorded and not indexed: where to note it, name, range, reader."""
        for done, ends, read in (
            (self._events, self._store.event_ends(), self._event_rows),
            (self._channels, self._store.channel_ends(), self._message_rows),
        ):
            for name, end in ends.items():
                yield done, name, done.get(name, 0), end, read

    def _event_rows(self, name: str, start: int, stop: int) -> list[Row | None]:
        events = self._store.get_events_at_seqs(name, range(start, stop))
        return [event_row(f"{name}:e{s:06d}", name, e) for s, e in events.items()]

    def _message_rows(self, name: str, start: int, stop: int) -> list[Row | None]:
        messages = self._store.channel_rows(name, start, stop)
        return [message_row(f"{name}:m{s:06d}", name, m) for s, m in messages]
