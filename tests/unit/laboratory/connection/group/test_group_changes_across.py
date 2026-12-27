"""The group and Drive tools that change a graph which runs on two workers."""

import json
import re
from functools import partial

import pytest

from kohakuterrarium.core.channel import ChannelMessage
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.machines.answers.terrarium.broadcast import (
    TerrariumBroadcastAdapter,
)
from kohakuterrarium.machines.answers.terrarium.group import NAMESPACE
from kohakuterrarium.modules.tool.base import ToolContext
from kohakuterrarium.studio.sessions.topology import waits_to_be_heard
from kohakuterrarium.terrarium.drive.tools.registration import DRIVE_TOOLS
from kohakuterrarium.terrarium.multi_node.away.left_behind import is_due
from kohakuterrarium.terrarium.multi_node.group import looking
from kohakuterrarium.terrarium.tools.channel import GroupChannelTool
from kohakuterrarium.terrarium.tools.context import machine_links
from kohakuterrarium.terrarium.tools.lifecycle import (
    GroupControlNodeTool,
    GroupRemoveNodeTool,
)
from kohakuterrarium.terrarium.tools.status import GroupStatusTool
from kohakuterrarium.terrarium.tools.wire import GroupWireTool
from tests.helpers.machines.two_workers import read_by, team_of_two, two_workers
from tests.helpers.waiting import wait_until

pytestmark = pytest.mark.timeout(60)


def context_of(creature):
    return ToolContext(
        agent_name=creature.name,
        creature_id=creature.creature_id,
        session=None,
        working_dir=None,
        environment=creature.agent.environment,
    )


async def use(creature, tool, **args):
    """The answer of a group tool as data."""
    result = await tool._execute(args, context=context_of(creature))
    assert result.error is None, result.error
    return json.loads(result.output)


async def refusal(creature, tool, **args):
    result = await tool._execute(args, context=context_of(creature))
    assert result.error, result.output
    return result.error


async def say(creature, channel, text):
    """Send on a channel the way a creature does."""
    registry = creature.agent.environment.shared_channels
    message = {"sender": creature.name, "sender_id": creature.creature_id}
    await registry.get(channel).send(ChannelMessage(content=text, **message))


async def test_a_creature_of_another_machine_is_controlled_by_the_same_rules():
    control = GroupControlNodeTool()
    async with two_workers() as (service, engines, _w1, _w2):
        a, b = await team_of_two(service, engines)
        why = await refusal(b, control, creature_id="a", action="stop")
        assert why == "`a` is privileged; only the user can stop it."
        a.is_privileged = b.is_privileged = False
        why = await refusal(b, control, creature_id="a", action="stop")
        assert "`a` is not in your team" in why
        assert a.is_running

        a.parent_creature_id = b.creature_id
        engines["w1"].get_graph(a.graph_id)
        done = await use(b, control, creature_id="a", action="pause")
        assert done == {"paused": a.creature_id} and a.paused
        assert "already paused" in await refusal(
            b, control, creature_id="a", action="pause"
        )
        await use(b, control, creature_id=a.creature_id, action="resume")
        await use(b, control, creature_id="a", action="stop")
        assert not a.paused and not a.is_running
        await use(b, control, creature_id="a", action="start")
        assert a.is_running


