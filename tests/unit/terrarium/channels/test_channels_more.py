"""Two graphs that cannot be one stay as they are."""

import pytest

from kohakuterrarium.errors import SessionNotResumableError
from kohakuterrarium.terrarium.channels import channels as channels_mod
from kohakuterrarium.testing.terrarium import TestTerrariumBuilder

# ── connect/disconnect via real engine (merge path) ──────────


class TestConnectMerge:

    async def test_persisted_duplicate_names_fail_before_merge(self):
        t = await (
            TestTerrariumBuilder()
            .with_creature("alice")
            .with_creature("bob")
            .with_separate_graphs()
            .build()
        )
        try:
            t.get_creature("bob").name = "alice"
            before = {c.creature_id: c.graph_id for c in t.list_creatures()}
            for graph in t.list_graphs():
                t._session_stores[graph.graph_id] = object()

            with pytest.raises(SessionNotResumableError, match="duplicate"):
                await channels_mod.ensure_same_graph(t, "alice", "bob")

            assert {c.creature_id: c.graph_id for c in t.list_creatures()} == before
        finally:
            t._session_stores.clear()
            await t.shutdown()
