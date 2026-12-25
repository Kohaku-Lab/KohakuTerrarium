"""What a history search is asked for and what it returns."""

import time
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from kohakuterrarium.session.search.block_types import BLOCK_TYPES

# Rank offset of reciprocal rank fusion.
_FUSION_OFFSET = 60


@dataclass
class SearchResult:
    """A single search result with metadata."""

    content: str
    round_num: int
    block_num: int
    agent: str
    block_type: str
    score: float
    ts: float = 0.0
    tool_name: str = ""
    channel: str = ""
    block_id: str = ""
    anchor: str = ""
    source_ref: str = ""
    source_fingerprint: str = ""

    @property
    def age_str(self) -> str:
        """Return a compact elapsed-time label for the result timestamp."""
        if self.ts <= 0:
            return ""
        elapsed = time.time() - self.ts
        if elapsed < 60:
            return f"{int(elapsed)}s ago"
        if elapsed < 3600:
            return f"{int(elapsed / 60)}m ago"
        return f"{elapsed / 3600:.1f}h ago"


def keywords_only(exc: Exception) -> str:
    """The notice of a search that goes on without the model for meaning."""
    reason = str(exc) or type(exc).__name__
    return f"Embedding unavailable; using keyword search: {reason}"


class SearchHits(list[SearchResult]):
    """List-compatible search hits with a per-query, nonfatal notice."""

    def __init__(
        self, items: Iterable[SearchResult] = (), *, warning: str | None = None
    ) -> None:
        super().__init__(items)
        self.warning = warning
        # ``(indexed, recorded)`` events while the index is not complete.
        self.reading: tuple[int, int] | None = None
        # ``(with a vector, all)`` rows while the model is still at work on them.
        self.meaning: tuple[int, int] | None = None


@dataclass(frozen=True)
class HistoryFilter:
    """Restrictions applied before ranking; empty fields restrict nothing."""

    agent: str = ""
    types: tuple[str, ...] = ()
    tool: str = ""
    first_round: int | None = None
    last_round: int | None = None

    @classmethod
    def of(
        cls,
        agent: str | None = None,
        types: str | Sequence[str] | None = None,
        tool: str | None = None,
        first_round: int | None = None,
        last_round: int | None = None,
    ) -> "HistoryFilter":
        """Build a filter from caller input; ``ValueError`` on an unknown type."""
        wanted = [types] if isinstance(types, str) else list(types or ())
        unknown = [kind for kind in wanted if kind not in BLOCK_TYPES]
        if unknown:
            raise ValueError(
                f"Unknown event type {unknown[0]!r}; expected {', '.join(BLOCK_TYPES)}"
            )
        return cls(
            agent=agent or "",
            types=tuple(dict.fromkeys(wanted)),
            tool=tool or "",
            first_round=first_round,
            last_round=last_round,
        )


# (index row id, score), best first.
Ranking = list[tuple[int, float]]


def fuse(rankings: Sequence[Ranking], k: int) -> Ranking:
    """Reciprocal rank fusion of several rankings of the same rows."""
    scores: dict[int, float] = {}
    for ranking in rankings:
        for rank, (row_id, _) in enumerate(ranking):
            scores[row_id] = scores.get(row_id, 0.0) + 1.0 / (_FUSION_OFFSET + rank)
    return sorted(scores.items(), key=lambda item: -item[1])[:k]
