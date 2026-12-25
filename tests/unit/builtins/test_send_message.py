"""``send_message`` of a creature whose own channel has the name of one of the graph."""

from pathlib import Path

import pytest

from kohakuterrarium.core.session import Session
from kohakuterrarium.modules.tool.base import ToolContext
from kohakuterrarium.terrarium.tools.send_message import SendMessageTool
from kohakuterrarium.testing.terrarium import TestTerrariumBuilder


@pytest.mark.parametrize("may_send", ["no", "wired", "privileged"])
async def test_the_channel_of_the_graph_decides_not_the_own_one(may_send):
    builder = TestTerrariumBuilder().with_creature("alpha").with_creature("bravo")
    builder = builder.with_channel("ops")
    if may_send == "wired":
        builder = builder.with_connection("alpha", "bravo", channel="ops")
    engine = await builder.build()
    try:
        alpha = engine.get_creature("alpha")
        alpha.is_privileged = may_send == "privileged"
        environment = engine.environment(alpha.graph_id)
        session = Session(key="alpha-private")
        own = session.channels.get_or_create("ops", channel_type="broadcast")
        context = ToolContext(
            agent_name="alpha",
            creature_id=alpha.creature_id,
            session=session,
            working_dir=Path("."),
            environment=environment,
        )

        result = await SendMessageTool().execute(
            {"channel": "ops", "message": "hello"}, context=context
        )

        of_graph = environment.shared_channels.get("ops")
        said = [message.content for message in of_graph.history]
        assert said == ([] if may_send == "no" else ["hello"])
        assert bool(result.error) is (may_send == "no")
        assert not list(own.history)
    finally:
        await engine.shutdown()
