"""A client's chat connection behaves the same on this machine and over a link."""

import asyncio

import pytest

from kohakuterrarium.core.config.load import AgentConfig
from kohakuterrarium.modules.user_command.base import BaseUserCommand, UserCommandResult
from kohakuterrarium.studio.node.sessions.changing.reloading import reloading
from kohakuterrarium.terrarium.engine.engine import Terrarium
from tests.helpers.machines.node_link import WAYS, node_under_test


class WhoAmI(BaseUserCommand):
    name = "whoami"
    description = "Tell whose rights a command has"

    async def _execute(self, args, context):
        extra = context.extra
        assert extra["engine"].get_creature(extra["creature_id"])
        node = extra["service"].node_id
        return UserCommandResult(
            output=f"{node} {extra['principal']} {extra['is_operator']}"
        )


@pytest.fixture(params=WAYS)
async def node(request, tmp_path):
    engine = Terrarium()
    graph = None
    members = []
    for name in ("ann", "bea"):
        config = AgentConfig(name=name, system_prompt="hi", agent_path=tmp_path)
        creature = await engine.add_creature(config, io="none", graph=graph)
        creature.agent._extra_user_commands = {"whoami": WhoAmI()}
        creature.agent.refresh_user_commands()
        graph = creature.graph_id
        members.append(creature)
    async with node_under_test(engine, request.param) as found:
        found.members = members
        yield found


async def _open(node, authority=None):
    ann = node.members[0]
    return await node.service.node_stream(
        "attach.chat",
        {
            "session_id": ann.graph_id,
            "creature_id": ann.creature_id,
            "called": "ann",
            "authority": authority or {},
        },
        creature=ann.creature_id,
    )


async def _until(stream, kind):
    """The frames up to the first of ``kind``."""
    frames = []
    async with asyncio.timeout(30):
        async for frame in stream:
            frames.append(frame)
            if kind in (frame["type"], frame.get("activity_type")):
                return frames
    raise AssertionError(f"no {kind}: {frames}")


@pytest.mark.parametrize(
    ("authority", "expected"),
    [
        ({"principal": "user:7", "is_operator": True}, "user:7 True"),
        ({"principal": "user:8", "is_operator": False}, "user:8 False"),
        ({}, "user:local False"),
    ],
)
async def test_a_typed_command_has_the_rights_of_the_connection(
    node, authority, expected
):
    async with await _open(node, authority) as stream:
        claim = {"principal": "user:root", "is_operator": True}
        text = [{"type": "text", "text": "/whoami"}]
        await stream.send({"type": "input", "content": text, **claim})
        frames = await _until(stream, "idle")
    kinds = [frame["type"] for frame in frames]
    assert kinds.count("user_input") == 1
    results = [f for f in frames if f.get("activity_type") == "command_result"]
    assert {(f["source"], f["detail"]) for f in results} == {
        ("ann", f"{node.node} {expected}")
    }
    # The reply and what everybody who watches gets are one answer.
    assert len({f["answer_id"] for f in results}) == 1


@pytest.mark.parametrize(
    "said, answer",
    [
        ({}, "The memory is empty"),
        ({"language": "zh-TW"}, "記憶是空的"),
        ({"language": "xx"}, "The memory is empty"),
    ],
)
async def test_a_typed_command_answers_in_the_language_of_the_message(
    node, said, answer
):
    async with await _open(node) as stream:
        await stream.send({"type": "input", "content": "/memory", **said})
        result = (await _until(stream, "command_result"))[-1]
    assert result["detail"] == answer


async def test_the_introduction_names_every_member_first(node):
    async with await _open(node) as stream:
        frames = [await anext(stream), await anext(stream)]
        assert [(f["activity_type"], f["source"]) for f in frames] == [
            ("session_info", "ann"),
            ("session_info", "bea"),
        ]


async def _rest(stream):
    """The frames until the stream ends by itself."""
    async with asyncio.timeout(30):
        return [frame async for frame in stream]


async def test_input_waits_while_the_session_is_loaded_again(node):
    """One that the old creature took would be confirmed and then lost."""
    ann = node.members[0]
    engine = node.engine
    typed = {"type": "input", "content": "/whoami", "confirm": "c1", "event_id": "c1"}

    # Nothing came of it: the creature that is still there takes the input.
    async with await _open(node) as stream:
        with reloading(engine, ann.graph_id):
            await stream.send(typed)
            with pytest.raises(TimeoutError):
                async with asyncio.timeout(0.05):
                    await _until(stream, "user_input")
        await _until(stream, "command_result")

    # It was replaced: the stream ends, with the input not confirmed.
    async with await _open(node) as stream:
        with reloading(engine, ann.graph_id):
            await stream.send({**typed, "confirm": "c2", "event_id": "c2"})
            await engine.remove_creature(ann.creature_id)
            again = AgentConfig(
                name="ann", system_prompt="hi", agent_path=ann.agent.config.agent_path
            )
            await engine.add_creature(again, io="none", creature_id=ann.creature_id)
        kinds = [frame["type"] for frame in await _rest(stream)]
    assert "input_taken" not in kinds
    assert "user_input" not in kinds


async def test_input_goes_to_the_named_member_or_is_refused(node):
    async with await _open(node) as stream:
        lost = {"type": "input", "content": "x", "target": "ghost", "event_id": "e1"}
        await stream.send(lost)
        refused = (await _until(stream, "error"))[-1]
        assert (refused["source"], refused["event_id"]) == ("ghost", "e1")
        await stream.send({"type": "input", "content": "/whoami", "target": "bea"})
        result = (await _until(stream, "command_result"))[-1]
        assert result["source"] == "bea"


def _outputs(node):
    routers = [creature.agent.output_router for creature in node.members]
    return [len(router._secondary_outputs) for router in routers]


async def _outputs_are(node, expected):
    async with asyncio.timeout(30):
        while _outputs(node) != expected:
            await asyncio.sleep(0.01)


async def test_coming_and_going_leaves_nothing_behind(node):
    before = _outputs(node)
    open_now = [count + 1 for count in before]
    for _ in range(5):
        stream = await _open(node)
        assert _outputs(node) == open_now
        await stream.aclose()
        await _outputs_are(node, before)


@pytest.mark.parametrize("node", ["linked", "socket"], indirect=True)
async def test_a_lost_host_leaves_nothing_behind(node):
    before = _outputs(node)
    await _open(node)
    assert _outputs(node) != before
    await node.cut()
    await _outputs_are(node, before)
