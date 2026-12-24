"""Unit tests for :mod:`kohakuterrarium.studio.sessions.search.search`."""

import asyncio
from pathlib import Path

import pytest

from kohakuterrarium.session.search.embedding import NullEmbedder
from kohakuterrarium.session.search.source_events import StoredEvents
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.sessions.search import search as mem_mod
from tests.helpers.loop_witness import LoopWitness

# ── search_session_history ────────────────────────────────────


class TestSearchSessionHistory:

    @staticmethod
    def _seed_store(path: Path) -> None:
        store = SessionStore(str(path))
        try:
            store.init_meta("sess", "agent", "/p", "/w", ["alice"])
            store.append_event("alice", "user_input", {"content": "hello world"})
            store.append_event("alice", "text_chunk", {"content": "general reply"})
            store.flush()
        finally:
            store.close()

    async def test_semantic_without_embedder_falls_back_to_fts(
        self, tmp_path, monkeypatch
    ):
        """Legacy HTTP contract: explicit ``semantic`` with no embedding
        model answers with FTS hits — NOT a SessionError (which the API
        adapter would surface as a 500).  ``HistoryIndex.search`` is
        strict post-E4; the studio adapter must degrade gracefully
        because the frontend's Find tab / StatePanel offer "semantic"
        before any index exists (regression caught by the old-vs-new
        differential probe)."""
        path = tmp_path / "s.kohakutr"
        self._seed_store(path)
        monkeypatch.setattr(
            mem_mod, "_live_store_for_path", lambda eng, p: (None, None)
        )
        monkeypatch.setattr(mem_mod, "create_embedder", lambda cfg: NullEmbedder())
        out = await mem_mod.search_session_history(
            path, q="hello", mode="semantic", k=5, agent=None, engine=None
        )
        # Payload echoes the REQUESTED mode (old wire shape) but the
        # results come from the FTS fallback.
        assert out["mode"] == "semantic"
        assert out["count"] == len(out["results"]) >= 1
        assert out["results"][0]["content"] == "hello world"

    async def test_unknown_mode_falls_back_to_fts(self, tmp_path, monkeypatch):
        """An unrecognised ``mode`` used to silently run FTS (200); the
        strict library now raises ValueError — the adapter must keep
        answering with FTS results instead of erroring."""
        path = tmp_path / "s.kohakutr"
        self._seed_store(path)
        monkeypatch.setattr(
            mem_mod, "_live_store_for_path", lambda eng, p: (None, None)
        )
        monkeypatch.setattr(mem_mod, "create_embedder", lambda cfg: NullEmbedder())
        out = await mem_mod.search_session_history(
            path, q="hello", mode="weird", k=5, agent=None, engine=None
        )
        assert out["mode"] == "weird"
        assert out["count"] == len(out["results"]) >= 1

    async def test_saved_search_does_not_block_event_loop(self, tmp_path, monkeypatch):
        # S5 negative case: a large saved session's full event scan runs in
        # a worker thread while the loop stays live.
        path = tmp_path / "slow-saved.kohakutr"
        store = SessionStore(str(path))
        try:
            store.init_meta("sess", "agent", "/p", "/w", ["alice"])
            store.append_event("alice", "user_input", {"content": "needle"})
            store.flush()
        finally:
            store.close()

        read = StoredEvents.read
        witness = LoopWitness(asyncio.get_running_loop())

        def observed_read(self, start, stop):
            witness.observe()
            return read(self, start, stop)

        monkeypatch.setattr(StoredEvents, "read", observed_read)
        monkeypatch.setattr(
            mem_mod, "_live_store_for_path", lambda eng, p: (None, None)
        )

        out = await mem_mod.search_session_history(path, q="needle", mode="fts")
        assert out["count"] >= 1
        assert witness.never_blocked, "saved search blocked the event loop"
        from kohakuterrarium.session.search.index import HistoryIndex

        memory = HistoryIndex(str(path))
        try:
            hit = memory.search("needle", mode="fts")[0]
            assert hit.source_ref == "alice:e000000" and hit.source_fingerprint
        finally:
            memory.close()

    async def test_live_search_does_not_block_event_loop(self, tmp_path, monkeypatch):
        # S5 negative case: a live store's search dispatches onto the
        # store's affinity thread instead of the caller's loop.
        path = tmp_path / "slow-live.kohakutr"
        live_store = SessionStore(str(path))
        try:
            live_store.init_meta("sess", "agent", "/p", "/w", ["alice"])
            live_store.append_event("alice", "user_input", {"content": "needle"})
            live_store.flush()
        except Exception:
            live_store.close()
            raise

        read = StoredEvents.read
        witness = LoopWitness(asyncio.get_running_loop())

        def observed_read(self, start, stop):
            witness.observe()
            return read(self, start, stop)

        monkeypatch.setattr(StoredEvents, "read", observed_read)
        monkeypatch.setattr(
            mem_mod, "_live_store_for_path", lambda eng, p: (None, live_store)
        )
        try:
            out = await mem_mod.search_session_history(path, q="needle", mode="fts")
            assert out["count"] >= 1
            assert witness.never_blocked, "live search blocked the event loop"
        finally:
            live_store.close()

    async def test_missing_path_raises_not_found_without_creating_it(self, tmp_path):
        from kohakuterrarium.errors import SessionNotFoundError

        ghost = tmp_path / "ghost.kohakutr"
        with pytest.raises(SessionNotFoundError):
            await mem_mod.search_session_history(
                ghost, q="x", mode="fts", k=5, agent=None, engine=None
            )
        # The audit defect: the lookup minted an empty .kohakutr.
        assert not ghost.exists()
