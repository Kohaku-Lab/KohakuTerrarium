"""Live history searches: indexing goes on in the background, model work apart."""

import asyncio
import queue
import threading
import time
from collections.abc import Callable, Coroutine
from concurrent.futures import Future
from typing import Any

from kohakuterrarium.session.search.beside import history_beside
from kohakuterrarium.session.search.models.embedding import BaseEmbedder, NullEmbedder
from kohakuterrarium.session.search.navigation import HistoryNavigator
from kohakuterrarium.session.search.results import (
    HistoryFilter,
    SearchHits,
    fuse,
    keywords_only,
)
from kohakuterrarium.session.search.spent import record_tokens
from kohakuterrarium.session.search.write_lock import TURN_POLL_SECONDS, IndexBusyError
from kohakuterrarium.utils.limits import keeping_limits
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# How long one search waits for the index and the model before it answers with
# what is there; the work it waited for goes on.
SEARCH_WAIT = 30.0
# Batches grow until the model needs about this long for one.
_BATCH_SECONDS = 0.5
_FIRST_BATCH = 32
_LAST_BATCH = 512
# Jobs that call a model.
_MODEL_JOBS = ("model", "vectors")
_MODES = ("auto", "fts", "hybrid", "semantic")


class _ModelThread:
    """Runs model calls one after another on a daemon thread of its own."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._calls: queue.SimpleQueue = queue.SimpleQueue()
        self._thread: threading.Thread | None = None
        self._closed = False

    def submit(self, fn: Callable, *args: Any) -> Future:
        """Queue one call and return its future."""
        with self._lock:
            if self._closed:
                raise RuntimeError("The history search is closed")
            if self._thread is None:
                self._thread = threading.Thread(
                    target=self._run, name="kt-history-embedding", daemon=True
                )
                self._thread.start()
            future: Future = Future()
            self._calls.put((future, fn, args))
            return future

    def _run(self) -> None:
        while (call := self._calls.get()) is not None:
            future, fn, args = call
            if self._closed or not future.set_running_or_notify_cancel():
                future.cancel()
                continue
            try:
                future.set_result(fn(*args))
            except BaseException as exc:
                future.set_exception(exc)

    def close(self) -> None:
        """Refuse new calls; a running one ends on its own."""
        with self._lock:
            self._closed = True
            self._calls.put(None)


class _Job:
    """One background task that several searches may wait for.

    ``external`` work depends on a model. A search does not wait for it when
    it has not advanced since another search gave up on it.
    """

    def __init__(self, work: Coroutine, *, external: bool = False) -> None:
        self.steps = 0
        self._external = external
        # Steps done when a search last gave up waiting, -1 when none has.
        self._left_at = -1
        self.task = asyncio.ensure_future(work)

    async def wait(self, deadline: float) -> bool:
        """Wait until the task ends or ``deadline`` passes; whether it ended."""
        if not self.task.done():
            left = deadline - time.monotonic()
            stalled = self._external and self.steps == self._left_at
            if stalled or left <= 0:
                return False
            await asyncio.wait({self.task}, timeout=left)
        if not self.task.done():
            self._left_at = self.steps
        return self.task.done()


class LiveHistoryIndex:
    """History search over an open store.

    Every index step is one short operation on the store's own thread, so
    other store work runs in between. A search waits for the index at most
    :data:`SEARCH_WAIT` seconds; whatever is done by then stays done.
    """

    def __init__(self, store: Any) -> None:
        self._store = store
        self._history = history_beside(store.path, store)
        self._navigator = HistoryNavigator(store, self._history)
        self._model = _ModelThread()
        self._embedder: BaseEmbedder | None = None
        # Who searched last; what a service takes for it is counted there.
        self._asker = ""
        self._jobs: dict[str, _Job] = {}
        # Searches that wait for the index right now.
        self._awaited = 0
        self._closed = False
        store.register_companion_closer(self.close, in_file=True)

    @property
    def closed(self) -> bool:
        """Whether it can no longer be asked."""
        return self._closed

    def close(self) -> None:
        """Stop background work and release the index."""
        if self._closed:
            return
        self._closed = True
        self._model.close()
        for job in self._jobs.values():
            try:
                job.task.get_loop().call_soon_threadsafe(job.task.cancel)
            except RuntimeError:
                # The loop that ran the job is gone, and the job with it.
                pass
        self._navigator.close()
        self._history.close()

    async def attach_anchors(self, hits: list, query: str) -> list:
        """Give every verified hit an anchor to read on from."""
        return await self._store.run(self._navigator.register_hits, hits, query)

    async def surroundings(self, hits: list, before: int, after: int) -> list:
        """Per hit, the context window around it, or None without an anchor."""
        return [
            (
                await self._store.run(self._navigator.around, hit.anchor, before, after)
                if hit.anchor
                else None
            )
            for hit in hits
        ]

    async def read_context(
        self,
        anchor: str,
        *,
        before: int = 3,
        after: int = 3,
        offset: int | None = None,
        scope: str = "selected",
    ):
        """The events around an anchor."""
        return await self._store.run(
            self._navigator.expand, anchor, before, after, offset, scope
        )

    # -- background work ---------------------------------------------------

    async def _bring_up(
        self,
        kind: str,
        work: Callable[[], Coroutine],
        deadline: float,
        *,
        once: bool = False,
    ) -> bool:
        """Run ``work`` as the job of its kind; whether it ended in time.

        A job already running may have started before the newest events, so
        it is joined first and ``work`` follows it, except for work that is
        needed only ``once``. Raises what the job raised.
        """
        running = self._jobs.get(kind)
        if running is not None and not running.task.done():
            if running.task.get_loop() is not asyncio.get_running_loop():
                return False
            if not await running.wait(deadline):
                return False
            if once:
                running.task.result()
                return True
        job = self._jobs.get(kind)
        if job is None or job.task.done():
            job = _Job(work(), external=kind in _MODEL_JOBS)
            self._jobs[kind] = job
            job.task.add_done_callback(_note_failure)
        if not await job.wait(deadline):
            return False
        job.task.result()
        return True

    def _advance(self, kind: str) -> None:
        self._jobs[kind].steps += 1

    async def _index_events(self, names: list[str]) -> None:
        await self._store.run(self._history.drop_former_vectors)
        for name in names:
            started = time.monotonic()
            while await self._store.run(self._history.index_step, name):
                self._advance("events")
                if not self._awaited:
                    # Leave the store idle as long as the step kept it busy.
                    await asyncio.sleep(time.monotonic() - started)
                started = time.monotonic()

    async def prepare(
        self, names: list[str], wait: float = 0.0
    ) -> tuple[int, int] | None:
        """Have the events of ``names`` indexed; what is left after ``wait`` seconds.

        That is ``(indexed, recorded)`` events, or None when all are indexed. The
        work goes on, slower while nobody waits for it.
        """
        names = await self._store.run(self._store.with_originals, names)
        self._awaited += wait > 0
        try:
            ended = await self._bring_up(
                "events", lambda: self._index_events(names), time.monotonic() + wait
            )
        except IndexBusyError:
            ended = False
        finally:
            self._awaited -= wait > 0
        if ended:
            return None
        done, total = await self._store.run(self._history.event_coverage, names)
        return (done, total) if done < total else None

    async def _load_model(self, create: Callable, config: dict | None) -> None:
        loading = self._model.submit(keeping_limits(create), config)
        embedder = await asyncio.wrap_future(loading)
        if not self._closed:
            await self._store.run(self._history.attach_embedder, embedder)
            await self._store.run(self._history.remember_model, config or {})
            self._embedder = embedder

    async def _index_vectors(self) -> None:
        while await self._store.run(self._history.prepare_vectors):
            self._advance("vectors")
        size = _FIRST_BATCH
        while await self._store.run(self._history.vector_batch, 1):
            try:
                while not await self._store.run(self._history.take_turn):
                    await asyncio.sleep(TURN_POLL_SECONDS)
                size = await self._make_vectors(size)
            finally:
                self._history.end_turn()
            self._advance("vectors")

    async def _make_vectors(self, size: int) -> int:
        """Give the next rows their vectors; how many rows to take next."""
        batch = await self._store.run(self._history.vector_batch, size)
        if batch is None:
            return size
        made, missing = [], batch.missing
        if missing:
            started = time.monotonic()
            made = await asyncio.wrap_future(
                self._model.submit(self._embedder.encode, missing)
            )
            await self._record_tokens()
            if time.monotonic() - started < _BATCH_SECONDS / 2:
                size = min(size * 2, _LAST_BATCH)
            elif time.monotonic() - started > _BATCH_SECONDS * 2:
                size = max(size // 2, 1)
        await self._store.run(self._history.store_vectors, batch, made)
        return size

    async def _record_tokens(self) -> None:
        await self._store.run(record_tokens, self._store, self._asker, self._embedder)

    async def _tidy(self) -> None:
        started = time.monotonic()
        while await self._store.run(self._history.tidy_step):
            # Leave the store idle as long as the step kept it busy.
            await asyncio.sleep(time.monotonic() - started)
            started = time.monotonic()

    def _tidy_later(self) -> None:
        job = self._jobs.get("tidy")
        if job is None or job.task.done():
            job = self._jobs["tidy"] = _Job(self._tidy())
            job.task.add_done_callback(_note_failure)

    # -- search ------------------------------------------------------------

    async def search(
        self,
        query: str,
        *,
        names: list[str],
        config: dict | None,
        create_embedder: Callable,
        mode: str = "auto",
        k: int = 10,
        agent: str | None = None,
        wanted: HistoryFilter | None = None,
        semantic_fallback: bool = False,
        wait: float | None = None,
    ) -> tuple[SearchHits, str | None]:
        """Search the history of ``names``; ``(hits, notice)``.

        A model that fails or is too slow leaves a keyword search, except in
        ``semantic`` mode without ``semantic_fallback``, which raises. With
        ``wait`` a history not indexed after so many seconds is searched by
        keywords as far as it is; ``hits.reading`` then says how far, and
        ``hits.meaning`` how far a model is that needs longer.
        """
        if mode not in _MODES:
            raise ValueError(f"Unknown search mode {mode!r}")
        wanted = wanted or HistoryFilter.of(agent=agent)
        self._asker = names[0] if names else self._asker
        deadline = time.monotonic() + SEARCH_WAIT
        notices: list[str | None] = []
        reading = await self.prepare(names, SEARCH_WAIT if wait is None else wait)
        if wait is not None:
            deadline = time.monotonic() + wait
        if reading:
            notices.append(_reading_notice(*reading))
        meaning = None
        if mode != "fts" and not (reading and wait is not None):
            try:
                meaning, notice = await self._search_meaning(
                    query,
                    config,
                    create_embedder,
                    k if mode == "semantic" else k * 2,
                    wanted,
                    deadline,
                    strict=mode == "semantic",
                )
                notices.append(notice)
            except Exception as exc:
                if self._closed or (mode == "semantic" and not semantic_fallback):
                    raise
                reason = str(exc) or type(exc).__name__
                notices.append(keywords_only(exc))
                logger.warning("History search uses keywords only", error=reason)
        if meaning is None:
            hits = await self._store.run(self._by_keyword, query, k, wanted)
        elif mode == "semantic":
            hits = await self._store.run(self._history.results, meaning, wanted)
        else:
            hits = await self._store.run(self._by_both, query, meaning, k, wanted)
        hits.reading = reading
        if wait is not None and mode != "fts" and not reading:
            hits.meaning = await self._meaning_left()
        self._tidy_later()
        notices.append(hits.warning)
        return hits, "\n".join(notice for notice in notices if notice) or None

    async def _meaning_left(self) -> tuple[int, int] | None:
        """How many rows have a vector while the model is at work, else None."""
        jobs = [self._jobs[kind] for kind in _MODEL_JOBS if kind in self._jobs]
        if all(job.task.done() for job in jobs):
            return None
        return await self._store.run(self._history.vector_coverage)

    def _by_keyword(self, query: str, k: int, wanted: HistoryFilter) -> SearchHits:
        return self._history.keyword_results(
            *self._history.rank_keywords(query, k, wanted), wanted
        )

    def _by_both(
        self, query: str, meaning: list, k: int, wanted: HistoryFilter
    ) -> SearchHits:
        words, _ = self._history.rank_keywords(query, k * 2, wanted)
        return self._history.results(fuse([words, meaning], k), wanted)

    async def _search_meaning(
        self,
        query: str,
        config: dict | None,
        create: Callable,
        k: int,
        wanted: HistoryFilter,
        deadline: float,
        *,
        strict: bool,
    ) -> tuple[list | None, str | None]:
        """Rank by meaning; ``(None, None)`` when no model is configured."""
        if self._embedder is None and not await self._bring_up(
            "model", lambda: self._load_model(create, config), deadline, once=True
        ):
            raise TimeoutError("The embedding model is still loading")
        if isinstance(self._embedder, NullEmbedder):
            if strict:
                raise ValueError("semantic search needs an embedding model")
            return None, None
        failure, complete = None, False
        try:
            complete = await self._bring_up("vectors", self._index_vectors, deadline)
        except Exception as exc:
            failure = exc
        done, total = await self._store.run(self._history.vector_coverage)
        if total and not done:
            raise failure or TimeoutError("The embedding model is still running")
        encoding = asyncio.wrap_future(
            self._model.submit(self._embedder.encode_one, query)
        )
        # The model is known to answer, so a batch it is busy with ends soon.
        left = max(deadline - time.monotonic(), _BATCH_SECONDS * 4)
        vector = await asyncio.wait_for(encoding, left)
        await self._record_tokens()
        scan = await self._store.run(self._history.scan_vectors, vector, k, wanted)
        while scan is not None and await self._store.run(scan.step):
            pass
        notice = None
        if not complete and done < total:
            notice = f"Search by meaning covers {done * 100 // total}% of the history"
            notice += f": {failure}" if failure else "; the rest is being indexed."
        if scan is None:
            return [], notice
        hits = await self._store.run(self._history.visible, scan.hits(), wanted)
        return hits, notice


def _reading_notice(done: int, total: int) -> str:
    return (
        f"The history index is still being built: the oldest {done} of {total} "
        "events are searched. Search again later for the rest."
    )


def _note_failure(task: asyncio.Task) -> None:
    """Log a background failure; a search that waits for the job reports it."""
    if not task.cancelled() and task.exception() is not None:
        logger.debug("History index job failed", error=str(task.exception()))


def live_history_for_store(store: Any) -> LiveHistoryIndex:
    """Get or create the store-owned index on its affinity thread."""
    history = getattr(store, "_live_history", None)
    if history is None or history.closed:
        history = store._live_history = LiveHistoryIndex(store)
    return history
