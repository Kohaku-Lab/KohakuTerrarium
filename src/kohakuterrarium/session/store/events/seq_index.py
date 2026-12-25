"""Rebuildable per-store map from an agent's event sequence to its physical key."""

import threading
from bisect import bisect_left
from typing import Any

from kohakuterrarium.session.vault.io import key_text, scan_keys


def event_seq(key: Any, agent: str) -> int | None:
    """The sequence number of ``agent``'s event key, or None for a foreign key."""
    text = key_text(key)
    prefix = f"{agent}:e"
    suffix = text[len(prefix) :] if text.startswith(prefix) else ""
    return int(suffix) if suffix and suffix.isascii() and suffix.isdigit() else None


class EventSeqIndex:
    """Track each agent's event keys in numeric sequence order, without payloads."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._generation = 0
        self._seqs: dict[str, list[int]] = {}
        self._keys: dict[str, list[str]] = {}

    def clear(self) -> None:
        """Drop every built namespace after bulk copies or counter restoration."""
        with self._lock:
            self._generation += 1
            self._seqs.clear()
            self._keys.clear()

    def forget(self, agent: str) -> None:
        """Drop the namespace of one agent."""
        with self._lock:
            self._generation += 1
            self._seqs.pop(agent, None)
            self._keys.pop(agent, None)

    def record(self, agent: str, key: str, seq: int) -> None:
        """Add one appended key to an already built namespace."""
        with self._lock:
            self._generation += 1
            seqs = self._seqs.get(agent)
            if seqs is None:
                return
            if not seqs or seq > seqs[-1]:
                seqs.append(seq)
                self._keys[agent].append(key)
                return
            at = bisect_left(seqs, seq)
            if at == len(seqs) or seqs[at] != seq:
                seqs.insert(at, seq)
                self._keys[agent].insert(at, key)

    def discard(self, agent: str, seq: int) -> None:
        """Remove one deleted key from an already built namespace."""
        with self._lock:
            self._generation += 1
            seqs = self._seqs.get(agent)
            if seqs is None:
                return
            at = bisect_left(seqs, seq)
            if at < len(seqs) and seqs[at] == seq:
                del seqs[at]
                del self._keys[agent][at]

    def _built(self, table: Any, agent: str) -> tuple[list[int], list[str]]:
        while True:
            with self._lock:
                seqs = self._seqs.get(agent)
                if seqs is not None:
                    return seqs, self._keys[agent]
                generation = self._generation
            rows = sorted(
                (seq, key_text(key))
                for key in scan_keys(table, f"{agent}:e")
                if (seq := event_seq(key, agent)) is not None
            )
            with self._lock:
                if generation == self._generation:
                    self._seqs[agent] = [seq for seq, _ in rows]
                    self._keys[agent] = [key for _, key in rows]

    def count(self, table: Any, agent: str) -> int:
        """How many event keys ``agent`` has."""
        seqs, _ = self._built(table, agent)
        with self._lock:
            return len(seqs)

    def keys_at(self, table: Any, agent: str, start: int, stop: int) -> list[str]:
        """``agent``'s event keys at positions ``start`` to ``stop`` of the log."""
        _, keys = self._built(table, agent)
        with self._lock:
            return keys[start:stop]

    def count_below(self, table: Any, agent: str, seq: int) -> int:
        """How many of ``agent``'s event keys have a sequence below ``seq``."""
        seqs, _ = self._built(table, agent)
        with self._lock:
            return bisect_left(seqs, seq)

    def rows(
        self, table: Any, agent: str, start: int = 0, stop: int | None = None
    ) -> list[tuple[int, str]]:
        """``(seq, key)`` of ``agent`` with ``start <= seq < stop``, in sequence order."""
        seqs, keys = self._built(table, agent)
        with self._lock:
            low = bisect_left(seqs, start)
            high = len(seqs) if stop is None else bisect_left(seqs, stop)
            return list(zip(seqs[low:high], keys[low:high]))
