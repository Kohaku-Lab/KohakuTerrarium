"""Index session history for keyword, semantic, and hybrid search.

Recorded content events become searchable blocks; round labels are presentation metadata.
"""

import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any, TypeVar

from kohakuvault import KVault, TextVault, VectorKVault

from kohakuterrarium.core.conversation.continuation import load_persisted_branch_view
from kohakuterrarium.session.memory.embedding import BaseEmbedder, NullEmbedder
from kohakuterrarium.session.memory.resources import MemoryResources
from kohakuterrarium.session.memory.source_events import unindexed_events
from kohakuterrarium.session.memory.blocks import (
    Block,
    RebuildRequired,
    TOOL_RESULT_INDEX_CHARS as TOOL_RESULT_INDEX_CHARS,
    _content_to_text as _content_to_text,
    _extract_blocks as _extract_blocks,
    extract_batch,
    view_matches_checkpoint,
)
from kohakuterrarium.session.store.lifecycle.version import require_writable_format
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# Search calls/results are retained as recorded events, but must not crowd
# actual evidence out of a query's top-k. Vault search only exposes ranked
# prefixes, so progressively widen the candidate window *before* truncating.
_MAX_RANKED_CANDIDATES = 8192
# sqlite-vec vec0 rejects KNN requests with k > 4096, even on small tables.
_MAX_VECTOR_CANDIDATES = 4096
# Keyword rows committed together.
_INSERT_BATCH = 512
_RankedHit = TypeVar("_RankedHit")


def _without_search_echo(
    retrieve: Callable[[int], list[_RankedHit]],
    *,
    k: int,
    agent: str | None,
    max_candidates: int | None = None,
    eligible: Callable[[str], bool] | None = None,
) -> tuple[list[_RankedHit], bool]:
    """Return visible ranked prefix and whether the backend cap hid its tail.

    A full budget does not imply a failure: callers return the verified subset
    with a warning if fewer than k eligible hits could be established.
    """
    if k <= 0:
        return [], False
    budget = _MAX_RANKED_CANDIDATES if max_candidates is None else max_candidates
    limit = min(budget, max(32, k * 2))
    while True:
        candidates = retrieve(limit)
        visible = [
            hit
            for hit in candidates
            if hit[2].get("tool_name") != "search_memory"
            and (not agent or hit[2].get("agent") == agent)
            and (eligible is None or eligible(hit[2].get("agent", "")))
        ]
        if len(visible) >= k or len(candidates) < limit:
            return visible[:k], False
        if limit >= budget:
            return visible[:k], True
        limit = min(budget, limit * 2)


def _incomplete_warning(backend: str, limit: int, found: int, requested: int) -> str:
    return (
        f"Search results may be incomplete: {backend} candidate limit "
        f"({limit}) reached after filtering; returning {found} of "
        f"{requested} requested hits. Narrow the query for better coverage."
    )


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


class SearchHits(list[SearchResult]):
    """List-compatible search hits with a per-query, nonfatal notice."""

    def __init__(self, items=(), *, warning: str | None = None) -> None:
        super().__init__(items)
        self.warning = warning


@dataclass
class _IndexBatch:
    start: int
    revision: int
    generation: int
    embedder: object
    checkpoint: dict
    reset: bool


