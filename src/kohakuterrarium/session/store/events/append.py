"""Event identity, counters, buffering and subscription for ``SessionStore``."""

import time
from collections.abc import Callable, Iterable, Sequence
from typing import Any

from kohakuterrarium.session.pearls.record import is_by_others
from kohakuterrarium.session.store.events.branch_index import BranchIndex
from kohakuterrarium.session.store.events.key_index import EventKeyIndex
from kohakuterrarium.session.store.events.counters import (
    last_events,
    reserve_event_ids,
    restore_event_counters,
    scan_max_event_id,
)
from kohakuterrarium.session.store.events.discovery import discover_namespaces
from kohakuterrarium.session.store.events.flush import EventFlushPipeline
from kohakuterrarium.session.store.inherited.begun import BUDDED
from kohakuterrarium.session.store.records.resume_point import appended_to_point
from kohakuterrarium.session.vault.held import HeldWrites
from kohakuterrarium.session.vault.io import key_text, scan_keys
from kohakuterrarium.session.vault.states import EVENTS, LAST_ACTIVE, META, event_id
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

HOOK_TIMING = "plugin_hook_timing"
# Events that are on disk when ``append_event`` returns.
WRITTEN_AT_ONCE = frozenset(
    {
        "user_message",
        "inbound_message",
        "tool_result",
        "subagent_result",
        "widget_close",
        "widget_state",
        "inline_ui_state",
        "pearl_version",
        "processing_end",
        "processing_error",
    }
)


