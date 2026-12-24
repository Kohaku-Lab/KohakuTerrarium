"""Event reads and agent discovery for ``SessionStore``."""

from collections.abc import Callable, Iterator
from typing import Any

from kohakuterrarium.session.file_note import is_over
from kohakuterrarium.session.store.events.key_index import EventKeyIndex
from kohakuterrarium.session.store.events.paths import (
    freeze_path,
    share_branch_paths,
)
from kohakuterrarium.session.history.replay import (
    dedupe_adjacent_duplicate_events,
    normalize_resumable_events,
)
from kohakuterrarium.session.store.events.discovery import (
    discover_agents,
    discover_attached_agents,
    discover_namespaces,
)
from kohakuterrarium.session.store.events.values import _iter_event_rows
from kohakuterrarium.session.vault.io import key_text, read_prefix, scan_keys


class EventReadMixin:
    """Read persisted events back by agent, id cursor, or resume normalization."""

    # Owned by the events append part.
    _event_keys: EventKeyIndex
    global_max_event_id: int
    written_namespaces: Callable[[], list[str] | None]
    events: Any
    # Owned by the store handle.
    unsaved_since: float | None

    def get_events(self, agent: str, since_event_id: int | None = None) -> list[dict]:
        """Get events for an agent, ordered by sequence.

        Returns list of event dicts with keys sorted chronologically. With
        ``since_event_id``, only events whose ``event_id`` exceeds it are
        returned (cursor-style incremental reads).
        """
        return list(self._iter_events(agent, since_event_id))

    def get_event_fields(self, agent: str, fields: frozenset[str]) -> list[dict]:
        """Get every event of an agent reduced to ``fields``, ordered by sequence.

        Each event is trimmed as it is read and equal list values come back as
        one shared tuple, so memory follows the event count rather than the
        recorded payloads or the repeated branch paths.
        """
        shared: dict[tuple, tuple] = {}
        # Per field, the list of the previous event and its shared tuple.
        latest: dict[str, tuple[list, Any]] = {}
        rows = []
        for evt in self._iter_events(agent):
            if not isinstance(evt, dict):
                continue
            row = {}
            for name in fields:
                if name not in evt:
                    continue
                value = evt[name]
                if isinstance(value, list):
                    given, stand_in = latest.get(name, (None, None))
                    if given is not value:
                        try:
                            frozen = freeze_path(value)
                            stand_in = shared.setdefault(frozen, frozen)
                        except TypeError:
                            stand_in = value
                        latest[name] = (value, stand_in)
                    value = stand_in
                row[name] = value
            rows.append(row)
        return rows

    def _iter_events(
        self, agent: str, since_event_id: int | None = None
    ) -> Iterator[dict]:
        """Iterate values in physical-key order inside the owning store operation."""
        return share_branch_paths(
            event for _, event in self._event_rows(agent, since_event_id)
        )

    def _event_rows(
        self, agent: str, since_event_id: int | None = None, *, strict: bool = False
    ) -> Iterator[tuple[Any, dict]]:
        """Read physical keys and payloads in the owning store operation."""
        self._flush_events_cache()
        keys = scan_keys(self.events, f"{agent}:e")
        return _iter_event_rows(self.events, keys, since_event_id, strict=strict)

    def max_event_id(self, agent: str) -> int:
        """Return the session-global max ``event_id`` (monotonic, per-session).

        Local events take ids from ``_global_event_id`` and mirrored events
        ratchet it upward, so the counter is the authoritative maximum and
        this is O(1). ``event_id`` is a session-global (not per-agent) cursor,
        so ``agent`` is accepted for API symmetry with ``get_events`` and
        intentionally unused.
        """
        del agent
        return self.global_max_event_id

    def get_event_by_id(self, agent: str, event_id: int) -> dict | None:
        """Fetch a current event using a lazily built, per-agent key index.

        The first lookup scans historical values; subsequent lookups read only
        the matching payload. Appends update locators, including mirrored ids.
        """
        self._flush_events_cache()
        return self._event_keys.get(self.events, agent, event_id)

    def get_resumable_events(
        self,
        agent: str,
        *,
        live_job_ids: set[str] | None = None,
        since_event_id: int | None = None,
    ) -> list[dict]:
        """Get agent events normalized for resume/history replay.

        ``live_job_ids`` (when provided) lists currently-in-flight job
        ids; those jobs are NOT synthesized as interrupted. Callers
        serving a live session's history should pass the running jobs;
        resume-time callers (post-restart, every unfinished job IS dead)
        leave it ``None``. A note that saving failed is left out once it is over.
        """
        events = dedupe_adjacent_duplicate_events(
            self.get_events(agent, since_event_id=since_event_id)
        )
        since = self.unsaved_since
        events = [event for event in events if not is_over(event, since)]
        return normalize_resumable_events(events, live_job_ids=live_job_ids)

    def get_all_events(self) -> list[tuple[str, dict]]:
        """Get ALL events across all agents, sorted by timestamp.

        Returns list of (key, event_dict) tuples. The events of one agent stay in the
        order they were recorded in, also where the clock was set back.
        """
        self.events.flush_cache()
        timed, latest = [], {}
        for key, evt in read_prefix(self.events, what="event in get_all_events"):
            name = key_text(key)
            agent = name.rpartition(":")[0]
            latest[agent] = max(latest.get(agent, 0), evt.get("ts", 0))
            timed.append((latest[agent], name, evt))
        timed.sort(key=lambda one: one[0])
        return [(name, evt) for _ts, name, evt in timed]

    def discover_agents_from_events(self) -> list[str]:
        """Return the names of agents that recorded events, in key order.

        Framework namespaces and attached-agent namespaces are excluded so
        resume does not rebuild them as standalone creatures.
        """
        return discover_agents(self.event_namespaces())

    def discover_attached_agents(self) -> list[dict[str, Any]]:
        """Return the attached agents that recorded events, in key order."""
        return discover_attached_agents(self.event_namespaces())

    def event_namespaces(self) -> list[str]:
        """Return every namespace that recorded events, in key order."""
        written = self.written_namespaces()
        if written is None:
            return discover_namespaces(self._event_key_names())
        return written

    def _event_key_names(self) -> list[str]:
        """Event keys as text; buffered keys are flushed so they are visible."""
        self._flush_events_cache()
        return [key_text(key) for key in scan_keys(self.events)]
