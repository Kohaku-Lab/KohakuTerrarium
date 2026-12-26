"""Searching what was said in a session, running or saved."""

import asyncio
from pathlib import Path

import numpy as np
import pytest

from kohakuterrarium.errors import SessionNotFoundError
from kohakuterrarium.session.search.models.embedding import BaseEmbedder, NullEmbedder
from kohakuterrarium.session.search.source_events import StoredEvents
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.sessions.search import build as build_mod
from kohakuterrarium.studio.sessions.search import search as mem_mod
from kohakuterrarium.testing.terrarium import TestTerrariumBuilder
from tests.helpers.loop_witness import LoopWitness


def _said(path: Path) -> SessionStore:
    """An open session in which two things were said."""
    store = SessionStore(str(path))
    store.init_meta("sess", "agent", "/p", "/w", ["alice"])
    store.append_event("alice", "user_input", {"content": "hello world"})
    store.append_event("alice", "text_chunk", {"content": "general reply"})
    store.flush()
    return store


@pytest.mark.parametrize("runs", [True, False])
async def test_a_long_history_is_read_beside_the_event_loop(
    tmp_path, monkeypatch, runs
):
    path = tmp_path / "s.kohakutr"
    read, witness = StoredEvents.read, LoopWitness(asyncio.get_running_loop())

    def observed(self, start, stop):
        witness.observe()
        return read(self, start, stop)

    async with await TestTerrariumBuilder().with_creature("alice").build() as engine:
        store = _said(path)
        if runs:
            engine.get_creature("alice").agent.session_store = store
        else:
            store.close()
        monkeypatch.setattr(StoredEvents, "read", observed)
        out = await mem_mod.search_session_history(
            path, q="hello", mode="fts", engine=engine
        )
        engine.get_creature("alice").agent.session_store = None
        store.close()
    assert out["count"] == 1
    assert witness.never_blocked


@pytest.mark.parametrize("mode", ["semantic", "a mode nobody knows"])
async def test_a_saved_session_is_searched_by_words_when_it_cannot_by_meaning(
    tmp_path, monkeypatch, mode
):
    """The page offers to search by meaning before there is a model for it."""
    path = tmp_path / "s.kohakutr"
    _said(path).close()
    monkeypatch.setattr(mem_mod, "create_embedder", lambda _config: NullEmbedder())
    out = await mem_mod.search_session_history(path, q="hello", mode=mode)
    assert out["mode"] == mode
    assert [row["content"] for row in out["results"]] == ["hello world"]


async def test_a_search_makes_no_session_of_one_that_is_gone(tmp_path):
    with pytest.raises(SessionNotFoundError):
        await mem_mod.search_session_history(tmp_path / "gone.kohakutr", q="x")
    assert not list(tmp_path.glob("gone*"))


class _PaidModel(BaseEmbedder):
    """A hosted model that remembers what it was asked for."""

    model_name = "text-embedding-3-small"
    dimensions = 3

    def __init__(self):
        self.asked = []

    def encode(self, texts):
        self.asked += texts
        return np.array([[len(text), text.count("e"), 1] for text in texts], "float32")


async def test_vectors_in_the_session_file_are_not_paid_for_again(
    tmp_path, monkeypatch
):
    path = tmp_path / "s.kohakutr"
    _said(path).close()
    model = _PaidModel()
    for module in (build_mod, mem_mod):
        monkeypatch.setattr(module, "create_embedder", lambda config: model)
    build_mod.build_index(path, provider="api")
    assert sorted(model.asked) == ["general reply", "hello world"]
    store = SessionStore(path)
    store.append_event("alice", "user_input", {"content": "one more"})
    store.close()
    saved, model.asked = path.read_bytes(), []

    for asked in (["one more", "hello"], ["hello"]):
        out = await mem_mod.search_session_history(path, q="hello", mode="semantic")
        assert out["count"] == 3
        assert model.asked == asked
        model.asked = []
    status = build_mod.index_status(path)
    assert (status["vec_blocks"], status["embedder"]) == (3, "api")
    assert path.read_bytes() == saved
