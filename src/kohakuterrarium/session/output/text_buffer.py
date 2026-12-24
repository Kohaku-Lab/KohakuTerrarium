"""Coalesce streamed assistant text and preserve partial segments for recovery.

The buffer mirrors in-flight text to ``<namespace>:open_text`` while leaving
event persistence to ``SessionOutput``. Of a long text that slot holds only the
end: ``{"pieces": n, "tail": text}``, after the pieces in ``open_text:<i>``.
"""

import time
from collections.abc import Callable
from concurrent.futures import Future
from threading import Lock
from typing import Any

from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

_SLOT_SUFFIX = "open_text"


def last_persisted_turn_branch(
    store: Any, prefix: str
) -> tuple[int | None, int | None, list[tuple[int, int]] | None]:
    """Return turn, branch, and parent path of the latest processing cycle.

    Recovered text must retain the interrupted turn rather than inherit the
    resumed agent's already-advanced turn index. A cycle filed under no turn
    gives ``None``; a log without cycles falls back to its latest indexed event.
    """
    try:
        indexed = None
        for event in store.iter_events_reversed(prefix):
            if event.get("type") == "processing_start":
                return _turn_branch(event) or (None, None, None)
            indexed = indexed or _turn_branch(event)
    except Exception:  # pragma: no cover - recovery must tolerate unavailable stores
        return None, None, None
    return indexed or (None, None, None)


def cut_off_texts(store: Any) -> list[str]:
    """The namespaces whose text a program that ended did not make an event of."""
    return [
        name for name in store.event_ends() if store.state.get(f"{name}:{_SLOT_SUFFIX}")
    ]


def record_cut_off_texts(store: Any) -> None:
    """Make an event of each such text, in the turn it belongs to."""
    for name in cut_off_texts(store):
        segment = OpenTextSegment(store, name)
        if not (text := segment.recover()):
            continue
        turn, branch, path = last_persisted_turn_branch(store, name)
        store.append_event(
            name,
            "text_chunk",
            {"content": text, "chunk_seq": 0, "finalize": "recovered"},
            turn_index=turn,
            branch_id=branch,
            parent_branch_path=path,
        )
        segment.clear()


def _turn_branch(
    event: dict,
) -> tuple[int, int | None, list[tuple[int, int]] | None] | None:
    """The turn, branch and parent path of ``event``, or None when it names no turn."""
    turn = event.get("turn_index")
    if not isinstance(turn, int) or turn <= 0:
        return None
    branch = event.get("branch_id")
    path = event.get("parent_branch_path")
    return (
        turn,
        branch if isinstance(branch, int) and branch > 0 else None,
        [tuple(pair) for pair in path] if isinstance(path, list) else None,
    )


# Gate durable writes by size and time to limit streaming-path overhead. A
# hard crash can lose only the text accumulated since the most recent gate.
_FLUSH_CHARS = 512
_FLUSH_SECONDS = 0.8
# Characters in one stored piece of a long text; each piece is written once.
_PIECE_CHARS = 1500


