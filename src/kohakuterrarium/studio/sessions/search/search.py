"""Search a session's history with FTS, vector, or hybrid retrieval.

Live stores can be reused through a process-local Terrarium engine. Index builds
live in :mod:`studio.sessions.search.build`; :func:`build_embeddings` remains a
compatibility alias for existing CLI and Python callers.

Live searches isolate model work from serialized store operations. Saved searches
run as a worker-thread open/search/close unit.
"""

import asyncio
import re
import time
from collections.abc import Sequence
from contextlib import ExitStack
from functools import partial
from pathlib import Path
from typing import Any

from kohakuterrarium.errors import (
    InvalidRequestError,
    SessionError,
    SessionNotFoundError,
)
from kohakuterrarium.session.files import normalize_session_stem
from kohakuterrarium.session.history.speaker import said_in
from kohakuterrarium.session.search.results import HistoryFilter, keywords_only
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.sessions.search.build import (
    build_index as _build_index,
)
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.limits import keeping_limits
from kohakuterrarium.utils.logging import get_logger

# What the index puts before the text of a call, a result or a channel message.
_MARK = re.compile(r"^\[(?:trigger|tool|result|subagent|subagent result):[^\]\n]*\] ?")

create_embedder = deferred(
    "kohakuterrarium.session.search.models.embedding:create_embedder"
)
session_embedding = deferred(
    "kohakuterrarium.session.search.models.embedding:session_embedding"
)
history_beside = deferred("kohakuterrarium.session.search.beside:history_beside")
record_tokens_in = deferred("kohakuterrarium.session.search.spent:record_tokens_in")
live_history_for_store = deferred(
    "kohakuterrarium.session.search.async_search:live_history_for_store"
)

logger = get_logger(__name__)

# How long one request goes on indexing a saved session nobody waits for, and how
# long at least with a model, which it loads each time.
SAVED_SLICE = 0.5
MODEL_SLICE = 5.0


def _live_store_for_path(
    engine: Terrarium | None, path: Path
) -> tuple[Any, SessionStore | None]:
    """Find a live creature whose store points at ``path`` (if any).

    Returns ``(live_agent, live_store)``; both are ``None`` when the
    session is not currently running OR ``engine`` is ``None`` (lab-host
    mode runs no host agent engine — live creatures live on workers
    and the host has nothing to walk).  The caller then opens a fresh
    ``SessionStore`` if needed.
    """
    if engine is None:
        return None, None
    for creature in engine.list_creatures():
        ag = creature.agent
        if ag and hasattr(ag, "session_store") and ag.session_store:
            ss = ag.session_store
            if str(path) in str(getattr(ss, "_path", "")):
                return ag, ss
    return None, None


def build_embeddings(
    path: Path,
    *,
    provider: str = "model2vec",
    model: str | None = None,
    dimensions: int | None = None,
) -> dict[str, Any]:
    """Build embeddings for a saved session (offline / CLI alias).

    Thin pass-through to :func:`build.build_index` so the CLI
    surface and the HTTP/WS surface share one implementation. The
    canonical home for the build logic is ``build``; this
    function exists so the long-standing ``kt embedding`` import path
    keeps working without touching every caller.
    """
    return _build_index(
        path,
        provider=provider,
        model=model,
        dimensions=dimensions,
        force=False,
        progress=None,
    )


