"""Unit tests for :mod:`kohakuterrarium.session.readonly.live`."""

import asyncio
import sqlite3
import threading
from contextlib import closing

import pytest

import kohakuterrarium.session.readonly.live as live
from kohakuterrarium.core.conversation.continuation import (
    load_persisted_branch_view,
    persist_branch_view,
)
from kohakuterrarium.session.errors import EventRowsRemovedError, SessionViewClosedError
from kohakuterrarium.session.readonly.live import LiveReadView, read_beside
from kohakuterrarium.session.store import SessionStore


@pytest.fixture
def store(tmp_path):
    opened = SessionStore(tmp_path / "s.kohakutr")
    opened.init_meta("s", "agent", "/cfg", "/w", ["alice"])
    for turn in range(1, 41):
        for name in ("alice", "bob"):
            opened.append_event(
                name,
                "text_chunk",
                {"content": f"{name} {turn}"},
                turn_index=turn,
                branch_id=1,
            )
    opened.append_event("alice:attached:kid:1", "text_chunk", {"content": "kid"})
    opened.save_turn_rollup("alice", 1, {"tokens_in": 3})
    opened.save_turn_rollup("bob", 1, {"tokens_in": 4})
    yield opened
    opened.close(update_status=False)


@pytest.fixture
def one_chunk_slices(monkeypatch):
    """Every queued read returns after one small chunk of rows."""
    monkeypatch.setattr(live, "SLICE_SECONDS", 0)
    monkeypatch.setattr(live, "READ_CHUNK", 4)


def _texts(source, agent="alice"):
    return [event["content"] for event in source.get_events(agent)]


class TestLiveReadView:
    async def test_the_chosen_versions_are_the_stores(self, store):
        persist_branch_view(store, "alice", {1: 1, 2: 1})
        store.state["alice:scratchpad"] = {"kept": "elsewhere"}
        view = LiveReadView(store)
        persist_branch_view(store, "alice", {1: 2})
        assert load_persisted_branch_view(view, "alice") == {1: 1, 2: 1}
        assert load_persisted_branch_view(view, "bob") is None
        assert list(view.state) == ["alice:branch_view"]

    async def test_reads_match_the_store(self, store, one_chunk_slices):
        def read(source):
            meta = source.load_meta()
            names = ["alice", "bob", "alice:attached:kid:1", "nobody"]
            return (
                meta,
                [list(source._event_rows(name)) for name in names],
                [source.get_events(name) for name in names],
                [source.get_resumable_events(name) for name in names],
                [source.get_event_fields(name, ("content",)) for name in names],
                list(source._event_rows("alice", since_event_id=50)),
                source.discover_agents_from_events(),
                source.discover_attached_agents(),
                [source.list_turn_rollups(name) for name in names],
            )

        assert await read_beside(store, read) == await store.run(read, store)

    async def test_queued_writes_run_between_the_slices_of_a_read(
        self, store, one_chunk_slices
    ):
        order = []
        read_slice = LiveReadView._read_slice

        def observed(view, at, end):
            order.append("slice")
            if order.count("slice") == 2:
                # The creature writes while the reader still has most rows to go.
                store.submit(
                    lambda: order.append("write")
                    or store.append_event("alice", "text_chunk", {"content": "new"})
                )
            return read_slice(view, at, end)

        with pytest.MonkeyPatch.context() as patch:
            patch.setattr(LiveReadView, "_read_slice", observed)
            seen = await read_beside(store, _texts)
        assert order.index("write") < order.count("slice") - 1
        assert seen == [f"alice {turn}" for turn in range(1, 41)]
        assert await store.run(_texts, store) == [*seen, "new"]

    async def test_the_reader_runs_off_the_loop_and_off_the_store_worker(self, store):
        worker = await store.run(threading.get_ident)
        reader = await read_beside(store, lambda _view: threading.get_ident())
        assert reader not in (worker, threading.get_ident())

    async def test_a_row_removed_during_the_read_sends_it_to_the_store(
        self, store, one_chunk_slices
    ):
        sources = []

        def read(source):
            sources.append(type(source))
            if isinstance(source, LiveReadView):
                last = source._keys[-1]
                store.submit(store.events.delete, last).result()
                return _texts(source, "bob")
            return _texts(source, "bob")

        seen = await read_beside(store, read)
        assert sources == [LiveReadView, SessionStore]
        assert seen == [f"bob {turn}" for turn in range(1, 40)]

    async def test_an_unreadable_row_is_skipped_as_the_store_skips_it(self, tmp_path):
        path = tmp_path / "damaged.kohakutr"
        with closing(SessionStore(path)) as writer:
            for turn in range(1, 6):
                writer.append_event("alice", "text_chunk", {"content": f"c{turn}"})
        with closing(sqlite3.connect(path)) as conn:
            key, value = conn.execute(
                "SELECT key, value FROM events ORDER BY key LIMIT 1 OFFSET 2"
            ).fetchone()
            broken = bytearray(value)
            broken[2] ^= 0x7F
            conn.execute("UPDATE events SET value=? WHERE key=?", (bytes(broken), key))
            conn.commit()
        with closing(SessionStore(path)) as store:
            seen = await read_beside(store, _texts)
            assert seen == ["c1", "c2", "c4", "c5"]
            assert seen == await store.run(_texts, store)

    async def test_a_store_closed_during_the_read_is_reported(
        self, store, one_chunk_slices
    ):
        def read(view):
            rows = view._event_rows("alice")
            first = next(rows)
            store.close(update_status=False)
            return [first, *rows]

        with pytest.raises(SessionViewClosedError):
            await read_beside(store, read)

    async def test_strict_reads_are_refused(self, store):
        view = await store.run(LiveReadView, store)
        with pytest.raises(NotImplementedError):
            list(view._event_rows("alice", strict=True))

    async def test_removed_rows_raise_their_own_error(self, store):
        view = await store.run(LiveReadView, store)
        await store.run(store.events.delete, view._keys[-1])
        with pytest.raises(EventRowsRemovedError):
            await asyncio.to_thread(_texts, view, "bob")
