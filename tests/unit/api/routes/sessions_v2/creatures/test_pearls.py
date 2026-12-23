"""The pearls of a whole session in one answer."""

import asyncio
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from kohakuterrarium.api.routes.sessions_v2.creatures import pearls


class _Service:
    """Creatures of two sessions; ``gone`` fails and ``silent`` never answers."""

    async def list_creatures(self):
        rows = [("a", "g1"), ("b", "g1"), ("gone", "g1"), ("silent", "g1"), ("z", "g2")]
        return tuple(SimpleNamespace(creature_id=c, graph_id=g) for c, g in rows)

    async def list_pearls(self, creature_id):
        if creature_id == "gone":
            raise KeyError(creature_id)
        if creature_id == "silent":
            await asyncio.Event().wait()
        return {"recorded": True, "pearls": [creature_id]}


async def test_what_cannot_be_read_is_left_out(monkeypatch):
    monkeypatch.setattr(pearls, "SESSION_READ_SECONDS", 0.05)
    answer = await pearls.list_session_pearls("g1", _Service())
    assert answer["creatures"] == {
        cid: {"recorded": True, "pearls": [cid]} for cid in ("a", "b")
    }


async def test_an_unknown_session_is_not_found():
    with pytest.raises(HTTPException) as caught:
        await pearls.list_session_pearls("g9", _Service())
    assert caught.value.status_code == 404
