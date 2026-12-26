"""Unit tests for :mod:`kohakuterrarium.studio.node.sessions.facts`."""

import pytest

from kohakuterrarium.session.readonly.view import SessionReadView
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.node.sessions.facts import live_facts
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.testing.terrarium import TestTerrariumBuilder
from kohakuterrarium.utils.file.look import file_key


async def test_a_running_session_tells_its_metadata_without_its_file_being_opened(
    tmp_path, monkeypatch
):
    engine = await TestTerrariumBuilder().with_creature("alice").build()
    (graph_id,) = [graph.graph_id for graph in engine.list_graphs()]
    store = engine._session_stores[graph_id] = SessionStore(tmp_path / "a.kohakutr")
    store.init_meta(graph_id, "agent", "", str(tmp_path), ["alice"])
    monkeypatch.setattr(
        SessionReadView, "__init__", lambda *a, **k: pytest.fail("opened the file")
    )
    try:
        store.meta["name"] = "First"
        service = LocalTerrariumService(engine)
        fact = (await live_facts(service))[graph_id]
        assert fact["path"] == str(store.path)
        assert fact["key"] == file_key(store.path)
        assert fact["meta"]["name"] == "First"
        store.meta["name"] = "Second"
        fact = (await live_facts(service))[graph_id]
        assert fact["meta"]["name"] == "Second" and not fact["unread"]

        class Held(dict):
            def get_many(self, _keys, _default):
                raise OSError("database is locked")

            def __getitem__(self, key):
                raise OSError("database is locked")

        monkeypatch.setattr(store, "meta", Held())
        assert (await live_facts(service))[graph_id]["unread"]
    finally:
        await engine.shutdown()
