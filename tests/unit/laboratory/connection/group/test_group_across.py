"""``group_status`` and ``group_send`` in a graph that runs on two workers."""

import asyncio
import json
from datetime import datetime

import pytest

from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.machines.answers.terrarium.group import NAMESPACE
from kohakuterrarium.laboratory.delivery import held
from kohakuterrarium.modules.tool.base import ToolContext
from kohakuterrarium.terrarium.multi_node.claims import claim_ids
from kohakuterrarium.terrarium.multi_node.group.node import DELIVER
from kohakuterrarium.terrarium.tools.lifecycle import GroupControlNodeTool
from kohakuterrarium.terrarium.multi_node.channels.replication import forget_graphs
from kohakuterrarium.terrarium.tools.send import GroupSendTool, SendChannelTool
from kohakuterrarium.terrarium.tools.status import GroupStatusTool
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


async def status(creature):
    result = await GroupStatusTool()._execute(
        {"include_spawnable": False}, context=context_of(creature)
    )
    assert result.error is None, result.error
    return result.output


async def send(creature, to, text):
    return await GroupSendTool()._execute(
        {"to": to, "message": text}, context=context_of(creature)
    )


async def send_channel(creature, channel, text):
    result = await SendChannelTool()._execute(
        {"channel": channel, "message": text}, context=context_of(creature)
    )
    assert result.error is None, result.error


async def test_the_status_lists_the_creatures_of_every_machine_and_who_is_away():
    async with two_workers() as (service, engines, _w1, w2):
        a, b = await team_of_two(service, engines)
        alone = await service.add_creature(AgentConfig(name="alone"), on_node="w1")
        seen = await status(b)
        assert "runs on several machines: w2 (yours), w1." in seen
        assert f"- a [{a.creature_id}]: idle, privileged, on w1\n" in seen
        assert f"- b [{b.creature_id}] (you): idle, privileged\n" in seen
        assert "## Members (2)" in seen and "alone" not in seen
        b_label, a_label = f"b [{b.creature_id}]", f"a [{a.creature_id}]"
        assert f"- news: {b_label} → {a_label}" in seen
        assert f"news: {b_label} → {a_label}" in await status(a)
        assert "several machines" not in await status(
            engines["w1"].get_creature(alone.creature_id)
        )

        await service.leave()
        left = datetime.fromtimestamp(service._record.left["w1"])
        seen = await status(b)
        assert f"w1 (away since {left:%H:%M})" in seen or f"{left:%Y-%m-%d}" in seen
        assert f"- a [{a.creature_id}]: away, privileged, on w1\n" in seen
        assert "known last" in seen and "INCOMPLETE" not in seen

        # A host that was started since then knows the machine from the links alone.
        record = service._record
        known = record.away, record.names, record.left, record.creatures
        record.away, record.names, record.left, record.creatures = {}, {}, {}, {}
        assert "several machines: w2 (yours), w1 (away)." in await status(b)
        record.away, record.names, record.left, record.creatures = known

        await service.come_back()
        await service.list_creatures()
        assert f"- a [{a.creature_id}]: idle, privileged, on w1\n" in await status(b)

        # A machine that is there and does not answer is told apart.
        engines["w1"]._group_link._node.unregister_app_extension("terrarium.node")
        seen = await status(b)
        assert "w1 (no answer)" in seen
        assert f"- a [{a.creature_id}]: no answer, privileged, on w1\n" in seen


async def test_without_the_host_the_status_says_that_it_is_incomplete():
    async with two_workers() as (service, engines, _w1, _w2):
        _a, b = await team_of_two(service, engines)
        service._host.unregister_app_extension(NAMESPACE)
        seen = await status(b)
        assert "INCOMPLETE: this group has more creatures on machine w1" in seen
        assert "## Members (1)" in seen
        refused = await send(b, "a", "hello")
        assert "does not offer" in refused.error


async def test_a_message_reaches_a_creature_of_another_machine_once():
    async with two_workers() as (service, engines, _w1, _w2):
        a, b = await team_of_two(service, engines)
        for to in ("a", a.creature_id):
            sent = await send(b, to, f"work for {to}")
            answer = json.loads(sent.output)
            assert answer["delivered"] is True
            assert answer["to"] == a.creature_id
            await wait_until(
                lambda: f"[direct from b] work for {to}" in read_by(a), timeout=10
            )
        lost = await send(b, "nobody", "x")
        assert "there is no creature 'nobody'" in lost.error

        # The rules hold for creatures of other machines too.
        for one in (a, b):
            one.is_privileged = False
        refused = await send(b, "a", "not allowed")
        assert "can only group_send to privileged creatures" in refused.error
        a.parent_creature_id = b.creature_id
        assert (await send(b, "a", "for my child")).error is None
        await wait_until(lambda: "for my child" in read_by(a), timeout=10)
        assert "not allowed" not in read_by(a)

        a.is_privileged = True
        await a.stop()
        stopped = await send(b, "a", "are you there")
        assert "is not running" in stopped.error