class OpenTextSegment:
    """Buffer one streamed-text segment with gated durable recovery state.

    ``append`` mirrors accumulated text after the size or time threshold.
    ``take`` and ``recover`` reset memory; the caller clears the durable
    slot only after recording the returned text. Optional ``submit`` routes
    slot writes through the same ordered queue as the event log.
    """

    def __init__(
        self, store: Any, prefix: str, *, submit: Callable | None = None
    ) -> None:
        self._store = store
        self._submit = submit
        self._slot_active = False
        self._key = f"{prefix}:{_SLOT_SUFFIX}"
        self._buf = ""
        self._persisted_len = 0
        # What the slot holds now, as far as known, and its pieces; the writer's.
        self._held: str | None = None
        self._pieces: list[str] = []
        self._last_persist = time.monotonic()
        self._pending_lock = Lock()
        self._pending: list[str] | None = None
        self.generation = 0

    def append(self, chunk: str) -> None:
        """Extend the segment, persisting to the slot on the flush gate."""
        self._buf += chunk
        now = time.monotonic()
        if (
            len(self._buf) - self._persisted_len >= _FLUSH_CHARS
            or now - self._last_persist >= _FLUSH_SECONDS
        ):
            self.generation += 1
            self._persist(self._buf)
            self._slot_active = True
            self._persisted_len = len(self._buf)
            self._last_persist = now

    def peek(self) -> str:
        """The text buffered so far, left in place."""
        return self._buf

    def take(self) -> str:
        """Take buffered text; retain its recovery slot until ``clear``."""
        text = self._buf
        self._reset()
        return text

    def recover(self) -> str:
        """Read interrupted text without clearing it before the event exists."""
        text = self._load()
        self._slot_active = bool(text)
        self._reset()
        return text

    def clear(self, *, after: Future | None = None) -> None:
        """Clear a used slot only if the preceding event write succeeded."""
        if self._slot_active:
            self._persist("", after=after)
            self._slot_active = False

    def retire(self, *, after: Future) -> None:
        """Clear a completed round's recovery copy after canonical durability."""
        self._persist("", after=after)
        self._slot_active = False

    def rebind(self, store: Any, prefix: str) -> None:
        """Buffer under ``prefix`` in ``store``, which holds no recovery copy yet."""
        self._store = store
        self._key = f"{prefix}:{_SLOT_SUFFIX}"
        self._slot_active = False
        self._held = None
        self._pieces = []

    def _reset(self) -> None:
        with self._pending_lock:
            self._pending = None
        self._buf = ""
        self._persisted_len = 0
        self._last_persist = time.monotonic()

    def _load(self) -> str:
        try:
            state = self._store.state
            value = state.get(self._key)
            if not isinstance(value, dict):
                return value if isinstance(value, str) else ""
            stored = range(value["pieces"])
            self._pieces = [state.get(self._piece(i), "") for i in stored]
            return "".join(self._pieces) + value["tail"]
        except (KeyError, TypeError):
            return ""

    def _piece(self, index: int) -> str:
        return f"{self._key}:{index}"

    def _put(self, text: str) -> None:
        """Make the slot hold ``text``, writing only the pieces that changed."""
        self._held = None
        self._write_rows(text)
        self._held = text

    def _write_rows(self, text: str) -> None:
        held, end = self._pieces, len(text) - len(text) % _PIECE_CHARS
        pieces = [text[i : i + _PIECE_CHARS] for i in range(0, end, _PIECE_CHARS)]
        if not pieces and not held:
            self._store.state[self._key] = text
            return
        rows: list[tuple[str, Any]] = [
            (self._piece(i), piece)
            for i, piece in enumerate(pieces)
            if held[i : i + 1] != [piece]
        ]
        rows += [(self._piece(i), "") for i in range(len(pieces), len(held))]
        slot = {"pieces": len(pieces), "tail": text[end:]} if pieces else text
        self._store.state.put_many([*rows, (self._key, slot)])
        self._pieces = pieces

    def _persist(self, text: str, *, after: Future | None = None) -> None:
        if self._submit is None:
            self._write_slot(text, after=after)
            return
        if text and after is None:
            with self._pending_lock:
                if self._pending is not None:
                    self._pending[0] = text
                    return
                pending = self._pending = [text]
            try:
                future = self._submit(self._write_pending, pending)
            except Exception:
                self._forget_pending(pending)
                raise
            if isinstance(future, Future):
                future.add_done_callback(lambda _: self._forget_pending(pending))
        else:
            # A clear/retire must stay between the old and new segment writes.
            with self._pending_lock:
                self._pending = None
            self._submit(self._write_slot, text, after=after)

    def _write_pending(self, pending: list[str]) -> None:
        with self._pending_lock:
            text = pending.pop()
            if self._pending is pending:
                self._pending = None
        self._write_slot(text)

    def _forget_pending(self, pending: list[str]) -> None:
        with self._pending_lock:
            if self._pending is pending:
                self._pending = None

    def _write_slot(self, text: str, *, after: Future | None = None) -> None:
        try:
            if after is not None:
                # The affinity queue has already completed this predecessor.
                # Propagate its failure before removing the recovery copy.
                after.result()
            if text == self._held:
                return
            if not text:
                # Event appends may still be in the native write-back cache.
                # Commit them before removing the durable recovery copy.
                self._store.flush_or_hold()
            self._put(text)
        except Exception as e:  # pragma: no cover - buffering cannot fail the turn
            logger.warning("open_text slot write failed", error=str(e), exc_info=True)
