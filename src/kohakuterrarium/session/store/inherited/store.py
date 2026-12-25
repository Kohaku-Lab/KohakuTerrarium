"""The buds of an open ``SessionStore``: their history begins with another one's."""

import threading
from collections.abc import Callable, Iterable, Iterator
from typing import Any

from kohakuterrarium.session.store.events.branch_index import BranchIndex
from kohakuterrarium.session.store.events.digest import EventDigest
from kohakuterrarium.session.store.events.key_index import EventKeyIndex
from kohakuterrarium.session.store.events.seq_index import EventSeqIndex
from kohakuterrarium.session.store.inherited.begun import (
    BUDDED,
    BUDS_KEY,
    Beginning,
    InheritedEvents,
    InheritedRuns,
    beginnings_in,
)
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


class InheritedHistoryMixin:
    """Read the beginning a bud shares with its original without a second copy."""

    # Owned by the handle part.
    meta: Any
    events: Any
    subagents: Any
    # Owned by the events part.
    _event_seq: dict[str, int]
    _content_seq: dict[str, int]
    append_event: Callable[..., tuple[str, int]]
    _event_keys: EventKeyIndex
    _branch_maxima: BranchIndex
    # Owned by the digest part.
    _forget_digest: Callable[[str], None]
    _seq_index: EventSeqIndex
    event_digest: Callable[[str], EventDigest]
    digest_lock: threading.RLock
    iter_events: Callable[..., Iterator[tuple[int, dict]]]
    # Owned by the sub-agent part.
    _subagent_runs: dict[str, int]

    def _init_inherited(self) -> None:
        self._begun: dict[str, Beginning] = {}

    def _show_inherited(self) -> None:
        """Read the shared beginnings that the metadata names."""
        self._begun.update(beginnings_in(self.meta.get(BUDS_KEY)))
        if self._begun:
            self._wrap_inherited()

    def _wrap_inherited(self) -> None:
        if not isinstance(self.events, InheritedEvents):
            self.events = InheritedEvents(self.events, self._begun)
            self.subagents = InheritedRuns(self.subagents, self._begun)

    def _number_inherited_runs(self) -> None:
        """Number the later runs of a bud above those it shares."""
        for agent, one in self._begun.items():
            for role, run in one.runs.items():
                known = self._subagent_runs.get(f"{agent}:{role}", 0)
                self._subagent_runs[f"{agent}:{role}"] = max(known, run)

    def beginning_of(self, agent: str) -> Beginning | None:
        """What the history of ``agent`` begins with when it is a bud."""
        return self._begun.get(agent)

    def own_start(self, agent: str) -> int:
        """The sequence number of the first event ``agent`` can have recorded itself."""
        one = self._begun.get(agent)
        return 0 if one is None else one.before

    def own_starts(self) -> dict[str, int]:
        """:meth:`own_start` of every bud."""
        return {agent: one.before for agent, one in self._begun.items()}

    def beginnings(self) -> dict[str, Beginning]:
        """Every bud with what its history begins with, originals before their buds."""

        def depth(agent: str) -> int:
            one = self._begun.get(agent)
            return 0 if one is None else depth(one.of) + 1

        return {agent: self._begun[agent] for agent in sorted(self._begun, key=depth)}

    def with_originals(self, names: Iterable[str]) -> list[str]:
        """``names`` and everyone whose rows their histories begin with."""
        found = dict.fromkeys(names)
        for name in list(found):
            while (begun := self._begun.get(name)) is not None:
                name = begun.of
                found.setdefault(name)
        return list(found)

    def sequence_after(self, agent: str, event_id: int) -> int:
        """The sequence number behind the last event of ``agent`` up to ``event_id``."""
        digest = self.event_digest(agent)
        with self.digest_lock:
            after, regular = digest.seq_floor(event_id), digest.regular
        for seq, event in self.iter_events(agent, after):
            if event.get("event_id", 0) <= event_id:
                after = seq + 1
            elif regular:
                break
        return after

    def shared_count(self, agent: str) -> int:
        """How many events of ``agent`` are those of its original."""
        start = self.own_start(agent)
        return self._seq_index.count_below(self.events, agent, start) if start else 0

    def key_for_bud(self, agent: str, key: str) -> str | None:
        """The key that shows the event at ``key`` in the history of the bud ``agent``."""
        name, marker, number = key.rpartition(":e")
        if not marker or name == agent or agent not in self._begun:
            return None
        shown = f"{agent}:e{number}"
        return shown if self.events.stored_at(shown) == key else None

    def bud(self, agent: str, begun: Beginning, about: dict[str, Any]) -> int:
        """Let the empty history of ``agent`` begin with another one's.

        Records it as the first event of ``agent``, with ``about``, and returns the id.
        """
        return self.append_event(agent, BUDDED, {**about, "begun": begun.record()})[1]

    def _begin_inherited(self, agent: str, event: dict[str, Any]) -> None:
        """Share the beginning that a ``budded`` event names, before it is written."""
        begun = Beginning.read(event.get("begun"))
        if begun is None or begun.of == agent or self._event_seq.get(agent, 0):
            return
        self.meta[BUDS_KEY] = {
            **(self.meta.get(BUDS_KEY) or {}),
            agent: begun.record(),
        }
        self._begun[agent] = begun
        self._wrap_inherited()
        self._event_seq[agent] = self._content_seq[agent] = begun.before
        self._number_inherited_runs()
        for index in (self._event_keys, self._branch_maxima):
            index.forget(agent)
        self._forget_digest(agent)
        logger.debug("A history begins with another one", agent=agent, of=begun.of)


__all__ = ["InheritedHistoryMixin"]