async def test_a_team_over_three_machines_hears_everybody_on_its_channel():
    """Each connection names two of them; the third hears both all the same: at once
    what is for everybody, and with it what was said to nobody in particular."""
    async with two_workers() as (service, engines, _w1, _w2):
        here = await service.add_creature(AgentConfig(name="here"))
        ids = {"here": here.creature_id}
        for name, node in (("one", "w1"), ("two", "w2")):
            info = await service.add_creature(AgentConfig(name=name), on_node=node)
            ids[name] = info.creature_id
        pairs = (("here", "one"), ("one", "two"), ("two", "here"), ("one", "here"))
        for sender, hearer in pairs:
            await service.connect(ids[sender], ids[hearer], channel="team")
        team = [
            service.engine.get_creature(ids["here"]),
            engines["w1"].get_creature(ids["one"]),
            engines["w2"].get_creature(ids["two"]),
        ]
        for sender in team:
            others = [one for one in team if one is not sender]
            for words in ("aside of", "@all words of"):
                await send_channel(sender, "team", f"{words} {sender.name}")
            for hearer in others:
                await wait_until(
                    lambda: f"words of {sender.name}" in read_by(hearer), timeout=10
                )
                for words in ("aside of", "words of"):
                    assert read_by(hearer).count(f"{words} {sender.name}") == 1


async def test_a_privileged_creature_sends_on_a_channel_of_another_machine():
    async with two_workers() as (service, engines, _w1, _w2):
        a, b = await team_of_two(service, engines)
        x = await service.add_creature(
            AgentConfig(name="x"), on_node="w1", graph_id=a.graph_id
        )
        x = engines["w1"].get_creature(x.creature_id)
        await service.add_channel(a.graph_id, "plans")
        await service.wire_creature(
            a.graph_id, x.creature_id, "plans", "listen", enabled=True
        )
        assert "plans" not in engines["w2"].get_graph(b.graph_id).channels
        assert f"b [{b.creature_id}]" in (told := await status(b))
        assert "sends: every channel" in told

        b.is_privileged = False
        with pytest.raises(AssertionError, match="does not exist"):
            await send_channel(b, "plans", "not from an ordinary one")
        b.is_privileged = True
        await send_channel(b, "plans", "plan from b")
        await wait_until(lambda: "plan from b" in read_by(x), timeout=10)
        # Who listens stays as it was.
        assert "plans" not in a.listen_channels + b.listen_channels
        assert "plan from b" not in read_by(a) + read_by(b)
        with pytest.raises(AssertionError, match="plans"):
            await send_channel(b, "ghost", "to nobody")

        # Declared here, but heard only there.
        await service.add_channel(a.graph_id, "late")
        await engines["w2"].add_channel(b.graph_id, "late")
        await service.wire_creature(
            a.graph_id, x.creature_id, "late", "listen", enabled=True
        )
        await send_channel(b, "late", "late from b")
        await wait_until(lambda: "late from b" in read_by(x), timeout=10)


async def test_a_creature_of_this_computer_manages_its_team_on_a_worker():
    async with two_workers() as (service, engines, _w1, _w2):
        here = await service.add_creature(AgentConfig(name="here"))
        there = await service.add_creature(AgentConfig(name="a"), on_node="w1")
        await service.connect(here.creature_id, there.creature_id, channel="news")
        boss = service.engine.get_creature(here.creature_id)
        a = engines["w1"].get_creature(there.creature_id)

        seen = await status(boss)
        assert "runs on several machines: _host (yours), w1." in seen
        assert f"- a [{a.creature_id}]: idle, privileged, on w1\n" in seen
        assert f"- here [{boss.creature_id}]: idle, privileged, on _host\n" in (
            await status(a)
        )
        assert (await send(boss, "a", "from here")).error is None
        assert (await send(a, "here", "from there")).error is None
        await wait_until(lambda: "from here" in read_by(a), timeout=10)
        await wait_until(lambda: "from there" in read_by(boss), timeout=10)

        a.is_privileged, a.parent_creature_id = False, boss.creature_id
        stopped = await GroupControlNodeTool()._execute(
            {"creature_id": "a", "action": "stop"}, context=context_of(boss)
        )
        assert stopped.error is None and not a.is_running
        await service.leave()
        held_back = await send(boss, "a", "when you are back")
        assert held_back.error is None, held_back.error
        assert json.loads(held_back.output)["held_for"] == "w1"


async def test_a_message_for_an_absent_machine_waits_and_arrives_in_order(monkeypatch):
    """Fault: one written after a connection had ended, and before the host's service
    heard of that, was taken for one to a creature that is gone."""
    monkeypatch.setattr(held, "RETRY_SECONDS", 0.2)
    async with two_workers() as (service, engines, _w1, _w2):
        a, b = await team_of_two(service, engines)
        await service.list_creatures()
        service.wire.cut()
        await wait_until(lambda: not service._host.client_instance("w1"), timeout=10)
        for text in ("task one", "task two"):
            if text == "task two":
                await service.leave()
            sent = await send(b, "a", text)
            assert not sent.error, sent.error
            answer = json.loads(sent.output)
            assert answer["delivered"] is False
            assert answer["held_for"] == "w1"
            assert "is back" in answer["note"]
        await service.come_back()
        await wait_until(lambda: "task two" in read_by(a), timeout=15)
        told = read_by(a)
        assert [told.count(f"task {n}") for n in ("one", "two")] == [1, 1]
        assert told.index("task one") < told.index("task two")
        assert "not delivered" not in read_by(b)


