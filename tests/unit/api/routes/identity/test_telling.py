"""Unit tests for ``api/routes/identity/telling.py``."""

import asyncio

from kohakuterrarium.api.routes.identity import telling
from kohakuterrarium.laboratory.node.apart.keeper import NodeStoppedError


class _Apart:
    """A service whose creatures run in a process of their own."""

    def __init__(self, answer):
        self.answer = answer

    def connected_nodes(self):
        return ()

    async def node_call(self, name, args=None, *, node):
        assert (name, args, node) == ("creatures.reload_credentials", {}, "_host")
        return await self.answer()


async def test_a_node_that_is_away_holds_nobody_up(monkeypatch):
    monkeypatch.setattr(telling, "TELL_SECONDS", 0.05)

    async def two():
        return 2

    async def stopped():
        raise NodeStoppedError("it waits to be started")

    services = [_Apart(two), _Apart(stopped), _Apart(asyncio.Event().wait), _Apart(two)]
    asking = telling.tell_nodes(services, "creatures.reload_credentials")
    assert await asyncio.wait_for(asking, 2) == [2, 2]
