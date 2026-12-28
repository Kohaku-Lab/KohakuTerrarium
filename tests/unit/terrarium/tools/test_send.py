"""``group_send`` and ``send_channel`` on a live engine."""

from dataclasses import replace

import pytest

from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.terrarium.creature.ops import wire_creature_on_engine
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.tools.send import GroupSendTool, SendChannelTool
from kohakuterrarium.testing.llm import ScriptedLLM
from tests.unit.terrarium.tools.team import call, context_of, family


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


NEXT_MODEL = "openai/gpt-5.4-nano"


class _SwitchedWhileItWrites(ScriptedLLM):
    """Its creature gets another model once its answer has begun."""

    _llm_identifier = "openai/first@reasoning=high"

    async def chat(self, messages, **kwargs):
        async for piece in super().chat(messages, **kwargs):
            yield piece
            if self.call_count == 1:
                self.creature.agent.switch_model(NEXT_MODEL)


async def test_a_message_keeps_the_model_that_wrote_it(tmp_path):
    """Faults: a message under the model its creature has since; one that a sub-agent
    wrote with a model of its own under that of the creature; the name lost on disk."""
    writer = _SwitchedWhileItWrites(
        ["[/send_channel]\n@@channel=plan\n@@message=one\n[send_channel/]", "Done."]
    )
    config = AgentConfig(name="ann", tool_format="bracket")
    async with Terrarium(session_dir=str(tmp_path)) as engine:
        ann = writer.creature = await engine.add_creature(config, llm=writer, io="none")
        await engine.add_channel(ann.graph_id, "plan")
        wire_creature_on_engine(engine, ann.graph_id, ann.creature_id, "plan", "send")
        await ann.agent.run("Go")
        context = replace(context_of(engine, ann), agent=ann.agent)
        for text, helper in (("two", ""), ("three", "explore")):
            args = {"channel": "plan", "message": text}
            asked = replace(context, subagent=helper)
            sent = await SendChannelTool()._execute(args, context=asked)
            assert not sent.error
        store = ann.agent.session_store
        rows = await store.run(store.get_channel_messages, "plan")
        assert [(row["content"], row["model"]) for row in rows] == [
            ("one", "openai/first@reasoning=high"),
            ("two", NEXT_MODEL),
            ("three", None),
        ]
