"""Wiring by the word ``root``."""

import pytest

from kohakuterrarium.terrarium.creature import ops as co
from kohakuterrarium.testing.terrarium import TestTerrariumBuilder

# ---------------------------------------------------------------------------


class TestWireCreatureOnEngine:

    async def test_root_means_the_privileged_one_or_nobody(self):
        t = await (
            TestTerrariumBuilder().with_creature("ann").with_channel("chat").build()
        )
        ann = t.get_creature("ann")
        try:
            with pytest.raises(KeyError, match="no privileged creature"):
                co.wire_creature_on_engine(t, ann.graph_id, "root", "chat", "listen")
            ann.is_privileged = True
            co.wire_creature_on_engine(t, ann.graph_id, "root", "chat", "listen")
            assert ann.listen_channels == ["chat"]
        finally:
            await t.shutdown()
