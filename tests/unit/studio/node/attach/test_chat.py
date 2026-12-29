"""A client at a chat: whom its answers reach, and that it leaves nothing behind."""

import asyncio
import json
from types import SimpleNamespace

import pytest

from kohakuterrarium.core.channel import ChannelMessage
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.modules.output.event import OutputEvent
from kohakuterrarium.modules.output.router.router import OutputRouter
from kohakuterrarium.studio.attach.io import attach_io
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.testing.output import OutputRecorder
from kohakuterrarium.testing.terrarium import TestTerrariumBuilder
from tests.helpers.waiting import wait_until


class _Client:
    """A client that goes when it is told to, or when it is sent a ``goes_at``."""

    def __init__(self, goes_at=""):
        self.sent = []
        self._goes_at = goes_at
        self._says = asyncio.Queue()

    def says(self, **frame):
        self._says.put_nowait(frame)

    async def receive_json(self):
        if not (frame := await self._says.get()):
            raise RuntimeError("client went away")
        return frame

    async def send_text(self, text):
        await self.send_json(json.loads(text))

    async def send_json(self, frame):
        if frame["type"] == self._goes_at:
            raise RuntimeError("client went away")
        self.sent.append(frame)

    async def close(self, code=1000, reason=""):
        return None

    async def hears(self, **wanted):
        """The first frame with these values."""

        def found():
            return [f for f in self.sent if wanted.items() <= f.items()]

        await wait_until(found, what=str(wanted))
        return found()[0]


@pytest.fixture
async def team():
    """alice and bob in one session with a channel."""
    builder = TestTerrariumBuilder().with_creature("alice").with_creature("bob")
    builder = builder.with_channel("ch").with_connection("alice", "bob", channel="ch")
    engine = await builder.build()
    graph_id = engine.get_creature("alice").graph_id
    service = LocalTerrariumService(engine)
    yield SimpleNamespace(
        engine=engine,
        graph_id=graph_id,
        channel=engine._environments[graph_id].shared_channels.get("ch"),
        attach=lambda client: attach_io(client, service, graph_id, "alice"),
    )
    await engine.shutdown()


def _registrations(team):
    """What a connection adds to the session: outputs, channel and engine listeners."""
    return (
        [
            len(creature.agent.output_router._secondary_outputs)
            for creature in team.engine.list_creatures()
            if creature.name in ("alice", "bob")
        ],
        len(team.channel._on_send_callbacks),
        len(team.engine._subscribers),
    )


@pytest.mark.parametrize(
    "kind, names", [("ui_reply", "action_id"), ("widget_msg", "name")]
)
async def test_an_answer_reaches_the_member_that_asked(team, kind, names):
    """Both ask under one id, and the client names whom it answers."""
    asks = {}
    for name in ("alice", "bob"):
        agent = team.engine.get_creature(name).agent
        agent.output_router = OutputRouter(OutputRecorder())
        agent.output_router.widgets.bind_agent(agent)
        question = OutputEvent(type="confirm", interactive=True, id="q1")
        asks[name] = asyncio.create_task(agent.output_router.emit_and_wait(question))
    await asyncio.sleep(0)
    client = _Client()
    client.says(type=kind, event_id="q1", target="bob", **{names: "yes"})
    client.says(type=kind, event_id="q1", **{names: "no"})
    serving = asyncio.create_task(team.attach(client))
    async with asyncio.timeout(30):
        answers = {name: (await ask).action_id for name, ask in asks.items()}
    assert answers == {"bob": "yes", "alice": "no"}
    ack = "ui_reply_ack" if kind == "ui_reply" else "widget_ack"
    for name in ("bob", "alice"):
        await client.hears(type=ack, source=name)
    client.says()
    with pytest.raises(RuntimeError, match="client went away"):
        await serving


async def test_the_messages_of_a_channel_are_shown_with_their_times(team):
    """One that no client could read is left out, and holds nothing else up."""
    before = _registrations(team)
    await team.channel.send(ChannelMessage(sender="bob", content="earlier"))
    await team.channel.send(ChannelMessage(sender="bob", content=[object()]))
    client = _Client()
    serving = asyncio.create_task(team.attach(client))
    await client.hears(activity_type="session_info", source="bob")
    client.says()
    with pytest.raises(RuntimeError, match="client went away"):
        await serving
    (earlier,) = [f for f in client.sent if f["type"] == "channel_message"]
    assert (earlier["content"], earlier["history"]) == ("earlier", True)
    assert earlier["ts"] == team.channel.history[0].timestamp.timestamp()
    assert _registrations(team) == before


async def test_a_client_that_goes_before_it_is_served_leaves_nothing_behind(team):
    before = _registrations(team)
    with pytest.raises(RuntimeError, match="client went away"):
        await team.attach(_Client(goes_at="activity"))
    assert _registrations(team) == before


async def test_who_joins_is_shown_until_the_creature_of_the_client_goes(team):
    listeners = len(team.engine._subscribers)
    client = _Client()
    client.says(type="client_hello", renderers={"kt.ui": 1})
    serving = asyncio.create_task(team.attach(client))
    await client.hears(activity_type="session_info", source="bob")
    cat = await team.engine.add_creature(
        AgentConfig(name="cat"), graph=team.graph_id, io="none"
    )
    await client.hears(activity_type="session_info", source="cat")
    router = cat.agent.output_router
    assert router.ui_renderers() == {"kt.ui": 1}
    router.notify_activity("tool_call", "[bash] ls", {"job_id": "j1"})
    await client.hears(job_id="j1")
    told = [f["type"] for f in client.sent if f.get("job_id") == "j1"]
    assert sorted(told) == ["activity", "tool_call"], "each once"

    await team.engine.remove_creature("alice")
    await wait_until(lambda: router.ui_renderers() == {})
    client.says()
    await asyncio.wait([serving], timeout=10)
    assert serving.done() and len(team.engine._subscribers) == listeners
    serving.exception()
