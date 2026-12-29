"""Live search: isolation of model work, kept progress, deadlines and closing."""

import asyncio
import threading
from types import SimpleNamespace

import numpy as np
import pytest

from kohakuterrarium.session.search import async_search as live_module
from kohakuterrarium.session.search import index as index_module
from kohakuterrarium.session.search import write_lock
from kohakuterrarium.session.search.async_search import (
    _ModelThread,
    live_history_for_store,
)
from kohakuterrarium.session.search.index_files import index_file
from kohakuterrarium.session.search.models.embedding import BaseEmbedder, NullEmbedder
from kohakuterrarium.session.search.results import HistoryFilter
from kohakuterrarium.session.search.write_lock import IndexWriteLock
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.sessions.search import search as memory_search

from tests.unit.session.search.former_index import write_former_index

# Budget for work that must finish; never a bound on how fast it finishes.
SETTLE = 30
# A blocked model call outlives every SETTLE wait unless the test releases it.
HOLD = 120


class Embedder(BaseEmbedder):
    dimensions = 2
    model_name = "ones"

    def encode(self, texts):
        return np.ones((len(texts), 2), dtype=np.float32)


class Gate:
    """A model call that waits until the test lets it go on."""

    def __init__(self):
        self.entered, self.release = threading.Event(), threading.Event()
        self.left = threading.Event()

    def __call__(self):
        self.entered.set()
        try:
            assert self.release.wait(HOLD)
        finally:
            self.left.set()


@pytest.fixture
def gate():
    gate = Gate()
    yield gate
    gate.release.set()


@pytest.fixture
def store(tmp_path):
    store = SessionStore(tmp_path / "memory.kohakutr")
    store.init_meta("s", "agent", "", str(tmp_path), ["alice", "bob"])
    for name in ("alice", "bob"):
        store.append_event(name, "user_input", {"content": f"{name} needle"})
    yield store
    store.close(update_status=False)


@pytest.fixture
async def memory(store):
    return await store.run(live_history_for_store, store)


async def search(memory, create, query="needle", **kwargs):
    return await memory.search(
        query, names=["alice", "bob"], config={}, create_embedder=create, **kwargs
    )


async def stats(memory):
    return await memory._store.run(memory._history.get_stats)


async def test_concurrent_searches_share_one_model_and_one_index(store, memory):
    calls = []

    def create(config):
        calls.append(config)
        return Embedder()

    for hits, notice in await asyncio.gather(
        *(search(memory, create) for _ in range(3))
    ):
        assert notice is None
        assert {hit.content for hit in hits} == {"alice needle", "bob needle"}
    assert (await stats(memory))["vec_blocks"] == 2
    await store.run(store.append_event, "bob", "user_input", {"content": "new needle"})
    await search(memory, create, mode="fts")
    hits, _ = await search(memory, create, mode="semantic", agent="bob")
    assert {hit.content for hit in hits} == {"bob needle", "new needle"}
    assert len(calls) == 1
    assert (await stats(memory))["vec_blocks"] == 3


async def test_filters_reach_both_kinds_of_search(store, memory):
    store.append_event("bob", "tool_result", {"name": "bash", "output": "needle out"})
    for mode in ("fts", "semantic", "auto"):
        wanted = HistoryFilter.of(types=["tool_result"])
        hits, _ = await search(memory, lambda _: Embedder(), mode=mode, wanted=wanted)
        assert [hit.content for hit in hits] == ["[result:bash] needle out"]


async def test_a_slow_model_load_leaves_keywords_and_is_waited_for_once(
    store, memory, gate, monkeypatch
):
    monkeypatch.setattr(live_module, "SEARCH_WAIT", 0.3)
    calls = []

    def create(config):
        calls.append(config)
        gate()
        return Embedder()

    for _ in range(2):
        hits, notice = await search(memory, create)
        assert {hit.content for hit in hits} == {"alice needle", "bob needle"}
        assert "keyword search" in notice and "still loading" in notice
    # Who asks to wait no longer hears how far the model is; words need none.
    hits, _ = await search(memory, create, wait=0.05)
    assert len(hits) == 2 and hits.reading is None and hits.meaning == (0, 2)
    hits, notice = await search(memory, create, mode="fts", wait=0.05)
    assert len(hits) == 2 and notice is None and hits.meaning is None
    with pytest.raises(TimeoutError, match="still loading"):
        await search(memory, create, mode="semantic")
    assert len(calls) == 1
    # The load goes on; the search after it uses the model.
    gate.release.set()
    await asyncio.wait_for(asyncio.wait({memory._jobs["model"].task}), SETTLE)
    monkeypatch.setattr(live_module, "SEARCH_WAIT", SETTLE)
    hits, notice = await search(memory, create, mode="semantic", wait=SETTLE)
    assert len(hits) == 2 and notice is None and len(calls) == 1
    assert hits.meaning is None


