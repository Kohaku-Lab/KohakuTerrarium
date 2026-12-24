"""Unit tests for :mod:`kohakuterrarium.studio.sessions.topology`."""

import pytest

from kohakuterrarium.studio.sessions import topology as topology_mod
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.testing.terrarium import TestTerrariumBuilder

# ── engine-direct APIs (list_channels, channel_info, send_to_channel) ─


class TestSendToChannel:
    async def test_the_message_reaches_the_channel_of_the_session(self):
        engine = await (
            TestTerrariumBuilder().with_creature("alice").with_channel("ch").build()
        )
        service = LocalTerrariumService(engine)
        graph_id = engine.get_creature("alice").graph_id
        channel = engine._environments[graph_id].shared_channels.get("ch")
        sent = []
        channel.on_send(lambda _name, message: sent.append(message))
        try:
            answer = await topology_mod.send_to_channel(
                service, graph_id, "ch", "hi", "alice"
            )
            assert [(m.content, m.sender, m.message_id) for m in sent] == [
                ("hi", "alice", answer.message_id)
            ]
            with pytest.raises(KeyError, match="ghost"):
                await topology_mod.send_to_channel(service, "ghost", "ch", "hi")
            with pytest.raises(ValueError, match="Channel"):
                await topology_mod.send_to_channel(service, graph_id, "ghost", "hi")
        finally:
            await engine.shutdown()
