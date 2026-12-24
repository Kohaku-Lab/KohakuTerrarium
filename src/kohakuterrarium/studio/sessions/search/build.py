"""Inspect and build the search index of saved sessions.

Search operations live in :mod:`studio.sessions.search.search`; this module
creates indexes through :class:`kohakuterrarium.session.search.index.HistoryIndex`.
Builds are suitable for a background thread and report synchronous progress for
HTTP and WebSocket adapters to forward.
"""

from functools import partial
from pathlib import Path
from typing import Any, Callable

from kohakuterrarium.session.migrations import ensure_latest_version
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.lifecycle.version import (
    FORMAT_VERSION,
    detect_format_version,
)
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.logging import get_logger

create_embedder = deferred("kohakuterrarium.session.search.embedding:create_embedder")
record_tokens = deferred("kohakuterrarium.session.search.spent:record_tokens")
session_embedding = deferred(
    "kohakuterrarium.session.search.embedding:session_embedding"
)
HistoryIndex = deferred("kohakuterrarium.session.search.index:HistoryIndex")
saved_stats = deferred("kohakuterrarium.session.search.saved:saved_stats")

logger = get_logger(__name__)


ProgressCallback = Callable[[dict[str, Any]], None]


def index_status(path: Path) -> dict[str, Any]:
    """Return a status snapshot for a session's vector index.

    Pure read: the session file stays as it is. Safe to call from a request
    handler.

    Returns the same shape regardless of whether an index exists:

    - ``indexed``        — bool, ``True`` if any vector blocks exist
    - ``embedder``       — provider string saved at index time, or ``None``
    - ``model``          — model name saved at index time, or ``None``
    - ``dimensions``     — vector dimensions, or ``None``
    - ``fts_blocks``     — full-text-search block count (FTS is built
      on-demand by ``search_session_history`` so it can be populated
      even when no vector index exists)
    - ``vec_blocks``     — vector-index block count
    - ``agents``         — list of agent names that have events to index
    """
    store = SessionStore.open_readonly(path)
    try:
        return _status(store, saved_stats(path, store))
    finally:
        store.close(update_status=False)


def index_status_of(store: SessionStore) -> dict[str, Any]:
    """:func:`index_status` of the open store of a running session."""
    # Without an embedder no model is loaded only to read counters.
    history = HistoryIndex(str(store.path), embedder=None, store=store)
    try:
        return _status(store, history.get_stats())
    finally:
        history.close()


def _status(store: SessionStore, stats: dict[str, Any]) -> dict[str, Any]:
    saved = store.state.get("embedding_config", None)
    saved = saved if isinstance(saved, dict) else {}
    vec_blocks = int(stats.get("vec_blocks") or 0)
    return {
        "indexed": vec_blocks > 0,
        "embedder": saved.get("provider"),
        "model": saved.get("model"),
        "dimensions": stats.get("dimensions"),
        "fts_blocks": int(stats.get("fts_blocks") or 0),
        "vec_blocks": vec_blocks,
        "agents": list(store.load_meta().get("agents", [])),
    }


def _report_agent(
    emit: Callable[..., None],
    before: int,
    events: int,
    total: int,
    phase: str,
    done: int,
    of: int,
) -> None:
    """Report one agent's build; its texts and its vectors count half each."""
    share = done / max(1, of) / 2 + (0.5 if phase == "vectors" else 0)
    reached = before + int(events * min(share, 1.0))
    emit(
        percent=10 + 80 * reached // max(1, total),
        blocks_indexed=reached,
        blocks_total=total,
    )