async def test_vectors_made_before_the_deadline_are_kept_and_searched(
    store, memory, gate, monkeypatch
):
    monkeypatch.setattr(live_module, "_FIRST_BATCH", 1)
    monkeypatch.setattr(live_module, "_LAST_BATCH", 1)
    encoded = []

    class Slow(Embedder):
        def encode(self, texts):
            if encoded:
                gate()
            encoded.extend(texts)
            return super().encode(texts)

        def encode_one(self, text):
            return np.ones(2, dtype=np.float32)

    monkeypatch.setattr(live_module, "SEARCH_WAIT", 0.5)
    with pytest.raises(TimeoutError):
        # The model is busy with the second batch, so the query has to wait.
        monkeypatch.setattr(live_module, "_BATCH_SECONDS", 0.05)
        await search(memory, lambda _: Slow(), mode="semantic")
    assert encoded == ["alice needle"]
    assert (await stats(memory))["vec_blocks"] == 1
    # A search does not wait for a batch that another search gave up on.
    gate.release.set()
    await asyncio.wait_for(asyncio.wait({memory._jobs["vectors"].task}), SETTLE)
    monkeypatch.setattr(live_module, "SEARCH_WAIT", SETTLE)
    hits, notice = await search(memory, lambda _: Slow(), mode="semantic")
    assert len(hits) == 2 and notice is None
    assert encoded == ["alice needle", "bob needle"]


async def test_a_partly_encoded_history_is_searched_with_a_notice(
    store, memory, monkeypatch
):
    monkeypatch.setattr(live_module, "_FIRST_BATCH", 1)

    class Failing(Embedder):
        calls = 0

        def encode(self, texts):
            Failing.calls += 1
            if Failing.calls == 2:
                raise OSError("quota used up")
            return super().encode(texts)

        def encode_one(self, text):
            return np.ones(2, dtype=np.float32)

    hits, notice = await search(memory, lambda _: Failing(), mode="semantic")
    assert [hit.content for hit in hits] == ["alice needle"]
    assert "50%" in notice and "quota used up" in notice


async def test_a_history_that_is_still_being_indexed_answers_with_a_notice(
    store, memory, gate, monkeypatch
):
    monkeypatch.setattr(index_module, "STEP_EVENTS", 1)
    monkeypatch.setattr(live_module, "SEARCH_WAIT", 0.3)
    real, seen = memory._history.index_step, []

    async def slow_run(fn, *args):
        if fn == real_step:
            seen.append(args)
            if len(seen) == 2:
                await asyncio.to_thread(gate)
        return await run(fn, *args)

    run, real_step = store.run, real
    monkeypatch.setattr(store, "run", slow_run)
    hits, notice = await search(memory, None, mode="fts")
    assert [hit.content for hit in hits] == ["alice needle"]
    assert "oldest 1 of 2 events" in notice
    # Somebody who does not wait gets the same at once, whatever was asked for: the
    # model would only see the part that is indexed.
    hits, _ = await asyncio.wait_for(search(memory, None, mode="auto", wait=0), 30)
    assert [hit.content for hit in hits] == ["alice needle"]
    assert hits.reading == await memory.prepare(["alice", "bob"]) == (1, 2)
    gate.release.set()
    assert await memory.prepare(["alice", "bob"], SETTLE) is None
    monkeypatch.setattr(live_module, "SEARCH_WAIT", SETTLE)
    hits, notice = await search(memory, None, mode="fts")
    assert len(hits) == 2 and notice is None


async def test_a_search_answers_while_another_process_writes_the_index(
    store, memory, monkeypatch
):
    await search(memory, None, mode="fts")
    monkeypatch.setattr(write_lock, "WRITE_WAIT", 0.05)
    await store.run(store.append_event, "bob", "user_input", {"content": "new needle"})
    with IndexWriteLock(str(index_file(store.path))):
        hits, notice = await search(memory, None, mode="fts")
    assert len(hits) == 2 and "oldest 2 of 3 events" in notice
    hits, notice = await search(memory, None, mode="fts")
    assert len(hits) == 3 and notice is None


async def test_a_cancelled_search_leaves_its_indexing_running(
    store, memory, gate, monkeypatch
):
    class Slow(Embedder):
        def encode(self, texts):
            gate()
            return super().encode(texts)

    task = asyncio.create_task(search(memory, lambda _: Slow()))
    assert await asyncio.to_thread(gate.entered.wait, SETTLE)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    gate.release.set()
    await asyncio.wait_for(asyncio.wait({memory._jobs["vectors"].task}), SETTLE)
    assert (await stats(memory))["vec_blocks"] == 2


