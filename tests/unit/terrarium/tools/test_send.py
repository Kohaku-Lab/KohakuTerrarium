"""``group_send`` and ``send_channel`` on a live engine."""

import pytest

from kohakuterrarium.terrarium.tools.send import GroupSendTool, SendChannelTool
from tests.unit.terrarium.tools.team import call, family


@pytest.fixture
async def engine():
    engine = await family(start=True)
    yield engine
    await engine.shutdown()


async def test_a_message_that_cannot_arrive_names_the_reason(engine):
    await engine.get_creature("aide").agent.stop()
    for to, reason in (
        ("ghost", "there is no creature"),
        ("root", "cannot target the caller itself"),
        ("aide", "is not running"),
    ):
        _, error = await call(engine, "root", GroupSendTool, to=to, message="m")
        assert reason in error, to


async def test_the_receiver_has_the_message_when_the_call_returns(engine):
    """The message carries its notice, which is shown when a turn takes it."""
    sent, error = await call(engine, "root", GroupSendTool, to="lead", message="hi")
    assert error is None and sent["delivered"] is True
    (event,) = engine.get_creature("lead").agent.processed_events
    assert "hi" in event.prompt_override
    assert event.notice.activity == "wire_inbound"
    meta = event.notice.metadata
    assert (meta["from"], meta["to"]) == ("root", "lead")
    assert meta["content_preview"] == "hi"
    assert "turn_index" not in meta


async def test_who_is_not_on_a_channel_reads_how_to_join_it(engine):
    graph_id = engine.get_creature("root").graph_id
    await engine.add_channel(graph_id, "own", creator="lead", closed=True)
    for channel, way in (
        ("shared", "Join it with group_channel(action='wire', channel='shared'"),
        ("own", "Channel `own` is closed. Ask `lead`"),
    ):
        _, error = await call(
            engine, "stranger", SendChannelTool, channel=channel, message="m"
        )
        assert way in error