def _search_session_sync(
    path: Path,
    *,
    q: str,
    mode: str,
    k: int,
    wanted: HistoryFilter,
    live_agent: Any,
    live_store: SessionStore | None,
    wait: float | None = None,
) -> dict[str, Any]:
    """Run store reads, embedder load, indexing, and the query as one unit.

    Called on the live store's affinity thread or in a worker thread for
    saved sessions; every blocking step here stays off the event loop.
    """
    notices: list[str] = []
    try:
        with ExitStack() as stack:
            # Reuse the live store and its agent configuration when the session is running.
            if live_store:
                store = live_store
                store.flush_or_hold()
            else:
                store = SessionStore.open_readonly(path)
                # Close owned SQLite handles promptly so Windows can delete stopped sessions;
                # a live creature retains ownership of its shared SessionStore.
                stack.callback(store.close, update_status=False)

            history = history_beside(path, store)
            stack.callback(history.close)
            names = store.with_originals(store.load_meta().get("agents", []))
            reading = None if wait is None else _index_saved(history, names, wait)

            # FTS does not need an embedder, avoiding unnecessary model downloads.
            if mode == "fts" or reading:
                embedder = None
            else:
                embed_config = session_embedding(
                    store, getattr(live_agent, "config", None)
                )
                try:
                    embedder = create_embedder(embed_config)
                except Exception as e:
                    notices.append(keywords_only(e))
                    embedder = None

            if embedder is not None:
                history.attach_embedder(embedder)
                history.remember_model(embed_config)

            meaning = None
            if embedder is not None and wait is not None:
                meaning = _encode_saved(history, max(wait, MODEL_SLICE))
            # Incremental indexing skips events already in the index.
            for agent_name in names if not (reading or meaning) else ():
                history.update(agent_name)

            # Preserve the adapter contract by degrading unsupported semantic requests to FTS.
            effective_mode = mode
            if effective_mode not in ("auto", "fts", "semantic", "hybrid"):
                logger.warning(
                    "Unknown search mode, falling back to FTS", requested=mode
                )
                effective_mode = "fts"
            elif effective_mode == "semantic" and not history.has_vectors:
                logger.warning("No embedding model, falling back to FTS")
                effective_mode = "fts"

            results = history.search(query=q, mode=effective_mode, k=k, wanted=wanted)
        if live_store is None:
            record_tokens_in(path, names[0] if names else "", embedder)
    except Exception as e:
        # Callers receive a concise typed error while logs retain the traceback.
        logger.exception(
            "History search failed",
            path=str(path),
            query=q,
            mode=mode,
            k=k,
            wanted=wanted,
        )
        raise SessionError(f"History search failed: {type(e).__name__}: {e}")

    return _search_response(
        path,
        q,
        mode,
        k,
        results,
        warning="\n".join(filter(None, [*notices, getattr(results, "warning", "")])),
        reading=reading,
        meaning=meaning,
    )


def _index_saved(
    history: Any, names: Sequence[str], seconds: float
) -> tuple[int, int] | None:
    """Index a saved session for so long; ``(indexed, recorded)`` events if not done."""
    deadline = time.monotonic() + seconds
    for name in names:
        while history.index_step(name):
            if time.monotonic() >= deadline:
                return history.event_coverage(names)
    return None


def _encode_saved(history: Any, seconds: float) -> tuple[int, int] | None:
    """Give rows a vector for so long; ``(with one, all)`` rows if not done."""
    if not history.embeds:
        return None
    deadline = time.monotonic() + seconds
    while history.prepare_vectors():
        pass
    while history.vector_step() is not None:
        if time.monotonic() >= deadline:
            return history.vector_coverage()
    return None


def _prepare_saved(path: Path, seconds: float) -> tuple[int, int] | None:
    with ExitStack() as stack:
        store = SessionStore.open_readonly(path)
        stack.callback(store.close, update_status=False)
        history = history_beside(path, store)
        stack.callback(history.close)
        names = store.with_originals(store.load_meta().get("agents", []))
        return _index_saved(history, names, seconds)


def found_text(row: Any) -> str:
    """The text of a found row for a reader: without the marks the index and the
    delivery put before it."""
    text = _MARK.sub("", row.content, count=1)
    if row.block_type in ("user", "channel", "trigger"):
        said = said_in(text)
        return said.text or said.by or text
    return f"{row.tool_name}: {text}" if row.tool_name else text


def _search_response(
    path, q, mode, k, results, warning=None, reading=None, meaning=None
):
    response = {
        "session_name": normalize_session_stem(path),
        "query": q,
        "mode": mode,
        "k": k,
        "count": len(results),
        "results": [
            {
                "content": found_text(r),
                "round": r.round_num,
                "block": r.block_num,
                "agent": r.agent,
                "block_type": r.block_type,
                "score": r.score,
                "ts": r.ts,
                "tool_name": r.tool_name,
                "channel": r.channel,
            }
            for r in results
        ],
    }
    if warning:
        response["warning"] = warning
    if reading:
        response["reading"] = reading_payload(reading)
    if meaning:
        response["meaning"] = reading_payload(meaning)
    return response


def reading_payload(reading: tuple[int, int] | None) -> dict[str, int]:
    """How far a history is read, for a client; empty when it is complete."""
    return dict(zip(("done", "total"), reading)) if reading else {}