async def test_closing_does_not_wait_for_the_model_and_takes_nothing_from_it(
    store, memory, gate
):
    def create(_):
        gate()
        return Embedder()

    task = asyncio.create_task(search(memory, create))
    assert await asyncio.to_thread(gate.entered.wait, SETTLE)
    await asyncio.wait_for(asyncio.to_thread(store.close, update_status=False), SETTLE)
    assert not gate.left.is_set()
    gate.release.set()
    await asyncio.gather(task, return_exceptions=True)
    assert await asyncio.to_thread(gate.left.wait, SETTLE)
    assert memory._embedder is None and not memory._history.embeds
    with pytest.raises(RuntimeError, match="closed"):
        memory._model.submit(Embedder)


@pytest.mark.parametrize("provider", ["none", "error"])
async def test_modes_without_a_model(memory, provider):
    def create(_):
        if provider == "error":
            raise ValueError("model unavailable")
        return NullEmbedder()

    hits, notice = await search(memory, create)
    assert len(hits) == 2
    assert bool(notice) == (provider == "error")
    with pytest.raises(ValueError):
        await search(memory, create, mode="semantic")
    hits, notice = await search(memory, create, mode="semantic", semantic_fallback=True)
    assert len(hits) == 2 and notice
    with pytest.raises(ValueError, match="Unknown search mode"):
        await search(memory, create, mode="invalid")


async def test_the_former_index_is_replaced_and_removed_in_the_background(tmp_path):
    path = tmp_path / "old.kohakutr"
    texts = [f"needle {n}" for n in range(300)]
    store = SessionStore(path)
    store.init_meta("s", "agent", "", str(tmp_path), ["alice"])
    for text in texts:
        store.append_event("alice", "user_input", {"content": text})
    write_former_index(path, {"alice": texts}, vectors={texts[0]: [1, 0]})
    try:
        memory = await store.run(live_history_for_store, store)
        hits, notice = await memory.search(
            "needle",
            names=["alice"],
            config=None,
            create_embedder=None,
            mode="fts",
            k=400,
        )
        assert len(hits) == 300 and notice is None
        await asyncio.wait_for(asyncio.wait({memory._jobs["tidy"].task}), SETTLE)
        assert not memory._history._previous.exists
    finally:
        store.close(update_status=False)


async def test_studio_live_search_uses_same_isolation_and_cache(
    store, gate, monkeypatch
):
    agent = SimpleNamespace(session_store=store, config=None)
    engine = SimpleNamespace(list_creatures=lambda: [SimpleNamespace(agent=agent)])

    def create(_):
        gate()
        return Embedder()

    monkeypatch.setattr(memory_search, "create_embedder", create)
    task = asyncio.create_task(
        memory_search.search_session_history(store.path, q="needle", engine=engine)
    )
    assert await asyncio.to_thread(gate.entered.wait, SETTLE)
    result = await asyncio.wait_for(
        memory_search.search_session_history(
            store.path, q="needle", mode="fts", engine=engine
        ),
        SETTLE,
    )
    # The keyword search answered while the model load is still blocked.
    assert not gate.left.is_set()
    assert {hit["content"] for hit in result["results"]} == {
        "alice needle",
        "bob needle",
    }
    gate.release.set()
    assert (await task)["count"] == 2
    assert (await stats(store._live_history))["vec_blocks"] == 2


async def test_a_saved_session_gets_its_vectors_over_several_searches(
    store, monkeypatch
):
    path = store.path
    store.close(update_status=False)
    monkeypatch.setattr(memory_search, "create_embedder", lambda _: Embedder())
    monkeypatch.setattr(memory_search, "MODEL_SLICE", 0)
    monkeypatch.setattr(index_module, "ENCODE_ROWS", 1)

    async def ask():
        return await memory_search.search_session_history(path, q="needle", wait=0)

    answers = [await ask()]
    while (left := answers[-1]).get("reading") or left.get("meaning"):
        assert len(answers) < 10
        answers.append(await ask())
    assert {"done": 1, "total": 2} in [one.get("meaning") for one in answers]
    assert answers[-1]["count"] == 2


async def test_the_model_thread_goes_on_after_an_error_and_ends_when_closed():
    model = _ModelThread()

    def fail():
        raise ValueError("external model error")

    with pytest.raises(ValueError, match="external model error"):
        await asyncio.wrap_future(model.submit(fail))
    assert await asyncio.wrap_future(model.submit(lambda: 42)) == 42
    model.close()
    with pytest.raises(RuntimeError, match="closed"):
        model.submit(lambda: 43)
    await asyncio.to_thread(model._thread.join, SETTLE)
    assert not model._thread.is_alive()