async def test_a_channel_works_across_machines_from_wiring_to_deletion(monkeypatch):
    channel = GroupChannelTool()
    async with two_workers() as (service, engines, _w1, _w2):
        a, b = await team_of_two(service, engines)
        await use(
            b, channel, action="create", channel="plans", description="x", closed=True
        )
        assert "already exists" in await refusal(
            a, channel, action="create", channel="plans"
        )
        await use(b, channel, action="wire", channel="plans", direction="both")
        done = await use(
            b,
            channel,
            action="wire",
            channel="plans",
            creature_id="a",
            direction="both",
        )
        assert [edge["direction"] for edge in done["edges"]] == ["send", "listen"]
        info = engines["w1"].get_graph(a.graph_id).channels["plans"]
        assert (info.description, info.closed) == ("x", True)
        await say(b, "plans", "plan from b")
        await say(a, "plans", "answer from a")
        await wait_until(lambda: "plan from b" in read_by(a), timeout=10)
        await wait_until(lambda: "answer from a" in read_by(b), timeout=10)

        # Both machines keep the same settings.
        await use(a, channel, action="update", channel="plans", closed=False)
        for one in (a, b):
            graph = engines["w1" if one is a else "w2"].get_graph(one.graph_id)
            assert graph.channels["plans"].closed is False

        # Who listened first hears a sender who comes later, on another machine.
        await engines["w1"].add_channel(a.graph_id, "later")
        await service.wire_creature(a.graph_id, a.creature_id, "later", "listen")
        await service.wire_creature(b.graph_id, b.creature_id, "later", "send")
        await say(b, "later", "are you there")
        await wait_until(lambda: "are you there" in read_by(a), timeout=10)
        await use(a, channel, action="delete", channel="later")

        # One that could not be heard at first is told of, and heard later: by itself, or
        # once it is connected again.
        async def fails(*_args, **_more):
            raise RuntimeError("the line is busy")

        ends = (b.creature_id, a.creature_id)
        for name, seconds in (("connected again", 60), ("by itself", 0.05)):
            monkeypatch.setattr(looking, "RETRY_SECONDS", seconds)
            with monkeypatch.context() as busy:
                busy.setattr(TerrariumBroadcastAdapter, "subscribe_remote", fails)
                tried = await service.connect(*ends, channel=name)
            assert "the line is busy" in tried.not_heard_yet
            told = waits_to_be_heard(service, b.graph_id, name)
            assert told == {"not_heard_yet": name}
            if name == "connected again":
                again = await service.connect(*ends, channel=name)
                assert again.not_heard_yet == ""
            else:
                await wait_until(lambda: not is_due(service), timeout=10)
            await say(b, name, f"it works, {name}")
            heard = partial(lambda text: text in read_by(a), f"it works, {name}")
            await wait_until(heard, timeout=10)
            assert waits_to_be_heard(service, b.graph_id, name) == {}
            await use(a, channel, action="delete", channel=name)

        # One of two channels goes: the graph stays whole.
        done = await use(a, channel, action="delete", channel="plans")
        assert done["delta_kind"] == "nothing"
        assert "plans" not in engines["w2"].get_graph(b.graph_id).channels
        assert {key[3] for key in service._cross_subs} == {"news"}
        await say(b, "news", "still here")
        await wait_until(lambda: "still here" in read_by(a), timeout=10)

        # The last one cuts it, which only a privileged creature may do.
        b.is_privileged = False
        why = await refusal(
            b, channel, action="unwire", channel="news", direction="send"
        )
        assert "would cut the group in two" in why
        b.is_privileged = True
        done = await use(b, channel, action="unwire", channel="news", direction="send")
        assert done["delta_kind"] == "split"
        assert not service._cluster_links and not service._cross_subs
        for engine, one in ((engines["w1"], a), (engines["w2"], b)):
            assert machine_links(engine, one.graph_id) == {}


async def test_a_creature_and_a_wire_on_another_machine_are_removed():
    wire, remove = GroupWireTool(), GroupRemoveNodeTool()
    async with two_workers() as (service, engines, _w1, _w2):
        a, b = await team_of_two(service, engines)
        edge = await use(b, wire, action="add", **{"from": "a", "to": "b"})
        wires = engines["w1"].list_output_wiring(a)
        assert [(w["id"], w["to"]) for w in wires] == [(edge["edge_id"], b.creature_id)]
        gone = await use(
            b, wire, action="remove", edge_id=edge["edge_id"], **{"from": "a"}
        )
        assert gone["removed"] is True
        assert engines["w1"].list_output_wiring(a) == []

        a.is_privileged = False
        done = await use(b, remove, creature_id="a")
        assert done == {"removed": a.creature_id}
        assert a.creature_id not in engines["w1"]._creatures
        assert service.home_of(a.creature_id) is None
        assert not service._cluster_links and not service._cross_subs
        assert machine_links(engines["w2"], b.graph_id) == {}