def build_index(
    path: Path,
    *,
    provider: str = "auto",
    model: str | None = None,
    dimensions: int | None = None,
    force: bool = False,
    progress: ProgressCallback | None = None,
) -> dict[str, Any]:
    """Build (or rebuild) the vector index for a saved session.

    Streams progress through ``progress`` as ``{phase, percent,
    blocks_indexed, blocks_total, agent}`` dicts. Phases:

    - ``"scan"``  — opening the store, listing agents
    - ``"embed"`` — running the embedder + writing vector blocks
    - ``"write"`` — flushing SQLite state at the end

    Returns the same payload as
    :func:`studio.sessions.search.search.build_embeddings` so the CLI
    + the new HTTP route share the same response shape.

    ``provider == "auto"`` resolves to ``"model2vec"`` for the
    embedder ctor (matches the lazy-init behaviour in
    :mod:`session.embedding`).

    A session of an older format is converted first, as when it is opened to go on;
    its old file stays as it is.
    """
    if detect_format_version(path) < FORMAT_VERSION:
        path = ensure_latest_version(path)

    def emit(phase: str, percent: int, agent: str = "", **extra: Any) -> None:
        if progress is None:
            return
        try:
            progress(
                {
                    "phase": phase,
                    "percent": percent,
                    "agent": agent,
                    **extra,
                }
            )
        except Exception as e:  # pragma: no cover - defensive
            logger.warning(
                "index build progress callback raised", error=str(e), exc_info=True
            )

    emit("scan", 0, blocks_indexed=0, blocks_total=0)
    store = SessionStore(path)
    try:
        meta = store.load_meta()
        agents = list(meta.get("agents", []))
        if not agents:
            emit("write", 100, blocks_indexed=0, blocks_total=0)
            resolved_provider = "model2vec" if provider == "auto" else provider
            return {
                "path": str(path),
                "agents": [],
                "provider": resolved_provider,
                "model": model,
                "indexed_per_agent": {},
                # Keep the no-agent result compatible with HistoryIndex.get_stats().
                "stats": {
                    "fts_blocks": 0,
                    "vec_blocks": 0,
                    "has_vectors": False,
                    "dimensions": 0,
                },
            }

        resolved_provider = "model2vec" if provider == "auto" else provider
        # The address of a service is in what the session was searched with so far.
        kept = session_embedding(store)
        if kept.get("provider") != resolved_provider:
            kept = {}
        embed_config: dict[str, Any] = {**kept, "provider": resolved_provider}
        if model:
            embed_config["model"] = model
        if dimensions:
            embed_config["dimensions"] = dimensions
        embedder = create_embedder(embed_config)
        history = HistoryIndex(str(path), embedder=embedder, store=store)
        try:
            # A forced build starts from the first event.
            if force:
                for agent_name in agents:
                    history.reset(agent_name)

            indexed_per_agent: dict[str, dict[str, int]] = {}
            events_of = {name: store.event_count(name) for name in agents}
            total_events_seen = sum(events_of.values())
            emit("scan", 10, blocks_indexed=0, blocks_total=total_events_seen)

            done_events = 0
            for agent_name in agents:
                report = partial(
                    _report_agent,
                    partial(emit, "embed", agent=agent_name),
                    done_events,
                    events_of[agent_name],
                    total_events_seen,
                )
                indexed_per_agent[agent_name] = {
                    "events": events_of[agent_name],
                    "blocks": history.update(agent_name, report),
                }
                done_events += events_of[agent_name]

            # Persist configuration only for a non-empty vector index; otherwise
            # status must continue to present the session as needing its first build.
            total_blocks_indexed = sum(
                info["blocks"] for info in indexed_per_agent.values()
            )
            if total_blocks_indexed > 0:
                try:
                    store.state["embedding_config"] = {
                        "model": None,
                        "dimensions": None,
                        **embed_config,
                    }
                except Exception as e:  # pragma: no cover - state vault corruption
                    logger.warning("embedding_config persist failed", error=str(e))

            stats = history.get_stats()
            emit(
                "write",
                100,
                blocks_indexed=total_events_seen,
                blocks_total=total_events_seen,
            )
            return {
                "path": str(path),
                "agents": agents,
                "provider": resolved_provider,
                "model": model,
                "indexed_per_agent": indexed_per_agent,
                "stats": stats,
            }
        finally:
            history.close()
            record_tokens(store, agents[0], embedder)
    finally:
        store.close(update_status=False)


__all__ = ["index_status", "build_index"]
