"""Keep each agent's event digest loaded, current and persisted (blocking)."""

import threading
import time
from collections.abc import Iterator
from typing import Any

from kohakuterrarium.session.store.events.carried import CARRIED
from kohakuterrarium.session.store.events.digest import (
    CHILD_TYPES,
    CHUNK_ROWS,
    VERSION,
    EventDigest,
)
from kohakuterrarium.session.store.events.paths import share_branch_paths
from kohakuterrarium.session.store.events.seq_index import EventSeqIndex
from kohakuterrarium.session.vault.io import READ_CHUNK, read_values
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

DIGEST_SUFFIX = ":event_digest"
# Namespaces shorter than this are cheap to fold again, so they are not persisted.
PERSIST_MIN_EVENTS = 2048
BUILD_LOG_EVERY = 50_000
_TABLES = (
    "marks",
    "nodes",
    "pairs",
    "users",
    "jobs",
    "compacts",
    "pearls",
    "notes",
    "answers",
    "children",
    "loose",
    "rewinds",
    "joined",
)
_FOLDED_FIELDS = (
    "event_id",
    "turn_index",
    "branch_id",
    "parent_branch_path",
    "type",
    "call_id",
    "job_id",
    "renderer",
    "widget_id",
    "canvas_preview",
    "answered",
    "interactive",
    "asks",
    "ui_event_id",
    CARRIED,
)


def digest_key(agent: str) -> str:
    """The state key of ``agent``'s digest head record."""
    return f"{agent}{DIGEST_SUFFIX}"


def _chunk_key(agent: str, table: str, index: int) -> str:
    return f"{agent}{DIGEST_SUFFIX}:{table}:{index:06d}"


def is_digest_key(key: str) -> bool:
    """Whether a state key belongs to some agent's persisted digest."""
    return key.endswith(DIGEST_SUFFIX) or f"{DIGEST_SUFFIX}:" in key