async def prepare_search(
    path: Path, *, engine: Terrarium | None = None, wait: float = 0.0
) -> dict[str, int]:
    """Bring the search index of a session on; ``{done, total}`` events, or empty.

    That of a running session is completed in the background. That of a saved one,
    which is kept beside its file, only comes on during the call.
    """
    path = Path(path)
    if not path.exists():
        raise SessionNotFoundError(f"Session not found: {path}")
    _agent, store = _live_store_for_path(engine, path)
    try:
        if store is None:
            seconds = max(wait, SAVED_SLICE)
            return reading_payload(
                await asyncio.to_thread(_prepare_saved, path, seconds)
            )
        history = await store.run(live_history_for_store, store)
        meta = await store.run(store.load_meta)
        return reading_payload(await history.prepare(meta.get("agents", []), wait))
    except Exception as exc:
        logger.exception("Preparing a history search failed", path=str(path))
        raise SessionError(
            f"Preparing the search failed: {type(exc).__name__}: {exc}"
        ) from exc


async def search_session_history(
    path: Path,
    *,
    q: str,
    mode: str = "auto",
    k: int = 10,
    agent: str | None = None,
    types: Sequence[str] | None = None,
    tool: str | None = None,
    engine: Terrarium | None = None,
    wait: float | None = None,
) -> dict[str, Any]:
    """Run an FTS5 / vector / hybrid search across a saved session.

    Wraps the existing ``HistoryIndex.search()`` — no new indexing
    behavior. Modes: ``auto`` (default), ``fts``, ``semantic``,
    ``hybrid``.

    This adapter keeps the legacy HTTP contract: ``HistoryIndex.search``
    is strict (an explicit ``semantic`` request without an embedder, or
    an unknown mode, raises ``ValueError`` — E4), but the web frontend
    offers ``semantic`` in its mode picker regardless of whether an
    index / embedding model exists, and the old endpoint answered that
    with FTS-fallback results.  Degrade here (log + fall back to FTS)
    instead of bubbling the ValueError into a 500.

    With ``wait`` a history not indexed after so many seconds is searched by keywords
    as far as it is, and ``reading`` says how far; ``meaning`` says how far a model is
    that has not seen all of it.

    Raises :class:`SessionNotFoundError` when ``path`` does not exist
    (BEFORE opening anything — ``SessionStore(path)`` would otherwise
    mint an empty ``.kohakutr`` as a side effect of the lookup) and
    :class:`SessionError` when the search itself fails. An unknown event type in
    ``types`` is an :class:`InvalidRequestError`.
    """
    try:
        wanted = HistoryFilter.of(agent=agent, types=types, tool=tool)
    except ValueError as exc:
        raise InvalidRequestError(str(exc)) from exc
    path = Path(path)
    if not path.exists():
        raise SessionNotFoundError(f"Session not found: {path}")
    try:
        live_agent, live_store = _live_store_for_path(engine, path)
    except Exception as e:
        logger.exception("History search failed", path=str(path), query=q, mode=mode)
        raise SessionError(f"History search failed: {type(e).__name__}: {e}")

    dispatch = partial(
        _search_session_sync,
        path,
        q=q,
        mode=mode,
        k=k,
        wanted=wanted,
        live_agent=live_agent,
        live_store=live_store,
        wait=wait,
    )
    if live_store is not None:
        try:
            history = await live_store.run(live_history_for_store, live_store)
            config = (
                await live_store.run(
                    keeping_limits(session_embedding),
                    live_store,
                    getattr(live_agent, "config", None),
                )
                if mode != "fts"
                else None
            )
            meta = await live_store.run(live_store.load_meta)
            results, warning = await history.search(
                q,
                names=meta.get("agents", []),
                config=config,
                create_embedder=create_embedder,
                mode=mode if mode in ("auto", "fts", "semantic", "hybrid") else "fts",
                k=k,
                wanted=wanted,
                semantic_fallback=True,
                wait=wait,
            )
            return _search_response(
                path, q, mode, k, results, warning, results.reading, results.meaning
            )
        except Exception as exc:
            raise SessionError(
                f"History search failed: {type(exc).__name__}: {exc}"
            ) from exc
    return await asyncio.to_thread(dispatch)
