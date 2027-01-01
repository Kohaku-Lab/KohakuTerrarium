"""Keep each agent's event digest loaded, current and persisted (blocking)."""

import threading
import time
from collections.abc import Iterator
from typing import Any

from kohakuterrarium.session.store.events.digest import (
    CHILD_TYPES,
    CHUNK_ROWS,
    JOINED_TYPE,
    USER_TYPES,
    VERSION,
    EventDigest,
)
from kohakuterrarium.session.store.events.digests.shared import SharedDigests
from kohakuterrarium.session.store.events.paths import share_branch_paths
from kohakuterrarium.session.store.events.seq_index import EventSeqIndex
from kohakuterrarium.session.store.events.tally import TurnTally, usage_among
from kohakuterrarium.session.vault.io import READ_CHUNK, read_values
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.progress import work_done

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
    "turns",
    "usage",
)
_SHARED = SharedDigests()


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
    _path: str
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

    def _forget_digest(self, agent: str) -> None:
        """Forget what is derived of one agent, whose events are others now."""
        self._seq_index.forget(agent)
        with self._digest_lock:
            self._digest_epoch += 1
            self._digests.pop(agent, None)
            self._digest_saved.pop(agent, None)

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
                pending.append((seq, event))
            elif seq == 0:
                digest = EventDigest()
                digest.fold(seq, event)
                self._digests[agent] = digest

    def _seq_events(
        self,
        agent: str,
        start: int = 0,
        stop: int | None = None,
        lost: list[int] | None = None,
    ) -> Iterator[tuple[int, Any]]:
        """``(seq, event)`` for ``start <= seq < stop``, in sequence order.

        The sequences that have a row which cannot be read are added to ``lost``.
        """
        rows = self._seq_index.rows(self.events, agent, start, stop)
        at = 0
        for key, event in read_values(
            self.events, [key for _, key in rows], what="event"
        ):
            passed = at
            while rows[at][1] != key:
                at += 1
            if lost is not None and passed < at:
                lost.extend(seq for seq, _ in rows[passed:at])
            yield rows[at][0], event
            at += 1
        if lost is not None:
            lost.extend(seq for seq, _ in rows[at:])

    def iter_events(
        self, agent: str, start: int, stop: int | None = None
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
        recorded = self._seq_index.count_below(self.events, agent, digest.seq)
        if recorded != digest.count + len(digest.lost):
            return None
        # A newer KT may read what an older one could not.
        if digest.lost and self.get_events_at_seqs(agent, digest.lost):
            return None
        for anchor in (digest.first, digest.last):
            if anchor is None:
                continue
            found = [e for _, e in self._seq_events(agent, anchor[0], anchor[0] + 1)]
            if not found or not isinstance(found[0], dict):
                return None
            if found[0].get("event_id") != anchor[1]:
                return None
            digest.tally.previous = found[0]
        return digest

    def _load_digest(self, agent: str) -> EventDigest | None:
        """Build ``agent``'s digest; ``None`` when the indexes were reset meanwhile."""
        with self._digest_lock:
            self._digest_pending[agent] = []
            epoch = self._digest_epoch
        try:
            digest = self._stored_digest(agent)
            saved = None
            if digest is None:
                digest = EventDigest()
            else:
                saved = {table: digest.header()[table] for table in _TABLES}
            total = self._seq_index.count(self.events, agent)
            total -= digest.count + len(digest.lost)
            started = time.monotonic()
            if total >= BUILD_LOG_EVERY:
                logger.info("Folding event digest", agent=agent, events=total)
            folded = 0
            lost: list[int] = []
            for seq, event in self._seq_events(agent, digest.seq, lost=lost):
                digest.fold(seq, event)
                folded += 1
                if self._readonly and folded % READ_CHUNK == 0:
                    work_done(folded, total)
                if folded % BUILD_LOG_EVERY == 0:
                    logger.info(
                        "Folding event digest", agent=agent, done=folded, events=total
                    )
            digest.lose(lost)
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
                if saved is not None:
                    self._digest_saved[agent] = saved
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
                load = self._shared_digest if self._readonly else self._load_digest
                digest = load(agent)
            self.persist_digest(agent)
        return digest

    def _shared_digest(self, agent: str) -> EventDigest | None:
        """:meth:`_load_digest` once for all that read this file as it is."""
        digest = _SHARED.get(
            self._path,
            agent,
            lambda: self._load_digest(agent),
            PERSIST_MIN_EVENTS,
            self.event_sequence(agent),
        )
        if digest is not None:
            with self._digest_lock:
                self._digests[agent] = digest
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
                "turns": digest.tally.rows(),
                "usage": digest.tally.usage,
            }
            changed = {"pairs": digest.dirty_pairs, "turns": digest.tally.dirty}
            writes: list[tuple[str, Any]] = []
            for table, rows in tables.items():
                chunks = set(
                    range(
                        saved[table] // CHUNK_ROWS,
                        (len(rows) + CHUNK_ROWS - 1) // CHUNK_ROWS,
                    )
                )
                chunks |= {row // CHUNK_ROWS for row in changed.get(table, ())}
                for index in sorted(chunks):
                    low = index * CHUNK_ROWS
                    writes.append(
                        (_chunk_key(agent, table, index), rows[low : low + CHUNK_ROWS])
                    )
            writes.append((digest_key(agent), header))
            for rows in changed.values():
                rows.clear()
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
        return [key for _, key in self._seq_index.rows(self.events, agent)]

    def event_count(self, agent: str, *, rescan: bool = False) -> int:
        """How many events ``agent`` has recorded.

        ``rescan`` also finds events another process appended to the file.
        """
        if rescan:
            self._seq_index.clear()
        return self._seq_index.count(self.events, agent)

    def event_keys(self, agent: str, start: int, stop: int) -> list[str]:
        """``agent``'s event keys at positions ``start`` to ``stop`` of its log."""
        return self._seq_index.keys_at(self.events, agent, start, stop)

    def get_events_from_seq(self, agent: str, seq: int) -> list[dict]:
        """``agent``'s events whose sequence is at least ``seq``, in sequence order."""
        rows = (event for _, event in self._seq_events(agent, seq))
        return list(share_branch_paths(rows))

    def get_events_at_seqs(self, agent: str, seqs: list[int]) -> dict[int, dict]:
        """``seq -> event`` for the given sequences of ``agent`` that exist."""
        if not seqs:
            return {}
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
        """The calls, token counts and results of ``agent``'s sub-agents, each once."""
        digest = self.event_digest(agent)
        with self._digest_lock:
            once = {seq for (seq,) in digest.tally.usage}
            seqs = [seq for (seq,) in digest.children if seq in once]
            complete = digest.complete
        if not complete:
            events, _ = self.usage_events(agent)
            return [e for e in events if e.get("type") in CHILD_TYPES]
        found = self.get_events_at_seqs(agent, seqs)
        return [found[seq] for seq in sorted(found)]

    def usage_events(self, agent: str) -> tuple[list[dict], TurnTally]:
        """The events that say what ``agent`` used, each once, and what its turns did."""
        self.event_digest(agent)
        kept = self.kept_usage(agent)
        if kept is None:
            return usage_among(self.get_events(agent))
        keys, tally = kept
        rows = read_values(self.events, keys, what="event")
        return [event for _, event in rows], tally

    def kept_usage(self, agent: str) -> tuple[list[str], TurnTally] | None:
        """Keys of the usage events and the tally, if they are kept for ``agent``."""
        with self._digest_lock:
            digest = self._digests.get(agent)
            if digest is None or not digest.complete:
                return None
            tally = digest.tally.copy()
        wanted = {seq for (seq,) in tally.usage}
        rows = self._seq_index.rows(self.events, agent)
        return [key for seq, key in rows if seq in wanted], tally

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

    def open_question_rows(self, agent: str) -> list[tuple[dict, list[list[int]]]]:
        """The rows of ``agent``'s open questions, oldest first, with their places.

        A place is a turn and a branch that shows the question.
        """
        digest = self.event_digest(agent)
        with self._digest_lock:
            seqs = dict(digest.questions)
            places = {key: list(digest.question_places.get(key, ())) for key in seqs}
        if not seqs:
            return []
        found = self.get_events_at_seqs(agent, list(seqs.values()))
        return [(found[seq], places[key]) for key, seq in seqs.items() if seq in found]

    def get_events_in_seq_range(self, agent: str, start: int, stop: int) -> list[dict]:
        """``agent``'s events with ``start <= seq < stop``, in sequence order."""
        return [event for _, event in self._seq_events(agent, start, stop)]

    def get_events_with_seqs(
        self, agent: str, start: int, stop: int
    ) -> dict[int, dict]:
        """``agent``'s events with ``start <= seq < stop`` by their sequence."""
        return dict(self._seq_events(agent, start, stop))

    def job_rows(self, agent: str) -> list[tuple[int, bool, str]]:
        """``(seq, is_result, job)`` of every call of ``agent`` and every result, in order."""
        digest = self.event_digest(agent)
        with self._digest_lock:
            return [(seq, is_result, job) for seq, is_result, job, *_ in digest.jobs]

    def input_seqs(self, agent: str) -> list[int]:
        """Sequences of the messages of the user that ``agent`` was given, ascending."""
        digest = self.event_digest(agent)
        with self._digest_lock:
            found = {row[0] for row in digest.users if row[2] == USER_TYPES[0]}
            found.update(row[0] for row in digest.joined)
            loose = (USER_TYPES[0], JOINED_TYPE)
            found.update(seq for seq, kind in digest.loose if kind in loose)
        return sorted(found)

    def iter_events_reversed(self, agent: str, *, jobs: bool = True) -> Iterator[dict]:
        """``agent``'s events newest first, read in chunks so an early stop reads little.

        Without ``jobs``, calls and their results are left out and not read.
        """
        rows = self._seq_index.rows(self.events, agent)
        if not jobs:
            left_out = {seq for seq, *_ in self.job_rows(agent)}
            rows = [row for row in rows if row[0] not in left_out]
        stop = len(rows)
        size = 16
        while stop > 0:
            start = max(0, stop - size)
            keys = [key for _, key in rows[start:stop]]
            chunk = [event for _, event in read_values(self.events, keys, what="event")]
            yield from reversed(chunk)
            stop = start
            size = min(size * 2, READ_CHUNK)
