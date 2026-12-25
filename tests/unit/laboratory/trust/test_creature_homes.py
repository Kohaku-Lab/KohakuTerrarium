"""A creature belongs to the worker that runs it, through real sockets."""

import pytest

from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.machines.answers.terrarium.runtime import (
    TerrariumRuntimeAdapter,
)
from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.terrarium.multi_node.routing import GraphHomeIntegrityError
from kohakuterrarium.terrarium.multi_node.service import MultiNodeTerrariumService
from kohakuterrarium.terrarium.service.wire import pack_creature_info
from tests.helpers.machines.lab_sockets import Heard, laboratory

pytestmark = pytest.mark.timeout(60)


async def test_a_worker_cannot_name_the_creature_of_another_as_its_own():
    async with laboratory("w1", "w2") as (host, w1, w2):
        service = MultiNodeTerrariumService(host=host)
        engine = Terrarium()
        TerrariumRuntimeAdapter(engine, w1)
        try:
            alice = await engine.add_creature(AgentConfig(name="alice"))
            service.add_remote("w1")
            (info,) = await service.list_creatures()
            row = pack_creature_info(info)
            answer = {"creatures": [row], "creature_info": row}
            heard = Heard(w2, "terrarium.runtime", answer)
            service.add_remote("w2")

            assert await service.list_creatures() == (info,)
            answer["creature_info"] = {**row, "graph_id": "own"}
            named = await service.add_creature(AgentConfig(name="bob"), on_node="w2")
            assert named.creature_id == alice.creature_id
            asked = len(heard.messages)
            assert (await service.creature_status(alice.creature_id))["name"] == "alice"
            assert len(heard.messages) == asked
            nodes = {entry[1] for entry in service._creature_name_cache["alice"]}
            assert nodes == {"w1"}

            # Nor can it put a creature of its own into the graph of another.
            guest = {**row, "creature_id": "guest", "name": "guest"}
            answer["creatures"], answer["creature_info"] = [guest], guest
            assert await service.list_creatures() == (info,)
            with pytest.raises(GraphHomeIntegrityError):
                await service.add_creature(AgentConfig(name="guest"), on_node="w2")
            assert "guest" not in service._creature_name_cache
            answer["creatures"] = [row]

            # Its own worker says it is gone: then the other one may have it.
            await engine.remove_creature(alice.creature_id)
            await service.list_creatures()
            assert service._home[alice.creature_id] == "w2"
        finally:
            await engine.shutdown()
