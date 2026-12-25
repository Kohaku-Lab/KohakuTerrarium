"""The rows of its originals that the search of one bud covers.

An event is indexed once, for the creature it was recorded for. A bud whose history
begins with it finds it there.
"""

from collections.abc import Iterable
from dataclasses import replace
from typing import Any

from kohakuterrarium.core.conversation.continuation import load_persisted_branch_view
from kohakuterrarium.session.search.results import SearchResult
from kohakuterrarium.session.search.tables.state import IndexState


def with_originals(store: Any, names: Iterable[str]) -> list[str]:
    """``names`` and everyone whose rows their histories begin with."""
    found = dict.fromkeys(names)
    for name in list(found):
        while (begun := store.beginning_of(name)) is not None:
            name = begun.of
            found.setdefault(name)
    return list(found)


class SharedRows:
    """What the bud ``agent`` finds among the rows of its originals."""

    def __init__(self, store: Any, agent: str) -> None:
        self._store = store
        self._agent = agent

    @classmethod
    def of(cls, store: Any, agent: str) -> "SharedRows | None":
        if not agent or store is None or store.beginning_of(agent) is None:
            return None
        return cls(store, agent)

    def groups(self, index: IndexState) -> set[int]:
        """The groups with such rows; they may hold later ones of the original too."""
        number = index.known_agent(self._agent)
        if number is None:
            return set()
        selected = index.lineage(number).select(
            load_persisted_branch_view(self._store, self._agent)
        )
        digest = self._store.event_digest(self._agent)
        own_start = self._store.own_start(self._agent)
        with self._store.digest_lock:
            shared = {pair for pair, row in digest.pairs.items() if row[0] < own_start}
        found = set()
        for name in with_originals(self._store, [self._agent])[1:]:
            if (other := index.known_agent(name)) is None:
                continue
            for (turn, branch, _), group in index.lineage(other).groups.items():
                if turn is None or (
                    (turn, branch) in shared and selected.get(turn) == branch
                ):
                    found.add(group)
        return found

    def _shown(self, agent: str, source_ref: str) -> str | None:
        """The key a row has in the history of the bud, or None when it is not in it."""
        if agent == self._agent:
            return source_ref
        return self._store.key_for_bud(self._agent, source_ref)

    def holds(self, row: tuple[str, dict] | None) -> bool:
        """Whether an index row is part of the history of the bud."""
        if row is None:
            return False
        meta = row[1]
        return self._shown(meta["agent"], meta.get("source_ref", "")) is not None

    def as_own(self, hit: SearchResult) -> SearchResult:
        """``hit`` as a result of the bud's own history."""
        shown = self._shown(hit.agent, hit.source_ref)
        return replace(hit, agent=self._agent, source_ref=shown or hit.source_ref)