class SessionMemory:
    """Search index over session event history.

    Manages FTS5 (keyword) and vector (semantic) indexes for a session.
    Indexes are stored in the same .kohakutr SQLite file as the session.
    When a caller supplies its open Store, use the same persisted branch view
    as Resume. A standalone event-list index without a Store uses the default
    history selection. The Store remains caller-owned.
    """

    def __init__(
        self,
        db_path: str,
        embedder: BaseEmbedder | None = None,
        *,
        store=None,
    ):
        require_writable_format(db_path)
        self._path = db_path
        # Borrow the caller's Store for its authoritative branch selection.
        self._store = store
        self._embedder = embedder or NullEmbedder()
        self._has_vectors = not isinstance(self._embedder, NullEmbedder)

        self._resources = MemoryResources(db_path)
        try:
            self._open_indexes(db_path)
        except BaseException as primary:
            try:
                self._resources.close()
            except BaseException as cleanup:
                tail = primary
                seen = {id(primary)}
                while tail.__cause__ is not None and id(tail.__cause__) not in seen:
                    tail = tail.__cause__
                    seen.add(id(tail))
                tail.__cause__ = cleanup
                raise primary
            raise

    def _open_indexes(self, db_path: str) -> None:
        self._fts = self._resources.open(TextVault, db_path, table="memory_fts")
        self._fts.enable_auto_pack()

        self._state = self._resources.open(KVault, db_path, table="memory_state")
        self._state.enable_auto_pack()

        # Dimension-specific tables prevent incompatible embedding models from mixing.
        self._vec: VectorKVault | None = None
        self._active_vector_dims = 0
        if self._has_vectors and self._embedder.dimensions > 0:
            dims = self._embedder.dimensions
            self._vec = self._resources.open(
                VectorKVault,
                db_path,
                table=f"memory_vec_{dims}d",
                dimensions=dims,
            )
            self._active_vector_dims = dims
            self._state["vec_dimensions"] = dims
        elif not self._has_vectors:
            # Existing vector tables remain queryable without a configured embedder.
            try:
                saved_dims = self._state["vec_dimensions"]
                if saved_dims and saved_dims > 0:
                    self._vec = self._resources.open(
                        VectorKVault,
                        db_path,
                        table=f"memory_vec_{saved_dims}d",
                        dimensions=saved_dims,
                    )
                    self._active_vector_dims = saved_dims
            except (KeyError, Exception):
                pass

    @property
    def has_vectors(self) -> bool:
        return self._vec is not None

    def close(self) -> None:
        """Release the native SQLite handles this index opened.

        These indexes own handles separate from ``SessionStore``.
        """
        self._resources.close()

    def _get_indexed_count(self, agent: str) -> int:
        """Get number of events already indexed for an agent."""
        return self._state.get(
            f"{agent}:indexed_keywords", self._state.get(f"{agent}:indexed_events", 0)
        )

    def _set_indexed_count(self, agent: str, count: int) -> None:
        self._state[f"{agent}:indexed_keywords"] = count
        if count == 0:
            self._state[f"{agent}:generation"] = self._generation(agent) + 1
            dims = self._embedder.dimensions or self._state.get("vec_dimensions", 0)
            self._state[f"{agent}:indexed_vectors:{dims}"] = 0
            self._state[f"{agent}:indexed_events"] = 0

    def _generation(self, agent: str) -> int:
        return self._state.get(f"{agent}:generation", 0)

    def _clear_fts(self, agent: str) -> None:
        self._clear_index(agent, "keywords")

    def _index_rows(self, kind: str, vault=None):
        """Iterate persisted row ids and metadata in one index table."""
        if vault is None:
            vault = self._fts if kind == "keywords" else self._vec
        if kind == "keywords":
            ids = vault.keys(limit=vault.count())
        else:
            dims = int(kind.split(":")[1])
            reader = self._resources.open(
                TextVault, self._path, table=f"memory_vec_{dims}d"
            )
            try:
                ids = list(reader.keys(limit=vault.count()))
            finally:
                self._resources.drop(reader)
        for row_id in ids:
            _, meta = vault.get_by_id(row_id)
            yield row_id, meta

    def _clear_index(self, agent: str | None, kind: str, vault=None) -> None:
        if vault is None:
            vault = self._fts if kind == "keywords" else self._vec
        if agent is None and kind == "keywords":
            vault.clear()
            return
        for row_id, meta in self._index_rows(kind, vault):
            if agent is None or (isinstance(meta, dict) and meta.get("agent") == agent):
                vault.delete(row_id)

    def _valid_index(self, agent: str, kind: str) -> bool:
        joined = getattr(self._store, "joined", None)
        if joined and joined.head(agent) != agent:
            # The same events are indexed under the name they are read by.
            return False
        key = f"{agent}:cursor:{kind}"
        if self._state.get(f"{key}:pending", False):
            return False
        checkpoint = self._state.get(key)
        if isinstance(checkpoint, dict):
            if "generation" in checkpoint and checkpoint[
                "generation"
            ] != self._generation(agent):
                return False
            if self._store is not None:
                return view_matches_checkpoint(
                    checkpoint, load_persisted_branch_view(self._store, agent)
                )
        return True

    def _ranked_candidates(self, retrieve, *, k, agent, kind, max_candidates=None):
        validity = {}

        def ready(name):
            if name not in validity:
                validity[name] = self._valid_index(name, kind)
            return validity[name]

        result = _without_search_echo(
            retrieve, k=k, agent=agent, max_candidates=max_candidates, eligible=ready
        )
        if any(not valid for valid in validity.values()):
            logger.debug("Skipped invalidated memory index rows", index_kind=kind)
        return result

    def _prepare(self, agent: str, events: list[dict], kind: str, start_from: int):
        key = f"{agent}:cursor:{kind}"
        checkpoint = self._state.get(key)
        revision = self._state.get(f"{key}:revision", 0)
        generation = self._generation(agent)
        branch_view = load_persisted_branch_view(self._store, agent)
        reset = (
            checkpoint is None
            or checkpoint.get("generation") != generation
            or self._state.get(f"{key}:pending", False)
        )
        if not reset:
            try:
                blocks, next_state = extract_batch(
                    agent, events, checkpoint, start_from, branch_view=branch_view
                )
            except RebuildRequired:
                generation += 1
                self._state[f"{agent}:generation"] = generation
                reset = True
        if reset:
            self._state[f"{key}:pending"] = True
            revision += 1
            self._state[f"{key}:revision"] = revision
            checkpoint = None
            blocks, next_state = extract_batch(
                agent, events, start_from=start_from, branch_view=branch_view
            )
        next_state["generation"] = generation
        return (
            _IndexBatch(
                checkpoint["count"] if checkpoint else 0,
                revision,
                generation,
                self._embedder,
                next_state,
                reset,
            ),
            blocks,
        )

    def _finish_batch(self, agent: str, kind: str, batch: _IndexBatch) -> None:
        key = f"{agent}:cursor:{kind}"
        self._state[key] = batch.checkpoint
        self._state[f"{agent}:indexed_{kind}"] = batch.checkpoint["count"]
        self._state[f"{key}:revision"] = batch.revision + 1
        self._state[f"{key}:pending"] = False

    def pending_events(
        self, agent: str, *, keywords: bool = True, vectors: bool = True
    ) -> Sequence[dict]:
        """Events of ``agent`` for the next update of the named indexes.

        The part every named index already covers is left unread while it
        still matches what was indexed.
        """
        kinds = ["keywords"] if keywords else []
        if vectors and self._has_vectors and self._vec is not None:
            kinds.append(f"vectors:{self._embedder.dimensions}")
        return unindexed_events(
            self._store,
            agent,
            [self._state.get(f"{agent}:cursor:{kind}") for kind in kinds],
        )

    def index_events(
        self,
        agent: str,
        events: list[dict],
        start_from: int = 0,
    ) -> int:
        """Index new event blocks and return the number added.

        ``start_from`` supports incremental indexing and is advanced past the
        persisted per-agent watermark when necessary.
        """
        count = self._index_keywords(agent, events, start_from)
        if self._has_vectors and self._vec is not None:
            start, blocks = self._vector_batch(agent, events, start_from)
            vectors = (
                self._embedder.encode([b.content for b in blocks]) if blocks else []
            )
            self._commit_vectors(agent, start, len(events), blocks, vectors)
            count = max(count, len(blocks))
        return count

    def _index_keywords(
        self, agent: str, events: list[dict], start_from: int = 0
    ) -> int:
        batch, blocks = self._prepare(agent, events, "keywords", start_from)
        if (
            batch.start == len(events)
            and not blocks
            and not self._state.get(f"{agent}:cursor:keywords:pending")
            and batch.checkpoint == self._state.get(f"{agent}:cursor:keywords")
        ):
            return 0
        self._state[f"{agent}:cursor:keywords:pending"] = True
        if batch.reset:
            self._clear_index(agent, "keywords")
        for start in range(0, len(blocks), _INSERT_BATCH):
            self._fts.insert_many(
                [
                    (block.content, _block_metadata(block))
                    for block in blocks[start : start + _INSERT_BATCH]
                ]
            )
        self._finish_batch(agent, "keywords", batch)
        return len(blocks)

    def _set_embedder(self, embedder: BaseEmbedder) -> None:
        self._embedder = embedder
        self._has_vectors = not isinstance(embedder, NullEmbedder)
        if self._has_vectors and embedder.dimensions > 0:
            previous = self._vec
            self._vec = self._resources.open(
                VectorKVault,
                self._path,
                table=f"memory_vec_{embedder.dimensions}d",
                dimensions=embedder.dimensions,
            )
            if previous is not None:
                self._resources.drop(previous)
            self._active_vector_dims = embedder.dimensions
            self._state["vec_dimensions"] = embedder.dimensions

    def _vector_batch(self, agent: str, events: list[dict], start_from: int = 0):
        return self._prepare(
            agent, events, f"vectors:{self._embedder.dimensions}", start_from
        )

    def _commit_vectors(
        self, agent, start: _IndexBatch, count, blocks, vectors
    ) -> None:
        kind = f"vectors:{self._embedder.dimensions}"
        key = f"{agent}:cursor:{kind}"
        if (
            start.embedder is not self._embedder
            or start.generation != self._generation(agent)
            or start.revision != self._state.get(f"{key}:revision", 0)
            or not view_matches_checkpoint(
                start.checkpoint, load_persisted_branch_view(self._store, agent)
            )
        ):
            raise RuntimeError("Memory index changed during embedding; retry search")
        if len(vectors) != len(blocks) or count != start.checkpoint["count"]:
            raise ValueError("Embedding result count does not match memory blocks")
        if (
            start.start == count
            and not blocks
            and not self._state.get(f"{key}:pending")
            and start.checkpoint == self._state.get(key)
        ):
            return
        self._state[f"{key}:pending"] = True
        if start.reset:
            self._clear_index(agent, kind)
        for vector, block in zip(vectors, blocks):
            self._vec.insert(vector, _block_metadata(block, include_content=True))
        self._finish_batch(agent, kind, start)

    def search(
        self,
        query: str,
        mode: str = "auto",
        k: int = 10,
        agent: str | None = None,
    ) -> list[SearchResult]:
        """Return relevance-ranked search results with an optional agent filter.

        ``auto`` selects hybrid search when embeddings are configured and keyword
        search otherwise. Explicit semantic search requires embeddings.
        """
        if mode == "auto":
            mode = "hybrid" if self._has_vectors else "fts"

        match mode:
            case "fts":
                return self._search_fts(query, k, agent)
            case "semantic":
                if not self._has_vectors:
                    # Explicit semantic mode must not silently degrade to keywords.
                    raise ValueError(
                        "semantic search needs an embedding model — "
                        "pass embedder= (see session.embedding."
                        "create_embedder) or run `kt embedding` first; "
                        "use mode='auto'/'hybrid' for graceful fallback"
                    )
                return self._search_semantic(query, k, agent)
            case "hybrid":
                if not self._has_vectors:
                    return self._search_fts(query, k, agent)
                return self._search_hybrid(query, k, agent)
            case _:
                raise ValueError(
                    f"Unknown search mode {mode!r} — expected 'fts', "
                    "'semantic', 'hybrid', or 'auto'"
                )

    def _search_fts(self, query: str, k: int, agent: str | None) -> list[SearchResult]:
        """FTS5 keyword search."""
        results, incomplete = self._ranked_candidates(
            lambda limit: self._fts.search(query, k=limit),
            k=k,
            agent=agent,
            kind="keywords",
        )
        out = SearchHits(
            warning=(
                _incomplete_warning("FTS", _MAX_RANKED_CANDIDATES, len(results), k)
                if incomplete
                else None
            )
        )
        for row_id, score, meta in results:
            if agent and meta.get("agent") != agent:
                continue
            text, _ = self._fts.get_by_id(row_id)
            out.append(
                SearchResult(
                    content=text or "",
                    round_num=meta.get("round", 0),
                    block_num=meta.get("block", 0),
                    agent=meta.get("agent", ""),
                    block_type=meta.get("type", ""),
                    score=score,
                    ts=meta.get("ts", 0),
                    tool_name=meta.get("tool_name", ""),
                    channel=meta.get("channel", ""),
                    block_id=meta.get("block_id", ""),
                    source_ref=meta.get("source_ref", ""),
                    source_fingerprint=meta.get("source_fingerprint", ""),
                )
            )
            if len(out) >= k:
                break
        return out

    def _search_semantic(
        self, query: str, k: int, agent: str | None
    ) -> list[SearchResult]:
        """Vector semantic search."""
        if not self._vec:
            return []

        query_vec = self._embedder.encode_one(query)
        return self._search_vector(query_vec, k, agent)

    def _search_vector(
        self, query_vec, k: int, agent: str | None
    ) -> list[SearchResult]:
        results, incomplete = self._ranked_candidates(
            lambda limit: self._vec.search(query_vec, k=limit),
            k=k,
            agent=agent,
            kind=f"vectors:{self._active_vector_dims}",
            max_candidates=_MAX_VECTOR_CANDIDATES,
        )
        out = SearchHits(
            warning=(
                _incomplete_warning("Semantic", _MAX_VECTOR_CANDIDATES, len(results), k)
                if incomplete
                else None
            )
        )
        for _, distance, meta in results:
            if agent and meta.get("agent") != agent:
                continue
            content = meta.get("content", "")
            out.append(
                SearchResult(
                    content=content,
                    round_num=meta.get("round", 0),
                    block_num=meta.get("block", 0),
                    agent=meta.get("agent", ""),
                    block_type=meta.get("type", ""),
                    score=1.0 - distance,
                    ts=meta.get("ts", 0),
                    tool_name=meta.get("tool_name", ""),
                    channel=meta.get("channel", ""),
                    block_id=meta.get("block_id", ""),
                    source_ref=meta.get("source_ref", ""),
                    source_fingerprint=meta.get("source_fingerprint", ""),
                )
            )
            if len(out) >= k:
                break
        return out

    def _search_hybrid(
        self, query: str, k: int, agent: str | None
    ) -> list[SearchResult]:
        """Hybrid search: FTS + vector with reciprocal rank fusion."""
        fts_results = self._search_fts(query, k=k * 2, agent=agent)
        sem_results = self._search_semantic(query, k=k * 2, agent=agent)
        return self._fuse_results(fts_results, sem_results, k)

    @staticmethod
    def _fuse_results(fts_results, sem_results, k: int) -> list[SearchResult]:
        scores: dict[str, float] = {}
        result_map: dict[str, SearchResult] = {}

        for rank, r in enumerate(fts_results):
            key = r.block_id or f"{r.agent}:r{r.round_num}:b{r.block_num}"
            scores[key] = scores.get(key, 0) + 1.0 / (60 + rank)
            result_map[key] = r

        for rank, r in enumerate(sem_results):
            key = r.block_id or f"{r.agent}:r{r.round_num}:b{r.block_num}"
            scores[key] = scores.get(key, 0) + 1.0 / (60 + rank)
            if key not in result_map:
                result_map[key] = r

        ranked = sorted(scores.items(), key=lambda x: -x[1])[:k]
        out = []
        for key, score in ranked:
            r = result_map[key]
            r.score = score
            out.append(r)
        warnings = [
            warning
            for warning in (
                getattr(fts_results, "warning", None),
                getattr(sem_results, "warning", None),
            )
            if warning
        ]
        return SearchHits(out, warning="\n".join(warnings) if warnings else None)

    def get_stats(self) -> dict[str, Any]:
        """Get index statistics."""
        fts_count = self._fts.count() if hasattr(self._fts, "count") else 0
        vec_count = self._vec.count() if self._vec is not None else 0
        return {
            "fts_blocks": fts_count,
            "vec_blocks": vec_count,
            "has_vectors": self._has_vectors,
            "dimensions": self._embedder.dimensions,
        }


def _block_metadata(block: Block, include_content: bool = False) -> dict[str, Any]:
    """Build metadata dict for a block.

    FTS stores text as the key, while vector metadata must include display text.
    """
    meta: dict[str, Any] = {
        "round": block.round_num,
        "block": block.block_num,
        "agent": block.agent,
        "type": block.block_type,
        "ts": block.ts,
        "tool_name": block.tool_name,
        "channel": block.channel,
        "block_id": block.block_id,
    }
    if block.source_ref and block.source_fingerprint:
        meta["source_ref"] = block.source_ref
        meta["source_fingerprint"] = block.source_fingerprint
    if include_content:
        meta["content"] = block.content
    return meta