async def test_a_machine_whose_part_falls_apart_stays_in_the_graph():
    channel, status = GroupChannelTool(), GroupStatusTool()
    async with two_workers() as (service, engines, _w1, _w2):
        a, b = await team_of_two(service, engines)
        x = await service.add_creature(
            AgentConfig(name="x"), on_node="w1", graph_id=a.graph_id
        )
        x = engines["w1"].get_creature(x.creature_id)
        for name, ends in (("local", (a, x)), ("plans", (b, x))):
            await use(b, channel, action="create", channel=name)
            for one in ends:
                await use(
                    b,
                    channel,
                    action="wire",
                    channel=name,
                    creature_id=one.creature_id,
                    direction="both",
                )
        done = await use(b, channel, action="delete", channel="local")
        assert done["delta_kind"] == "nothing"
        if x.graph_id != a.graph_id:
            assert len(service._cluster_links) == 2
        await say(x, "plans", "from x")
        await say(b, "plans", "to x")
        await say(b, "news", "to a")
        await wait_until(lambda: "from x" in read_by(b), timeout=10)
        await wait_until(lambda: "to x" in read_by(x), timeout=10)
        await wait_until(lambda: "to a" in read_by(a), timeout=10)
        listed = await status._execute({}, context=context_of(a))
        assert "## Members (3)" in listed.output

        # x joins a channel that its machine has in the other piece.
        await use(
            b, channel, action="wire", channel="news", creature_id="x", direction="send"
        )
        assert x.graph_id == a.graph_id
        assert "news" not in x.listen_channels and "news" not in a.send_channels
        await say(x, "news", "x on news")
        await wait_until(lambda: "x on news" in read_by(a), timeout=10)
        await say(b, "plans", "again to x")
        await wait_until(lambda: "again to x" in read_by(x), timeout=10)
        assert read_by(x).count("again to x") == 1


async def test_a_new_member_reads_what_another_machine_recorded():
    channel = GroupChannelTool()

    async def read(creature, **args):
        result = await channel._execute(
            {"action": "read", **args}, context=context_of(creature)
        )
        assert result.error is None, result.error
        return result.output

    async with two_workers() as (service, engines, _w1, _w2):
        a, b = await team_of_two(service, engines)
        await use(a, channel, action="create", channel="plans")
        await use(a, channel, action="wire", channel="plans", direction="both")
        for i in range(5):
            await say(a, "plans", f"plan {i}")
        await say(a, "plans", "@b, which port?")
        # The machine of the new member has none of them. One names it, and it reads all.
        await use(b, channel, action="wire", channel="plans", direction="both")
        await wait_until(lambda: "which port?" in read_by(b), timeout=10)
        assert [read_by(b).count(f"plan {i}") for i in range(5)] == [1] * 5
        await say(a, "plans", "plan 5")
        await say(a, "plans", "@b, and now?")
        await wait_until(lambda: "and now?" in read_by(b), timeout=10)
        text = await read(b, channel="plans", limit=5)
        assert [line.partition("] ")[2] for line in text.splitlines()[2:]] == [
            *("plan 3", "plan 4", "@b, which port?", "plan 5", "@b, and now?")
        ]
        [before] = re.findall(r"before=(\w+)\.", text)
        text = await read(b, channel="plans", before=before)
        assert [line[-6:] for line in text.splitlines()[2:]] == [
            f"plan {i}" for i in range(3)
        ]

        # What cannot be read now is said.
        await service.list_creatures()
        await service.leave()
        text = await read(b, channel="plans")
        assert "Some messages may be missing: machine 'w1' is away" in text
        assert text.endswith("and now?")
        service._host.unregister_app_extension(NAMESPACE)
        text = await read(b, channel="plans")
        assert "missing: The host does not answer now" in text
        assert text.endswith("and now?")


