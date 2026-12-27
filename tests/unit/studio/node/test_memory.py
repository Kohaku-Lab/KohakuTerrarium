"""Notes that the user changes, for the pages that show them."""

import asyncio
import json

from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.core.memory.model import CREATURE
from kohakuterrarium.studio.node.attach.event_stream import StreamOutput
from kohakuterrarium.terrarium.engine.engine import Terrarium
from tests.helpers.machines.node_link import node_under_test


async def test_every_page_hears_of_a_change_and_not_what_it_says():
    engine = Terrarium()
    alice = await engine.add_creature(AgentConfig(name="alice"), io="none")
    async with node_under_test(engine, "local") as node:
        frames: asyncio.Queue = asyncio.Queue()
        page = StreamOutput("alice", frames, agent=alice.agent)
        alice.agent.output_router.add_secondary(page)
        first = alice.agent.scratchpad.notes.write("plan", "one", CREATURE)
        for text in ("two", "too late"):
            await node.service.node_call(
                "memory.write",
                {
                    "creature_id": alice.creature_id,
                    "name": "plan",
                    "text": text,
                    "base": first.id,
                },
                creature=alice.creature_id,
            )
        assert alice.agent.scratchpad.get("plan") == "two"
        heard = [frames.get_nowait() for _ in range(frames.qsize())]
        changed = [f for f in heard if f.get("activity_type") == "memory_changed"]
        assert len(changed) == 2, "the refused change is not one"
        assert "two" not in json.dumps(changed)