class EventAppendMixin:
    """Assign event ids and keys, buffer rows for persistence, notify subscribers."""

    # Other events commit after N appends or T seconds.
    DEFAULT_FLUSH_EVERY_N_EVENTS = 256
    DEFAULT_FLUSH_EVERY_N_SECONDS = 0.1
    # One watermark write covers this many newly assigned event ids.
    EVENT_ID_BLOCK = 64

    # Owned by the handle part.
    _path: str
    _readonly: bool
    events: Any
    meta: Any
    state: Any
    _writes: HeldWrites
    # Owned by the digest part.
    _reset_digest: Callable[[], None]
    _digest_record: Callable[[str, str, int, dict], None]
    # Owned by the part for inherited histories.
    _begin_inherited: Callable[[str, dict], None]

    def _init_events(
        self,
        flush_every_n_events: int | None,
        flush_every_n_seconds: float | None,
    ) -> None:
        self._flush_every_n_events: int = (
            flush_every_n_events
            if flush_every_n_events is not None
            else self.DEFAULT_FLUSH_EVERY_N_EVENTS
        )
        self._flush_every_n_seconds: float = (
            flush_every_n_seconds
            if flush_every_n_seconds is not None
            else self.DEFAULT_FLUSH_EVERY_N_SECONDS
        )
        self._flush: EventFlushPipeline | None = None
        # New ids are assigned above the persisted watermark (``_id_floor``);
        # ``_reserved_event_id`` is the watermark this store last wrote.
        self._id_floor = 0
        self._reserved_event_id = 0
        # Per-namespace sequences coexist with one session-wide event identifier.
        self._event_keys = EventKeyIndex()
        self._branch_maxima = BranchIndex()
        self._event_seq: dict[str, int] = {}
        # Per namespace, the sequence after its last event other than hook timing.
        self._content_seq: dict[str, int] = {}
        # Per namespace, the branch path given last and its copy that events carry.
        self._given_paths: dict[str, tuple[list[tuple], list[list[int]]]] = {}
        # ``None`` until a read-only store is first asked for its maximum.
        self._global_event_id: int | None = 0
        # Subscribers observe events once they are buffered for persistence.
        self._event_subscribers: list[Callable[[str, dict], None]] = []
        # Told when rows begin to wait for the file, and when all are written.
        self._saving_watchers: list[Callable[[Exception | None], None]] = []

    def _restore_event_counters(self) -> None:
        """Restore event sequence counters; a clean-close counter skips the value scan.

        A read-only store defers the scan until its maximum is requested.
        """
        self._event_keys.clear()
        self._branch_maxima.clear()
        self._reset_digest()
        counters = restore_event_counters(
            self.events, self._event_seq, state=self.state
        )
        self._id_floor = counters.floor
        self._reserved_event_id = 0
        self._global_event_id = counters.exact
        if self._global_event_id is None and not self._readonly:
            self._global_event_id = scan_max_event_id(self.events)
        if not self._readonly:
            self._note_last_rows(counters.last)

    def _note_last_rows(self, last: dict[str, Any] | None) -> None:
        """Tell the writer by what a later file at the path is known to be this one.

        ``last`` has the last event of each agent, None to read them here.
        """
        before = self._writes.recent.before
        if last is None:
            last = last_events(self.events, self._event_seq)
        if last is None:
            return
        rows = [(key.encode(), one) for key, one in last.items() if one is not None]
        try:
            active = self.meta.get("last_active")
        except Exception as error:
            logger.warning("Last rows unreadable", path=self._path, error=str(error))
            return
        if rows:
            before[EVENTS] = max(rows, key=lambda row: event_id(row[1]))
        if active is not None:
            before[META] = LAST_ACTIVE, active

    def event_sequence(self, agent: str) -> int:
        """The sequence number the agent's next event gets."""
        return self._event_seq.get(agent, 0)

    def content_sequence(self, agent: str) -> int:
        """Moves with every event this store appends for the agent but hook timing."""
        return self._content_seq.get(agent, 0)

    def _next_event_seq(self, agent: str, event_type: str) -> int:
        """Get and increment the event sequence counter for an agent."""
        seq = self._event_seq.get(agent, 0)
        self._event_seq[agent] = seq + 1
        if event_type != HOOK_TIMING:
            self._content_seq[agent] = seq + 1
        return seq

    @property
    def global_max_event_id(self) -> int:
        """Largest event id persisted or written by this store, across agents."""
        if self._global_event_id is None:
            self._global_event_id = scan_max_event_id(self.events)
        return self._global_event_id

    def _next_global_event_id(self) -> int:
        """Assign the next id above both the known maximum and the watermark."""
        self._global_event_id = max(self.global_max_event_id, self._id_floor) + 1
        return self._global_event_id

    def _reserve_through(self, event_id: int) -> None:
        """Persist a watermark covering ``event_id`` before its row is buffered."""
        if event_id <= self._reserved_event_id:
            return
        upto = event_id + self.EVENT_ID_BLOCK
        with self._writes.at_once():
            if reserve_event_ids(self.state, upto):
                self._reserved_event_id = upto

    def append_event(
        self,
        agent: str,
        event_type: str,
        data: dict,
        *,
        turn_index: int | None = None,
        spawned_in_turn: int | None = None,
        branch_id: int | None = None,
        parent_branch_path: list[tuple[int, int]] | None = None,
    ) -> tuple[str, int]:
        """Append one event. Returns ``(key, event_id)``.

        Every event carries a per-session monotonic ``event_id`` plus
        optional ``turn_index`` / ``spawned_in_turn`` / ``branch_id``.

        ``turn_index`` identifies a logical user turn across reruns. Sibling
        ``branch_id`` values represent alternate responses; replay selects the
        latest branch unless a caller requests another.

        While the agent runs, queue the call with ``submit`` or ``run``: what a
        checkpoint covers is what was queued before it.
        """
        if self._flush is None:
            raise PermissionError(f"Session store is read-only: {self._path}")
        with self._flush.lock:
            key, event_id = self._buffer_event(
                agent,
                event_type,
                data,
                turn_index=turn_index,
                spawned_in_turn=spawned_in_turn,
                branch_id=branch_id,
                parent_branch_path=parent_branch_path,
            )

        self.publish_event(key, data)
        self._flush.appended(now=event_type in WRITTEN_AT_ONCE)
        return key, event_id

    def append_events(
        self,
        agent: str,
        rows: Sequence[dict],
        *,
        translate: Callable[[dict], dict] = dict,
        placed: Callable[[dict, int], None] | None = None,
        commit: bool = True,
    ) -> int:
        """Append complete events, one after another. Returns the count.

        Each row keeps its fields and gets a new ``event_id``; no other event
        gets a place between them. They are committed at once, or without
        ``commit`` when single events are. ``translate`` returns the copy to
        store, and ``placed(row, event_id)`` is called before the next row is
        translated, so later rows can refer to it.
        """
        if self._flush is None:
            raise PermissionError(f"Session store is read-only: {self._path}")
        written: list[tuple[str, dict]] = []
        with self._flush.lock:
            first = max(self.global_max_event_id, self._id_floor)
            self._reserve_through(first + len(rows))
            for row in rows:
                data = translate(row)
                data.pop("event_id", None)
                key, event_id = self._buffer_event(
                    agent,
                    data.pop("type", "event"),
                    data,
                    turn_index=data.get("turn_index"),
                    spawned_in_turn=None,
                    branch_id=None,
                    parent_branch_path=None,
                )
                written.append((key, data))
                if placed is not None:
                    placed(row, event_id)
            if commit:
                self._flush.commit_or_hold()
        for key, data in written:
            self.publish_event(key, data)
        if not commit:
            self._flush.appended(len(written))
        return len(written)

    def append_together(self, rows: Iterable[tuple[str, str, dict]]) -> None:
        """Append ``(agent, event_type, data)`` rows, committed as few times as one is.

        A row that cannot be appended is logged and left out.
        """
        if self._flush is None:
            raise PermissionError(f"Session store is read-only: {self._path}")
        with self._flush.together():
            for agent, event_type, data in rows:
                try:
                    self.append_event(agent, event_type, data)
                except Exception as e:
                    logger.warning(
                        "Event append failed",
                        path=self._path,
                        agent=agent,
                        error=str(e),
                        exc_info=True,
                    )

    def event_ends(self) -> dict[str, int]:
        """Commit what is buffered; return each namespace's next sequence number."""
        if self._flush is None:
            return dict(self._event_seq)
        with self._flush.lock:
            self._flush.flush_or_hold()
            return dict(self._event_seq)

    def written_namespaces(self) -> list[str] | None:
        """Every namespace with recorded events, in key order, without a key scan.

        ``None`` from a read-only store: another writer may have added some.
        """
        if self._readonly:
            return None
        with self._flush.lock:
            ends = dict(self._event_seq)
        names = [name for name, end in ends.items() if self._has_events(name, end)]
        return sorted(names, key=lambda name: f"{name}:e0".encode())

    def _has_events(self, namespace: str, end: int) -> bool:
        """Whether a row of ``namespace`` exists; its last one is looked at first."""
        if f"{namespace}:e{end - 1:06d}" in self.events:
            return True
        keys = map(key_text, scan_keys(self.events, f"{namespace}:e"))
        return namespace in discover_namespaces(keys)

    def publish_event(self, key: str, data: dict) -> None:
        """Notify subscribers of an event already written to the store."""
        for cb in tuple(self._event_subscribers):
            try:
                cb(key, data)
            except Exception as e:
                logger.warning("Event subscriber failed", error=str(e), exc_info=True)

    def prepare_workspace_move(self, agent: str, data: dict) -> tuple[str, dict]:
        """Allocate a workspace history event without writing or publishing it."""
        with self._flush.lock:
            seq = self._next_event_seq(agent, "workspace_moved")
            event_id = self._next_global_event_id()
            self._reserve_through(event_id)
            return f"{agent}:e{seq:06d}", {
                **data,
                "agent": agent,
                "type": "workspace_moved",
                "event_id": event_id,
                "ts": time.time(),
            }

    def finish_workspace_move(self, key: str, event: dict) -> None:
        self._event_keys.record(key, event["event_id"])
        self._digest_record(event["agent"], key, int(key.rsplit(":e", 1)[1]), event)
        appended_to_point(self, event["agent"], event)
        self.publish_event(key, event)

    def _own_path(self, agent: str, path: Iterable[Sequence[int]]) -> list[list[int]]:
        """``path`` as events keep it: one list for equal paths, never the caller's."""
        given = list(path)
        known = self._given_paths.get(agent)
        if known is None or known[0] != given:
            known = ([tuple(pair) for pair in given], [list(pair) for pair in given])
            self._given_paths[agent] = known
        return known[1]

    def _buffer_event(
        self,
        agent: str,
        event_type: str,
        data: dict,
        *,
        turn_index: int | None,
        spawned_in_turn: int | None,
        branch_id: int | None,
        parent_branch_path: list[tuple[int, int]] | None,
    ) -> tuple[str, int]:
        """Assign the key and id, then buffer the event row."""
        if event_type == BUDDED:
            self._begin_inherited(agent, data)
        seq = self._next_event_seq(agent, event_type)
        key = f"{agent}:e{seq:06d}"
        # Mirrors preserve source event identifiers for consistent cross-node cursors.
        preset_eid = data.get("event_id")
        if isinstance(preset_eid, int) and preset_eid > 0:
            event_id = preset_eid
            # Future local identifiers must remain above imported identifiers.
            if event_id > self.global_max_event_id:
                self._global_event_id = event_id
        else:
            event_id = self._next_global_event_id()
        self._reserve_through(self._global_event_id)
        data["type"] = event_type
        data["event_id"] = event_id
        if turn_index is not None:
            data["turn_index"] = turn_index
        if spawned_in_turn is not None:
            data["spawned_in_turn"] = spawned_in_turn
        elif turn_index is not None and "spawned_in_turn" not in data:
            data["spawned_in_turn"] = turn_index
        if branch_id is not None:
            data["branch_id"] = branch_id
        # Persist lineage in JSON-safe form to avoid replay-time history scans.
        if parent_branch_path is not None:
            data["parent_branch_path"] = self._own_path(agent, parent_branch_path)
        if "ts" not in data:
            data["ts"] = time.time()
        if is_by_others(data):
            self.note_pearls_by_others(True)
        try:
            # A new branch path waits as long as its event does.
            with self._writes.soon():
                self._branch_maxima.append(self.events, key, agent, data)
        except BaseException:
            # The row may or may not have landed, so derived indexes re-read the table.
            self._reset_digest()
            raise
        self._event_keys.record(key, event_id)
        self._digest_record(agent, key, seq, data)
        appended_to_point(self, agent, data)
        return key, event_id

    @property
    def _unflushed_event_count(self) -> int:
        return 0 if self._flush is None else self._flush.unflushed

    def _flush_events_cache(self) -> None:
        """Commit buffered events; reads of this store see them either way."""
        if self._flush is not None:
            self._flush.flush_or_hold()

    def watch_saving(
        self, told: Callable[[Exception | None], None]
    ) -> Callable[[], None]:
        """Call ``told`` with each failed write to the file; return how to end it.

        What was to be written waits in memory and is tried again; ``told`` gets
        None once all of it is in the file. The calls come on any thread.
        """
        self._saving_watchers.append(told)

        def end() -> None:
            if told in self._saving_watchers:
                self._saving_watchers.remove(told)

        return end

    def _saving_changed(self, error: Exception | None) -> None:
        for told in list(self._saving_watchers):
            told(error)

    def subscribe(self, callback: Callable[[str, dict], None]) -> None:
        """Register a callback fired after each ``append_event``.

        Re-registering the same callable is a no-op, allowing safe reconnects.
        """
        if callback not in self._event_subscribers:
            self._event_subscribers.append(callback)

    def unsubscribe(self, callback: Callable[[str, dict], None]) -> None:
        """Remove a previously-registered callback. Safe if not present."""
        try:
            self._event_subscribers.remove(callback)
        except ValueError:
            pass