async def test_nothing_is_controlled_while_a_machine_is_away_or_the_host_is():
    control, channel = GroupControlNodeTool(), GroupChannelTool()
    async with two_workers() as (service, engines, _w1, _w2):
        a, b = await team_of_two(service, engines)
        a.is_privileged = False
        near = await service.add_creature(
            AgentConfig(name="near"), on_node="w2", graph_id=b.graph_id
        )
        near = engines["w2"].get_creature(near.creature_id)
        near.is_privileged = False
        await use(
            b,
            channel,
            action="wire",
            channel="news",
            creature_id="near",
            direction="send",
        )
        await service.list_creatures()
        await service.leave()
        for tool, args in (
            (control, {"creature_id": "a", "action": "start"}),
            (GroupWireTool(), {"action": "add", "from": "a", "to": "b"}),
        ):
            why = await refusal(b, tool, **args)
            assert "machine 'w1' is away since" in why and "Nothing was changed" in why
        # The team on the machines that are there goes on.
        await use(b, control, creature_id="near", action="stop")
        assert not near.is_running
        await service.come_back()
        await service.list_creatures()
        assert a.is_running and "news" in a.listen_channels

        # Without the host each machine still has its own.
        service._host.unregister_app_extension(NAMESPACE)
        await use(b, control, creature_id="near", action="start")
        assert near.is_running
        why = await refusal(b, control, creature_id="a", action="stop")
        assert "The host does not answer now" in why


async def test_the_drives_of_a_team_are_read_and_changed_across_machines():
    create, status, move = (
        DRIVE_TOOLS[name]
        for name in ("drive_create", "drive_status", "drive_transition")
    )
    group = DRIVE_TOOLS["group_drive"]

    async def ask(creature, tool, **args):
        return await tool._execute(args, context=context_of(creature))

    async with two_workers() as (service, engines, _w1, _w2):
        a, b = await team_of_two(service, engines)
        a.is_privileged = b.is_privileged = False
        made = (await ask(a, create, title="watch the logs")).metadata["drive"]
        drive_id = made["drive_id"]
        assert (await ask(b, status)).metadata["drive"]["drives"] == []
        denied = await ask(
            b, move, drive_id=drive_id, status="paused", expected_revision=1
        )
        assert "permission denied" in denied.error

        # b made a: it sees and moves a's drive.
        a.parent_creature_id = b.creature_id
        engines["w1"]._topology.graph_of(a.creature_id).parent_links[
            a.creature_id
        ] = b.creature_id
        listed = (await ask(b, status)).metadata["drive"]["drives"]
        assert [one["drive_id"] for one in listed] == [drive_id]
        paused = await ask(
            b,
            move,
            drive_id=drive_id,
            status="paused",
            expected_revision=listed[0]["revision"],
        )
        assert paused.error is None, paused.error
        assert paused.metadata["drive"]["status"] == "paused"
        assert "by b" in paused.metadata["drive"]["last_change"]
        assert (await ask(a, status, drive_id=drive_id)).metadata["drive"][
            "status"
        ] == "paused"

        # A privileged creature gives drives to creatures of other machines.
        b.is_privileged = True
        given = await ask(b, group, action="create", title="for a", assignee="a")
        assert given.metadata["drive"]["assignee"] == a.creature_id
        manager = engines["w1"]._drive_runtime.manager_for(a.graph_id)
        assert await manager.get_drive(given.metadata["drive"]["drive_id"])
        everything = await ask(b, group, action="list")
        assert everything.metadata["drive"]["count"] == 2

        await service.leave()
        everything = await ask(b, group, action="list")
        assert "Not listed: machine 'w1' is away since" in everything.output
        gone = await ask(b, status, drive_id=drive_id)
        assert "not found" in gone.error and "'w1' is away since" in gone.error


async def test_a_machine_changes_only_for_its_own_creatures():
    async with two_workers() as (service, engines, _w1, w2):
        a, _b = await team_of_two(service, engines)
        for type_, tool, args in (
            ("act", "group_channel", {"action": "delete", "channel": "news"}),
            ("drives", "group_drive", {"action": "list"}),
        ):
            answer = await w2.request(
                to_node="_host",
                namespace=NAMESPACE,
                type=type_,
                body={"creature_id": a.creature_id, "tool": tool, "args": args},
            )
            assert "does not run" in answer["error"]["message"]
        assert "news" in a.listen_channels
