"""Rebuildable per-store branch maxima derived from native event rows."""

import threading
from functools import partial
from typing import Any, Callable

from kohakuterrarium.session.vault.io import read_prefix


class BranchIndex:
    """Track maximum branch IDs without retaining event payloads."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._generation = 0
        self._invalidation_epoch = 0
        self._agents: dict[str, dict[int, int]] = {}
        self._upper_turn: dict[str, int] = {}
        # Rows written while the maxima of their agent were not known.
        self._unread: dict[str, dict[int, int]] = {}

    @property
    def invalidation_epoch(self) -> int:
        """Return the epoch of raw-history resets and failed publications."""
        with self._lock:
            return self._invalidation_epoch

    def clear(self) -> None:
        """Invalidate derived maxima after bulk copies or counter restoration."""
        with self._lock:
            self._generation += 1
            self._invalidation_epoch += 1
            self._agents.clear()
            self._upper_turn.clear()
            self._unread.clear()

    def forget(self, agent: str) -> None:
        """Drop the maxima of one agent, whose rows are others now."""
        with self._lock:
            self._generation += 1
            self._agents.pop(agent, None)
            self._upper_turn.pop(agent, None)
            self._unread.pop(agent, None)

    def upper_turn(self, agent: str) -> int | None:
        """Return the last occupied turn when a complete bound is available."""
        with self._lock:
            index = self._agents.get(agent)
            return (
                max(index, default=0)
                if index is not None
                else self._upper_turn.get(agent)
            )

    def restore_upper_turn(self, agent: str, turn: int) -> None:
        """Install the last occupied turn from a consumed clean continuation point."""
        with self._lock:
            self._upper_turn[agent] = turn

    @staticmethod
    def _record(index: dict[int, int], event: dict) -> None:
        turn, branch = event.get("turn_index"), event.get("branch_id")
        if isinstance(turn, int) and isinstance(branch, int):
            index[turn] = max(index.get(turn, 0), branch)

    def append(self, table: Any, key: str, agent: str, event: dict) -> None:
        """Publish a native event row and update derived branch maxima under lock."""
        with self._lock:
            try:
                table[key] = event
            except BaseException:
                self._generation += 1
                self._invalidation_epoch += 1
                if (known := self._agents.pop(agent, None)) is not None:
                    self._unread[agent] = known
                self._upper_turn.pop(agent, None)
                raise
            self._generation += 1
            index = self._agents.get(agent)
            if index is None:
                index = self._unread.setdefault(agent, {})
            self._record(index, event)
            upper = self._upper_turn.get(agent)
            turn = event.get("turn_index")
            if upper is not None and type(turn) is int:
                self._upper_turn[agent] = max(upper, turn)

    def maximum(
        self,
        table: Any,
        agent: str,
        turn: int,
        seed: Callable[[], dict[int, int] | None] | None = None,
    ) -> int:
        """Read a maximum, rebuilding a cold namespace without partial publication.

        ``seed`` may supply the namespace's maxima without reading its rows; it may lack
        rows that :meth:`append` wrote.
        """
        while True:
            with self._lock:
                index = self._agents.get(agent)
                if index is not None:
                    return index.get(turn, 0)
                if turn > self._upper_turn.get(agent, float("inf")):
                    return 0
                generation = self._generation
            built = seed() if seed is not None else None
            if built is None:
                built = {}
                # A skipped row could hold the maximum, so read failures propagate.
                for _, event in read_prefix(table, f"{agent}:e", strict=True):
                    if isinstance(event, dict):
                        self._record(built, event)
            with self._lock:
                if generation == self._generation:
                    for one, branch in self._unread.pop(agent, {}).items():
                        built[one] = max(built.get(one, 0), branch)
                    self._agents[agent] = built
                    return built.get(turn, 0)


class BranchIndexMixin:
    """Expose branch allocation queries on a native session store."""

    # Owned by the event digest part.
    digest_branch_maxima: Callable[[str], dict[int, int] | None]

    def max_branch_id(self, agent: str, turn_index: int) -> int:
        """Return the largest persisted branch ID for one agent and turn."""
        return self._branch_maxima.maximum(
            self.events, agent, turn_index, partial(self.digest_branch_maxima, agent)
        )