class EventDigestMixin:
    """Serve event digests and sequence-ranged event reads."""

    # Owned by the handle and events append parts.
    _readonly: bool
    events: Any
    state: Any
    _event_seq: dict[str, int]

    def _init_digest(self) -> None:
        self._seq_index = EventSeqIndex()
        self._digest_lock = threading.RLock()
        self._digest_load_lock = threading.Lock()
        self._digests: dict[str, EventDigest] = {}
        self._digest_pending: dict[str, list[tuple[int, dict]]] = {}
        self._digest_saved: dict[str, dict[str, int]] = {}
        self._digest_epoch = 0

    def _reset_digest(self) -> None:
        """Forget every derived index after the event table changed underneath them."""
        self._seq_index.clear()
        with self._digest_lock:
            self._digest_epoch += 1
            self._digests.clear()
            self._digest_pending.clear()
            self._digest_saved.clear()

    def _digest_record(self, agent: str, key: str, seq: int, event: dict) -> None:
        """Fold one appended event into the loaded digest, or queue it for a loading one."""
        self._seq_index.record(agent, key, seq)
        with self._digest_lock:
            digest = self._digests.get(agent)
            if digest is not None:
                if seq >= digest.seq:
                    digest.fold(seq, event)
                return
            pending = self._digest_pending.get(agent)
            if pending is not None:
                pending.append((seq, {k: event.get(k) for k in _FOLDED_FIELDS}))
            elif seq == 0:
                digest = EventDigest()
                digest.fold(seq, event)
                self._digests[agent] = digest

    def _seq_events(
        self, agent: str, start: int = 0, stop: int | None = None
    ) -> Iterator[tuple[int, Any]]:
        """``(seq, event)`` for ``start <= seq < stop``, in sequence order."""
        rows = self._seq_index.rows(self.events, agent, start, stop)
        seq_of = {key: seq for seq, key in rows}
        keys = [key for _, key in rows]
        for key, event in read_values(self.events, keys, what="event"):
            yield seq_of[key], event

    def iter_events(
        self, agent: str, start: int, stop: int
    ) -> Iterator[tuple[int, dict]]:
        """``(seq, event)`` for ``start <= seq < stop`` among committed rows."""
        return self._seq_events(agent, start, stop)

    def event_seqs(self, agent: str, start: int, stop: int) -> list[int]:
        """The sequence numbers in ``start <= seq < stop`` that have a row."""
        return [seq for seq, _ in self._seq_index.rows(self.events, agent, start, stop)]

    def _stored_digest(self, agent: str) -> EventDigest | None:
        try:
            header = self.state.get(digest_key(agent))
            if not isinstance(header, dict) or header.get("version") != VERSION:
                return None
            tables = []
            for table in _TABLES:
                rows: list = []
                wanted = header[table]
                for index in range((wanted + CHUNK_ROWS - 1) // CHUNK_ROWS):
                    rows.extend(self.state.get(_chunk_key(agent, table, index)) or [])
                if len(rows) < wanted:
                    return None
                tables.append(rows[:wanted])
            digest = EventDigest.restore(header, *tables)
        except Exception as exc:  # noqa: BLE001 - an unreadable digest is rebuilt
            logger.warning(
                "Stored event digest unreadable", agent=agent, error=str(exc)
            )
            return None
        if self._seq_index.count_below(self.events, agent, digest.seq) != digest.count:
            return None
        for anchor in (digest.first, digest.last):
            if anchor is None:
                continue
            found = [e for _, e in self._seq_events(agent, anchor[0], anchor[0] + 1)]
            if not found or not isinstance(found[0], dict):
                return None
            if found[0].get("event_id") != anchor[1]:
                return None
        return digest

    def _load_digest(self, agent: str) -> EventDigest | None:
        """Build ``agent``'s digest; ``None`` when the indexes were reset meanwhile."""
        with self._digest_lock:
            self._digest_pending[agent] = []
            epoch = self._digest_epoch
        try:
            self._flush_events_cache()
            digest = self._stored_digest(agent)
            stored = digest is not None
            if digest is None:
                digest = EventDigest()
            total = self._seq_index.count(self.events, agent) - digest.count
            started = time.monotonic()
            if total >= BUILD_LOG_EVERY:
                logger.info("Folding event digest", agent=agent, events=total)
            folded = 0
            for seq, event in self._seq_events(agent, digest.seq):
                digest.fold(seq, event)
                folded += 1
                if folded % BUILD_LOG_EVERY == 0:
                    logger.info(
                        "Folding event digest", agent=agent, done=folded, events=total
                    )
            if folded < total:
                digest.regular = digest.complete = False
            if total >= BUILD_LOG_EVERY:
                logger.info(
                    "Event digest folded",
                    agent=agent,
                    events=folded,
                    seconds=round(time.monotonic() - started, 1),
                )
            with self._digest_lock:
                if epoch != self._digest_epoch:
                    return None
                for seq, event in self._digest_pending.pop(agent, []):
                    if seq >= digest.seq:
                        digest.fold(seq, event)
                self._digests[agent] = digest
                if stored:
                    self._digest_saved[agent] = {
                        table: digest.header()[table] for table in _TABLES
                    }
                    digest.dirty_pairs.clear()
            return digest
        finally:
            with self._digest_lock:
                self._digest_pending.pop(agent, None)

    def event_digest(self, agent: str) -> EventDigest:
        """``agent``'s digest covering every event recorded so far.

        The object is live: read it while holding :attr:`digest_lock`.
        """
        with self._digest_lock:
            digest = self._digests.get(agent)
        if digest is not None:
            return digest
        with self._digest_load_lock:
            with self._digest_lock:
                digest = self._digests.get(agent)
            while digest is None:
                digest = self._load_digest(agent)
            self.persist_digest(agent)
        return digest

    def digest_branch_maxima(self, agent: str) -> dict[int, int] | None:
        """``turn -> largest branch`` from the digest; ``None`` when it missed a row."""
        digest = self.event_digest(agent)
        with self._digest_lock:
            return dict(digest.maxima) if digest.complete else None

    @property
    def digest_lock(self) -> threading.RLock:
        """Held while reading a digest returned by :meth:`event_digest`."""
        return self._digest_lock

    def persist_digest(self, agent: str) -> None:
        """Write the rows of ``agent``'s loaded digest that changed since the last write."""
        if self._readonly:
            return
        with self._digest_lock:
            digest = self._digests.get(agent)
            if digest is None or digest.count < PERSIST_MIN_EVENTS:
                return
            if not digest.complete:
                return
            saved = self._digest_saved.get(agent) or dict.fromkeys(_TABLES, 0)
            header = digest.header()
            tables = {
                "marks": digest.marks,
                "nodes": digest.nodes,
                "pairs": digest.pair_rows(),
                "users": digest.users,
                "jobs": digest.jobs,
                "compacts": digest.compacts,
                "pearls": digest.pearls,
                "notes": digest.notes,
                "answers": digest.answers,
                "children": digest.children,
                "loose": digest.loose,
                "rewinds": digest.rewinds,
                "joined": digest.joined,
            }
            writes: list[tuple[str, Any]] = []
            for table, rows in tables.items():
                chunks = set(
                    range(
                        saved[table] // CHUNK_ROWS,
                        (len(rows) + CHUNK_ROWS - 1) // CHUNK_ROWS,
                    )
                )
                if table == "pairs":
                    chunks |= {order // CHUNK_ROWS for order in digest.dirty_pairs}
                for index in sorted(chunks):
                    low = index * CHUNK_ROWS
                    writes.append(
                        (_chunk_key(agent, table, index), rows[low : low + CHUNK_ROWS])
                    )
            writes.append((digest_key(agent), header))
            digest.dirty_pairs.clear()
            self._digest_saved[agent] = {table: header[table] for table in _TABLES}
        try:
            self.state.put_many(writes)
        except Exception as exc:  # noqa: BLE001 - the digest is rebuildable
            logger.warning(
                "Failed to persist event digest", agent=agent, error=str(exc)
            )
            with self._digest_lock:
                self._digest_saved.pop(agent, None)

    def persist_digests(self) -> None:
        """Persist every loaded digest."""
        with self._digest_lock:
            agents = list(self._digests)
        for agent in agents:
            self.persist_digest(agent)

    def event_refs(self, agent: str) -> list[str]:
        """``agent``'s event keys in sequence order, without reading a value."""
        self._flush_events_cache()
        return [key for _, key in self._seq_index.rows(self.events, agent)]

    def event_count(self, agent: str, *, rescan: bool = False) -> int:
        """How many events ``agent`` has recorded.

        ``rescan`` also finds events another process appended to the file.
        """
        self._flush_events_cache()
        if rescan:
            self._seq_index.clear()
        return self._seq_index.count(self.events, agent)

    def event_keys(self, agent: str, start: int, stop: int) -> list[str]:
        """``agent``'s event keys at positions ``start`` to ``stop`` of its log."""
        self._flush_events_cache()
        return self._seq_index.keys_at(self.events, agent, start, stop)

    def get_events_from_seq(self, agent: str, seq: int) -> list[dict]:
        """``agent``'s events whose sequence is at least ``seq``, in sequence order."""
        self._flush_events_cache()
        rows = (event for _, event in self._seq_events(agent, seq))
        return list(share_branch_paths(rows))

    def get_events_at_seqs(self, agent: str, seqs: list[int]) -> dict[int, dict]:
        """``seq -> event`` for the given sequences of ``agent`` that exist."""
        if not seqs:
            return {}
        self._flush_events_cache()
        wanted = set(seqs)
        rows = [
            row
            for row in self._seq_index.rows(
                self.events, agent, min(wanted), max(wanted) + 1
            )
            if row[0] in wanted
        ]
        seq_of = {key: seq for seq, key in rows}
        keys = [key for _, key in rows]
        return {
            seq_of[key]: event
            for key, event in read_values(self.events, keys, what="event")
        }

    def get_events_with_previous(
        self, agent: str, seqs: list[int]
    ) -> list[tuple[dict, dict | None]]:
        """Each event at ``seqs`` with the event recorded just before it, in order."""
        if not seqs:
            return []
        self._flush_events_cache()
        rows = self._seq_index.rows(self.events, agent, 0, max(seqs) + 1)
        position = {seq: index for index, (seq, _) in enumerate(rows)}
        wanted = sorted(position[seq] for seq in set(seqs) if seq in position)
        needed = sorted({i for index in wanted for i in (index - 1, index) if i >= 0})
        keys = [rows[index][1] for index in needed]
        found = dict(read_values(self.events, keys, what="event"))
        return [
            (found[rows[index][1]], found.get(rows[index - 1][1]) if index else None)
            for index in wanted
            if rows[index][1] in found
        ]

    def user_message_events(self, agent: str, turn: int, branch: int) -> list[dict]:
        """The ``user_message`` events ``agent`` recorded for one turn and branch."""
        digest = self.event_digest(agent)
        with self._digest_lock:
            if not digest.complete:
                seqs = None
            else:
                seqs = [
                    row[0]
                    for row in digest.users
                    if row[2] == "user_message" and row[3] == turn and row[4] == branch
                ]
        if seqs is None:
            return [
                event
                for event in self.get_events(agent)
                if event.get("type") == "user_message"
                and event.get("turn_index") == turn
                and event.get("branch_id") == branch
            ]
        found = self.get_events_at_seqs(agent, seqs)
        return [found[seq] for seq in sorted(found)]

    def subagent_events(self, agent: str) -> list[dict]:
        """The calls, token counts and results of ``agent``'s sub-agents, in order."""
        digest = self.event_digest(agent)
        with self._digest_lock:
            seqs = [seq for (seq,) in digest.children] if digest.complete else None
        if seqs is None:
            return [e for e in self.get_events(agent) if e.get("type") in CHILD_TYPES]
        found = self.get_events_at_seqs(agent, seqs)
        return [found[seq] for seq in sorted(found)]

    def agent_max_event_id(self, agent: str) -> int:
        """The largest event id ``agent`` has recorded, without reading its events."""
        digest = self.event_digest(agent)
        with self._digest_lock:
            return digest.max_id

    def open_questions(self, agent: str) -> list[str]:
        """Ids of ``agent``'s questions to the user without a recorded end, oldest first."""
        digest = self.event_digest(agent)
        with self._digest_lock:
            return list(digest.questions)

    def get_events_in_seq_range(self, agent: str, start: int, stop: int) -> list[dict]:
        """``agent``'s events with ``start <= seq < stop``, in sequence order."""
        self._flush_events_cache()
        return [event for _, event in self._seq_events(agent, start, stop)]

    def get_events_with_seqs(
        self, agent: str, start: int, stop: int
    ) -> dict[int, dict]:
        """``agent``'s events with ``start <= seq < stop`` by their sequence."""
        self._flush_events_cache()
        return dict(self._seq_events(agent, start, stop))

    def iter_events_reversed(self, agent: str) -> Iterator[dict]:
        """``agent``'s events newest first, read in chunks so an early stop reads little."""
        self._flush_events_cache()
        rows = self._seq_index.rows(self.events, agent)
        stop = len(rows)
        size = 16
        while stop > 0:
            start = max(0, stop - size)
            keys = [key for _, key in rows[start:stop]]
            chunk = [event for _, event in read_values(self.events, keys, what="event")]
            yield from reversed(chunk)
            stop = start
            size = min(size * 2, READ_CHUNK)