async def test_the_sender_is_told_when_the_receiver_was_removed(monkeypatch):
    monkeypatch.setattr(held, "RETRY_SECONDS", 0.2)
    async with two_workers(beat=1.0) as (service, engines, _w1, _w2):
        a, b = await team_of_two(service, engines)
        await service.list_creatures()
        await service.leave()
        assert "wait for a machine" not in await status(b)
        answer = json.loads((await send(b, "a", "never read")).output)
        await send_channel(b, "news", "nor this")
        waits = "Your messages that wait for a machine: 1 for a on w1, 1 for channel"
        assert f"{waits} news on w1.\n" in await status(b)
        await engines["w1"].remove_creature(a.creature_id)
        await service.come_back()
        await service.list_creatures()
        await wait_until(lambda: "was not delivered" in read_by(b), timeout=10)
        told = read_by(b)
        assert answer["message_id"] in told and "never read" in told
        assert "there is no creature 'a'" in told
        await wait_until(lambda: "no longer listen" in read_by(b), timeout=10)
        assert "wait for a machine" not in await status(b)


async def test_a_message_waits_until_a_machine_started_again_has_its_session(
    monkeypatch,
):
    monkeypatch.setattr(held, "RETRY_SECONDS", 0.2)
    async with two_workers() as (service, engines, _w1, _w2):
        a, b = await team_of_two(service, engines)
        # Another team has a creature of the same name there, which is removed.
        others = await team_of_two(service, engines)
        await service.list_creatures()
        await service.leave()
        assert json.loads((await send(b, "a", "for later")).output)["held_for"] == "w1"
        # Another process of w1 is there when it is back, which runs nothing yet.
        service._record.processes["w1"] = "the process before"
        await service.group.remove(others[0].creature_id)
        for one in (a, others[0]):
            await engines["w1"].remove_creature(one.creature_id)
        await service.come_back()
        await service.list_creatures()
        await asyncio.sleep(1)
        assert "was not delivered" not in read_by(b)
        assert "1 for a on w1" in await status(b)
        # The session is deleted: nothing can come back.
        forget_graphs(service, {a.graph_id})
        await wait_until(lambda: "was not delivered" in read_by(b), timeout=10)


async def test_what_is_sent_during_a_resume_waits_until_the_creature_runs(monkeypatch):
    monkeypatch.setattr(held, "RETRY_SECONDS", 0.05)
    async with two_workers() as (service, engines, _w1, _w2):
        a, b = await team_of_two(service, engines)
        await service.list_creatures()

        async def finish_turn(text):
            return await engines["w2"]._output_wire_adapter.forward_event(
                target_name="a",
                event={"content": text, "context": {"source": b.creature_id}},
                source_creature_id=b.creature_id,
                source_graph_id=b.graph_id,
            )

        await a.stop()
        with claim_ids(service) as claim:
            claim.resumes.add(a.graph_id)
            answer = json.loads((await send(b, "a", "sent early")).output)
            assert answer["held_for"] == "w1"
            assert not await finish_turn("done early")
            await asyncio.sleep(0.3)
            assert "not delivered" not in read_by(b)
            assert "did not reach" not in read_by(b)
            await a.start()
        await wait_until(lambda: "sent early" in read_by(a), timeout=10)
        await wait_until(lambda: "done early" in read_by(a), timeout=10)


async def test_a_message_refused_just_before_a_resume_ends_waits(monkeypatch):
    monkeypatch.setattr(held, "RETRY_SECONDS", 0.05)
    async with two_workers() as (service, engines, _w1, _w2):
        a, b = await team_of_two(service, engines)
        await service.list_creatures()
        await a.stop()
        ask, refusals = service.node_call, []
        with claim_ids(service) as claim:
            claim.resumes.add(a.graph_id)

            async def refused_then_running(name, *args, **kwargs):
                answer = await ask(name, *args, **kwargs)
                if name == DELIVER and answer and not refusals:
                    refusals.append(answer)
                    await a.start()
                    claim.resumes.clear()
                return answer

            monkeypatch.setattr(service, "node_call", refused_then_running)
            await send(b, "a", "sent at the end")
        await wait_until(lambda: "sent at the end" in read_by(a), timeout=10)
        assert refusals


async def test_a_machine_asks_only_for_its_own_creatures():
    async with two_workers() as (service, engines, _w1, w2):
        a, b = await team_of_two(service, engines)
        for type_, more in (
            ("parts", {}),
            ("send", {"to": "b", "message": "forged", "message_id": "m1"}),
        ):
            answer = await w2.request(
                to_node="_host",
                namespace=NAMESPACE,
                type=type_,
                body={"creature_id": a.creature_id, **more},
            )
            assert "does not run" in answer["error"]["message"]
        assert "forged" not in read_by(b)
