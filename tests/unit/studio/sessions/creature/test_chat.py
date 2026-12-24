"""Unit tests for :mod:`kohakuterrarium.studio.sessions.creature.chat`."""

from types import SimpleNamespace
from unittest.mock import AsyncMock

from kohakuterrarium.studio.sessions.creature import chat as chat_mod

# ── history ───────────────────────────────────────────────────


class TestHistoryChannel:
    async def test_uses_service_boundary(self):
        service = SimpleNamespace(
            channel_history=AsyncMock(
                return_value=[
                    {
                        "sender": "alice",
                        "sender_id": "alice_1",
                        "content": "hi",
                        "message_id": "msg_2",
                        "reply_to": "msg_1",
                        "quote": {"sender": "human", "text": "say hi"},
                        "timestamp": 100.0,
                    }
                ]
            )
        )
        out = await chat_mod.history(service, "g", "ch:chat")
        assert out["creature_id"] == "ch:chat"
        assert out["events"] == [
            {
                "type": "channel_message",
                "channel": "chat",
                "sender": "alice",
                "sender_id": "alice_1",
                "content": "hi",
                "message_id": "msg_2",
                "reply_to": "msg_1",
                "quote": {"sender": "human", "text": "say hi"},
                "timestamp": 100.0,
                "ts": 100.0,
            }
        ]
        service.channel_history.assert_awaited_once_with("g", "chat")
