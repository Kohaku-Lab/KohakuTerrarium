"""``group_add_node`` with a machine: a child that runs on another worker."""

import asyncio
import json
import threading
from contextlib import asynccontextmanager
from dataclasses import replace
from functools import partial
from pathlib import Path

import pytest

from kohakuterrarium.core.config.types import AgentConfig, SpawnConfig
from kohakuterrarium.laboratory import bundle
from kohakuterrarium.laboratory._internal.app.rights import HOST
from kohakuterrarium.laboratory._internal.client import RequestTimeoutError
from kohakuterrarium.llm.profiles.api_keys import save_api_key
from kohakuterrarium.llm.presets.usable import UsableModel, usable_models
from kohakuterrarium.machines.answers.terrarium import files
from kohakuterrarium.machines.answers.terrarium.group import NAMESPACE
from kohakuterrarium.machines.node.host import HostNode
from kohakuterrarium.modules.tool.base import ToolContext
from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.terrarium.attention.hearers import listeners_of
from kohakuterrarium.terrarium.creature import model_names
from kohakuterrarium.terrarium.creature.authority import CommandAuthority
from kohakuterrarium.terrarium.creature.host import CutOff
from kohakuterrarium.terrarium.graph.manifest import capture_manifest
from kohakuterrarium.terrarium.graph.ownership import kin_elsewhere
from kohakuterrarium.terrarium.multi_node.away.absent import expect_back
from kohakuterrarium.terrarium.multi_node.channels.replication import forget_graphs
from kohakuterrarium.terrarium.multi_node.group import looking
from kohakuterrarium.terrarium.multi_node.group import node as group_node
from kohakuterrarium.terrarium.multi_node.group.joined import joined_context
from kohakuterrarium.terrarium.multi_node.group.node import CHANGE
from kohakuterrarium.terrarium.multi_node.record import awaited_graphs
from kohakuterrarium.terrarium.multi_node.routing import may_return
from kohakuterrarium.terrarium.runtime_prompt import build_runtime_graph_section
from kohakuterrarium.terrarium.service.dto import creature_to_info
from kohakuterrarium.terrarium.service.open_folders import OpenFolders
from kohakuterrarium.terrarium.service.remote import RemoteTerrariumService
from kohakuterrarium.terrarium.spawn import elsewhere
from kohakuterrarium.terrarium.spawn.budget import Place, spawn_limit
from kohakuterrarium.terrarium.spawn.cut_off import tell_creator
from kohakuterrarium.terrarium.tools.channel import GroupChannelTool
from kohakuterrarium.terrarium.tools.context import machine_links
from kohakuterrarium.terrarium.tools.group import sync_group_tools
from kohakuterrarium.terrarium.tools.lifecycle import (
    GroupControlNodeTool,
    GroupRemoveNodeTool,
)
from kohakuterrarium.terrarium.tools.permission import own_ids
from kohakuterrarium.terrarium.tools.send import GroupSendTool, SendChannelTool
from kohakuterrarium.terrarium.tools.spawn.spawn import GroupAddNodeTool
from kohakuterrarium.terrarium.tools.status import GroupStatusTool
from tests.helpers.machines.lab_sockets import make_older
from tests.helpers.machines.two_workers import (
    know_all,
    read_by,
    team_of_two,
    two_workers,
)
from tests.helpers.managers.gem_life import call
from tests.helpers.waiting import wait_until

pytestmark = pytest.mark.timeout(90)

ADD = GroupAddNodeTool()


async def run(creature, tool, **args):
    context = ToolContext(
        agent_name=creature.name,
        creature_id=creature.creature_id,
        session=None,
        working_dir=None,
        environment=creature.agent.environment,
    )
    return await tool._execute(args, context=context)


async def use(creature, tool, **args):
    result = await run(creature, tool, **args)
    assert result.error is None, result.error
    return json.loads(result.output)


async def refusal(creature, tool, **args):
    result = await run(creature, tool, **args)
    assert result.error, result.output
    return result.error


@pytest.fixture
def scout(tmp_path, monkeypatch):
    """A creature's folder that builds on another beside it; each file is a request."""
    monkeypatch.setattr(bundle, "REQUEST_CHARS", 10)
    base = tmp_path / "team" / "creatures" / "general"
    own = tmp_path / "team" / "creatures" / "scout"
    base.mkdir(parents=True)
    own.mkdir()
    (base / "config.yaml").write_text(
        "name: general\nsystem_prompt_file: system.md\n", encoding="utf-8"
    )
    (base / "system.md").write_text("You are thorough.", encoding="utf-8")
    (own / "config.yaml").write_text(
        "name: scout\nbase_config: creatures/general\nsystem_prompt_file: own.md\n",
        encoding="utf-8",
    )
    (own / "own.md").write_text("You look around.", encoding="utf-8")
    return str(own)


@asynccontextmanager
async def lead_on_w1(config=None):
    """A privileged ``lead`` alone on w1."""
    async with two_workers() as (service, engines, _w1, _w2):
        info = await service.add_creature(
            config or AgentConfig(name="lead"), on_node="w1", is_privileged=True
        )
        yield service, engines, engines["w1"].get_creature(info.creature_id)


@asynccontextmanager
async def lead_on_host():
    """A privileged ``lead`` on the computer that is the host."""
    async with two_workers() as (service, engines, _w1, _w2):
        info = await service.add_creature(AgentConfig(name="lead"), is_privileged=True)
        yield service, engines, service.engine.get_creature(info.creature_id)


async def child_of(engines, creature, machine, scout, **args):
    """Start a child on ``machine``; the live creature there."""
    done = await use(creature, ADD, config_path=scout, machine=machine, **args)
    return engines[machine].get_creature(done["creature_id"])


async def test_a_child_on_another_machine_is_part_of_the_team(scout):
    gated = AgentConfig(
        name="lead",
        plugins=[{"name": "permgate", "options": {"gated_tools": ["bash"]}}],
    )
    async with lead_on_w1(gated) as (service, engines, lead):
        status = await run(lead, GroupStatusTool())
        assert "## Machines group_add_node can use\nw1, w2" in status.output
        done = await use(
            lead, ADD, config_path=scout, machine="w2", task="find the logs"
        )
        assert (done["machine"], done["name"]) == ("w2", "scout")
        assert done["parent_creature_id"] == lead.creature_id
        assert (done["team_size"], done["spawn_limit"]) == ("1", 16)
        assert done["task_delivered"] is True

        child = engines["w2"].get_creature(done["creature_id"])
        assert child.is_running and not child.is_privileged
        assert child.generation == 1 and spawn_limit(child) == 16
        assert child.agent.plugins.is_enabled("permgate")
        options = child.agent.plugin_options.get("permgate")
        assert options["gated_tools"] == ["bash"]
        assert child.graph_id.startswith(lead.graph_id)
        # Its folder and the one it builds on came along.
        prompt = child.agent.controller.conversation.get_system_message().content
        assert "You are thorough." in prompt and "You look around." in prompt
        await wait_until(lambda: "find the logs" in read_by(child), timeout=10)
        assert "[direct from lead]" in read_by(child)

        # Without any channel both machines know of each other.
        assert machine_links(engines["w1"], lead.graph_id) == {"w2": []}
        assert machine_links(engines["w2"], child.graph_id) == {"w1": []}
        section = build_runtime_graph_section(engines["w1"], lead)
        assert "## Your team" in section
        for one in (lead, child):
            listed = (await run(one, GroupStatusTool())).output
            assert "## Members (2)" in listed and "INCOMPLETE" not in listed
        assert "Creatures below you: 1." in (await run(lead, GroupStatusTool())).output

        await use(child, GroupSendTool(), to="lead", message="found them")
        await wait_until(lambda: "found them" in read_by(lead), timeout=10)
        await use(lead, GroupControlNodeTool(), creature_id="scout", action="stop")
        assert not child.is_running

        # The graph of the web page draws the pair as one team.
        [drawn] = (await service.runtime_graph_snapshot())["graphs"]
        parents = {one["name"]: one["parent_creature_id"] for one in drawn["creatures"]}
        assert parents == {"lead": None, "scout": lead.creature_id}


async def test_a_creator_hears_of_a_silent_end_over_machines(scout, monkeypatch):
    """Fault: it heard nothing, or of an end while a machine still worked on the task."""
    go_on = asyncio.Event()
    answers = {"child": ["TOO EARLY", "ALL DONE"], "below": ["BELOW"]}

    def speaks(creature, name):
        async def chat(messages, **kwargs):
            if name == "below":
                await go_on.wait()
            yield answers[name].pop(0)

        monkeypatch.setattr(creature.agent.llm, "chat", chat)

    async with lead_on_w1() as (_service, engines, lead):
        child = await child_of(engines, lead, "w2", scout, name="child")
        below = await child_of(engines, child, "w1", scout, name="below")
        speaks(child, "child")
        speaks(below, "below")
        kin = partial(kin_elsewhere, engines["w2"], child.creature_id)
        await wait_until(lambda: kin().get("has_team") and kin().get("creator"))
        await use(child, GroupSendTool(), to="below", message="look below")
        await wait_until(lambda: below.status == "busy")
        await use(lead, GroupSendTool(), to="child", message="find the logs")
        await wait_until(lambda: len(answers["child"]) == 1 and child.status == "idle")
        go_on.set()
        await wait_until(lambda: "ALL DONE" in read_by(lead), timeout=15)
        assert "BELOW" in read_by(child)
        assert read_by(lead).count("ALL DONE") == 1
        assert "TOO EARLY" not in read_by(lead)


async def test_a_word_from_another_machine_asks_for_a_new_one(scout, monkeypatch):
    """Fault: what a creature said before its creator wrote to it counted as its answer."""
    go_on = asyncio.Event()
    says = call("send_channel", "half of it", channel="pair")
    answers = [says]
    with open(Path(scout) / "config.yaml", "a", encoding="utf-8") as config:
        config.write("tool_format: bracket\n")

    async def works(messages, **kwargs):
        if answers:
            yield answers.pop()
        else:
            await go_on.wait()
            yield "ALL DONE"

    async with lead_on_w1() as (_service, engines, lead):
        await use(lead, GroupChannelTool(), action="create", channel="pair")
        child = await child_of(
            engines, lead, "w2", scout, name="child", channels=["pair"]
        )
        await use(
            lead, GroupChannelTool(), action="wire", channel="pair", creature_id="lead"
        )
        monkeypatch.setattr(child.agent.llm, "chat", works)
        kin = partial(kin_elsewhere, engines["w2"], child.creature_id)
        await wait_until(lambda: kin().get("creator"))
        hears = partial(listeners_of, engines["w2"], child.graph_id, "pair")
        await wait_until(lambda: lead.creature_id in {one.id for one in hears()})
        await use(lead, GroupSendTool(), to="child", message="find the logs")
        await wait_until(lambda: child.duty.word, timeout=10)
        await use(lead, SendChannelTool(), channel="pair", message="and the rest?")
        await wait_until(lambda: not child.duty.word, timeout=10)
        go_on.set()
        await wait_until(lambda: "ALL DONE" in read_by(lead), timeout=15)


async def test_who_waits_for_one_on_another_machine_is_not_called_done(
    scout, monkeypatch
):
    """Fault: the creator was told of an end while the one that was asked still worked."""
    go_on = asyncio.Event()
    monkeypatch.setattr(elsewhere, "ASK_FIRST", 0.05)

    async def says(messages, **kwargs):
        yield "NOBODY ANSWERED"

    async def takes_long(messages, **kwargs):
        await go_on.wait()
        yield "not for me"

    async with lead_on_w1() as (_service, engines, lead):
        await use(lead, GroupChannelTool(), action="create", channel="pair")
        there = await child_of(
            engines, lead, "w1", scout, name="there", channels=["pair"]
        )
        waits = await child_of(
            engines, lead, "w2", scout, name="waits", channels=["pair"]
        )
        monkeypatch.setattr(there.agent.llm, "chat", takes_long)
        monkeypatch.setattr(waits.agent.llm, "chat", says)
        kin = partial(kin_elsewhere, engines["w2"], waits.creature_id)
        await wait_until(lambda: kin().get("creator"))
        await use(waits, SendChannelTool(), channel="pair", message="@there, anybody?")
        await wait_until(lambda: there.status == "busy")
        await use(lead, GroupSendTool(), to="waits", message="find the logs")
        await wait_until(lambda: waits.duty.held is not None)
        assert "NOBODY ANSWERED" not in read_by(lead)
        go_on.set()
        await wait_until(lambda: "NOBODY ANSWERED" in read_by(lead), timeout=15)
        assert read_by(lead).count("NOBODY ANSWERED") == 1


async def test_a_cut_off_task_is_told_over_machines_up_to_who_waits(scout):
    """Fault: only the next creator heard of it, or the note started a turn of one."""
    async with lead_on_w1() as (_service, engines, lead):
        child = await child_of(engines, lead, "w2", scout, name="child")
        below = await child_of(engines, child, "w1", scout, name="below")
        for one, there in ((child, "w2"), (below, "w1")):
            kin = partial(kin_elsewhere, engines[there], one.creature_id)
            await wait_until(lambda: kin().get("creator"))
            one.duty.owes = True
        await wait_until(
            lambda: kin_elsewhere(engines["w2"], child.creature_id).get("has_team")
        )
        below.cut_off = CutOff("go on")
        await tell_creator(engines["w1"], below)
        await wait_until(lambda: child.duty.failure_told, timeout=15)
        await wait_until(lambda: lead.agent.waiting_slip("restart", child.creature_id))
        assert not child.agent.llm.call_log and not lead.agent.llm.call_log
        for one, member in ((child, "below"), (lead, "child")):
            await one.run("How is it going?")
            asked = str(one.agent.llm.call_log[-1])
            assert asked.count(f"before {member}, a creature of yours") == 1


async def test_a_child_joins_channels_and_hears_the_team(scout):
    async with two_workers() as (service, engines, _w1, _w2):
        a, b = await team_of_two(service, engines)
        far = await child_of(engines, a, "w2", scout, name="far", channels=["news"])
        near = await child_of(engines, a, "w1", scout, name="near", channels=["news"])
        for one in (far, near):
            assert (one.listen_channels, one.send_channels) == (["news"], ["news"])
        # On one machine with b it shares b's graph.
        assert far.graph_id == b.graph_id
        await use(b, GroupSendTool(), to="far", message="hello far")
        await wait_until(lambda: "hello far" in read_by(far), timeout=10)
        why = await refusal(a, ADD, config_path=scout, machine="w2", name="near")
        assert "near" in why
        why = await refusal(
            a, ADD, config_path=scout, machine="w2", name="x", channels=["plans"]
        )
        assert "plans" in why
        assert len(engines["w2"].list_creatures()) == 2


async def test_all_machines_count_for_one_limit(scout):
    async with lead_on_w1() as (service, engines, lead):
        lead.is_privileged = False
        lead.spawn = SpawnConfig(limit=2)
        results = await asyncio.gather(
            *(
                run(lead, ADD, config_path=scout, name=name, machine=machine)
                for name, machine in (("a", "w2"), ("b", "w2"), ("c", "w1"))
            )
        )
        refused = [one.error for one in results if one.error]
        assert len(refused) == 1 and "2 of 2 creatures below you" in refused[0]
        why = await refusal(lead, ADD, config_path=scout, name="d")
        assert "You have 2 of 2 creatures below you" in why
        assert not service.group.spawns._places

        # Room again once one is gone, wherever it was.
        gone = json.loads(next(one.output for one in results if not one.error))
        await use(lead, GroupRemoveNodeTool(), creature_id=gone["creature_id"])
        await use(lead, ADD, config_path=scout, name="d")


async def test_two_children_from_one_folder_start_at_once(scout, monkeypatch):
    """The folder of both has arrived before either of them starts."""
    async with lead_on_w1() as (service, engines, lead):
        spawns = service.group.spawns
        spawn, asked, both = spawns.spawn, [], asyncio.Event()

        async def together(*args, **kwargs):
            asked.append(kwargs)
            if len(asked) == 2:
                both.set()
            await both.wait()
            return await spawn(*args, **kwargs)

        monkeypatch.setattr(spawns, "spawn", together)
        await asyncio.gather(
            *(
                use(lead, ADD, config_path=scout, name=name, machine="w2")
                for name in ("a", "b")
            )
        )
        assert {c.name for c in engines["w2"].list_creatures()} == {"a", "b"}


async def test_a_folder_that_does_not_arrive_is_told_with_its_reason(
    scout, monkeypatch
):
    def full(_src, _dst):
        raise OSError("disk full")

    async with lead_on_w1() as (service, _engines, lead):
        with monkeypatch.context() as broken:
            broken.setattr(files, "replace_enrolled", full)
            why = await refusal(lead, ADD, config_path=scout, machine="w2")
        assert "machine 'w2'" in why and "disk full" in why
        assert not service.group.spawns._places
        await use(lead, ADD, config_path=scout, machine="w2")


async def test_a_child_finds_what_one_before_it_wrote_into_their_folder(scout):
    memory = Path(scout) / "memory"
    memory.mkdir()
    (memory / "facts.md").write_text("none yet", encoding="utf-8")
    async with lead_on_w1() as (_service, engines, lead):
        folders = []
        for name in ("a", "b"):
            child = await child_of(engines, lead, "w2", scout, name=name)
            folders.append(child.agent.config.agent_path)
            facts = folders[-1] / "memory" / "facts.md"
            if name == "a":
                facts.write_text("the user likes tea", encoding="utf-8")
        assert folders[0] == folders[1]
        assert facts.read_text(encoding="utf-8") == "the user likes tea"


async def test_a_child_that_is_still_starting_elsewhere_counts(scout, monkeypatch):
    async with lead_on_w1() as (service, _engines, lead):
        lead.is_privileged = False
        lead.spawn = SpawnConfig(limit=1)
        spawns, begun, go_on = service.group.spawns, asyncio.Event(), asyncio.Event()
        start = spawns._start

        async def start_later(*args):
            begun.set()
            await go_on.wait()
            return await start(*args)

        monkeypatch.setattr(spawns, "_start", start_later)
        far = asyncio.create_task(run(lead, ADD, config_path=scout, machine="w2"))
        await asyncio.wait_for(begun.wait(), 20)
        why = await refusal(lead, ADD, config_path=scout, name="near")
        assert "You have 1 of 1 creatures below you" in why
        go_on.set()
        assert (await far).error is None


@pytest.mark.parametrize("stopped", ["while it starts", "while it is welcomed"])
async def test_a_stopped_spawn_leaves_no_child_on_the_other_machine(
    scout, monkeypatch, stopped
):
    """Fault: the user presses Stop, and the child still starts there with its task."""
    async with lead_on_w1() as (service, engines, lead):
        begun, go_on = asyncio.Event(), asyncio.Event()

        def later(do):
            async def wait_first(*args, **how):
                begun.set()
                await go_on.wait()
                return await do(*args, **how)

            return wait_first

        if stopped == "while it starts":
            spawns = service.group.spawns
            monkeypatch.setattr(spawns, "_start", later(spawns._start))
        else:
            service.group.learn = later(service.group.learn)
        args = {"config_path": scout, "machine": "w2", "task": "go"}
        far = asyncio.create_task(run(lead, ADD, **args))
        await asyncio.wait_for(begun.wait(), 20)
        w2 = engines["w2"]
        far.cancel()
        with pytest.raises(asyncio.CancelledError):
            await far
        if stopped == "while it starts":
            await wait_until(
                lambda: any(one.called_off for one in spawns._orders.values())
            )
        go_on.set()
        await wait_until(lambda: not service.group.spawns._places, timeout=10)
        await wait_until(lambda: w2.list_creatures() == [], timeout=10)
        await service.list_creatures()
        room = json.loads((await run(lead, ADD, config_path=scout, name="next")).output)
        assert room["creature_id"] in engines["w1"]._creatures


@pytest.mark.parametrize("away", [False, True], ids=["there", "away"])
async def test_the_limits_of_a_line_reach_its_creatures_on_every_machine(scout, away):
    """Fault: the user changes them, and a creature on another machine keeps the old."""
    async with lead_on_w1() as (service, engines, lead):
        middle = await child_of(engines, lead, "w2", scout, name="middle")
        last = await child_of(engines, middle, "w1", scout, name="last")
        free = await child_of(engines, lead, "w2", scout, name="free")
        free.is_privileged = True
        if away:
            await service.leave()
            await service.set_spawn_budget(middle.creature_id, first=10)
            assert (spawn_limit(middle), spawn_limit(last)) == (10, 8)
            await service.set_spawn_budget(middle.creature_id, ratio=0.2)
            await service.come_back()
            await service.list_creatures()
            await wait_until(lambda: spawn_limit(last) == 2, timeout=10)
            await wait_until(lambda: not service._record.line_limits, timeout=10)
        await service.set_spawn_budget(lead.creature_id, first=4, ratio=0.5)
        assert [spawn_limit(one) for one in (middle, last)] == [4, 2]
        assert free.spawn == SpawnConfig()
        await service.set_spawn_budget(lead.creature_id, first="default")
        assert [spawn_limit(one) for one in (middle, last)] == [16, 8]
        await service.set_spawn_budget(middle.creature_id, limit=1)
        assert [spawn_limit(one) for one in (middle, last)] == [1, 8]


async def test_a_grandchild_counts_and_comes_back_to_the_first_machine(scout):
    async with lead_on_w1() as (service, engines, lead):
        middle = await child_of(engines, lead, "w2", scout, name="middle")
        last = await child_of(engines, middle, "w1", scout, name="last")
        assert (last.generation, spawn_limit(last)) == (2, 8)
        assert service._cluster_links == {
            frozenset({("w1", lead.graph_id), ("w2", middle.graph_id)}),
            frozenset({("w1", last.graph_id), ("w2", middle.graph_id)}),
        }

        await use(lead, GroupRemoveNodeTool(), creature_id="middle")
        assert last.parent_creature_id == lead.creature_id
        assert engines["w2"].list_creatures() == []
        await know_all(service)
        # Both run on w1 now, and the lead still leads it.
        assert not machine_links(engines["w2"], middle.graph_id)
        await use(lead, GroupControlNodeTool(), creature_id="last", action="pause")
        assert last.paused


async def test_the_user_removes_a_creator_or_a_whole_line(scout):
    async with lead_on_w1() as (service, engines, lead):
        middle = await child_of(engines, lead, "w2", scout, name="middle")
        last = await child_of(engines, middle, "w1", scout, name="last")
        await service.remove_creature(middle.creature_id)
        assert last.parent_creature_id == lead.creature_id

        far = await child_of(engines, lead, "w2", scout, name="far")
        await service.leave()
        waiting = await service.remove_creature(lead.creature_id, subtree=True)
        assert {(one["name"], one["machine"]) for one in waiting} == {
            ("lead", "w1"),
            ("last", "w1"),
        }
        assert far.creature_id not in engines["w2"]._creatures
        assert lead.creature_id in engines["w1"]._creatures
        await service.come_back()
        await service.list_creatures()
        await wait_until(lambda: not engines["w1"].list_creatures(), timeout=10)


async def test_a_creature_of_the_host_has_children_on_workers(scout):
    async with lead_on_host() as (service, engines, lead):
        assert "can use\nw1, w2" in (await run(lead, GroupStatusTool())).output
        far = await child_of(engines, lead, "w1", scout, name="far", task="look")
        near = json.loads(
            (await run(lead, ADD, config_path=scout, name="near")).output
        )["creature_id"]
        assert service.engine.get_creature(near).graph_id == lead.graph_id
        await wait_until(lambda: "look" in read_by(far), timeout=10)
        listed = (await run(lead, GroupStatusTool())).output
        assert "## Members (3)" in listed and "Creatures below you: 2." in listed

        # A worker does not decide what runs on the host.
        assert "can use\nw1, w2" in (await run(far, GroupStatusTool())).output
        why = await refusal(far, ADD, config_path=scout, machine="_host")
        assert "cannot start one on the host" in why
        assert len(service.engine.list_creatures()) == 2

        last = await child_of(engines, far, "w2", scout, name="last")
        await use(lead, GroupRemoveNodeTool(), creature_id="far")
        assert last.parent_creature_id == lead.creature_id
        await use(lead, GroupControlNodeTool(), creature_id="last", action="stop")
        assert not last.is_running
        # The user removes the lead with all below it, wherever it runs.
        await service.remove_creature(lead.creature_id, subtree=True)
        for engine in (service.engine, *engines.values()):
            assert engine.list_creatures() == []


async def test_a_team_stays_one_while_a_worker_is_away(scout):
    async with lead_on_host() as (service, engines, lead):
        child = await child_of(engines, lead, "w1", scout, name="far")
        [link] = service._cluster_links
        counted = service._cluster_link_refs[link]
        await service.leave()
        await know_all(service)
        away = (await run(lead, GroupStatusTool())).output
        assert "far" in away and "w1 (away since" in away
        assert "Creatures below you: 1." in away
        assert "## Your team" in build_runtime_graph_section(service.engine, lead)
        why = await refusal(lead, ADD, config_path=scout, machine="w1")
        assert "'w1' is not a connected machine you can use. It is away." in why
        await service.come_back()
        await service.list_creatures()
        assert service._cluster_links == {link}
        assert service._cluster_link_refs[link] == counted
        await use(lead, GroupRemoveNodeTool(), creature_id=child.creature_id)
        assert not service._cluster_links


async def test_a_worker_that_was_started_again_joins_the_team_on_resume(scout):
    async with lead_on_host() as (service, engines, lead):
        child = await child_of(engines, lead, "w1", scout, name="far")
        [link] = service._cluster_links
        counted, w1 = service._cluster_link_refs[link], engines["w1"]
        await service.leave()
        # Its process ended, and nobody resumed the session yet.
        await w1.remove_creature(child.creature_id)
        service._record.processes["w1"] = "the one before"
        await service.come_back()
        await service.list_creatures()
        assert link in service._record.links and not service._cluster_links

        w1._create_restore_graph(child.graph_id)
        await w1.add_creature(
            AgentConfig(name="far"),
            graph=child.graph_id,
            creature_id=child.creature_id,
            parent_creature_id=lead.creature_id,
            start=False,
        )
        await know_all(service)
        assert service._cluster_links == {link}
        assert service._cluster_link_refs[link] == counted
        await use(lead, GroupRemoveNodeTool(), creature_id="far")
        assert not service._cluster_links and w1.list_creatures() == []


async def settled(service):
    await know_all(service)


@pytest.fixture
def slow_list(monkeypatch):
    """Starts a list; a machine with a creature looks up a name until it has ended."""
    asked, go_on = threading.Event(), threading.Event()
    find = model_names.find_model_name

    def find_slowly_once(request):
        if not asked.is_set():
            asked.set()
            go_on.wait(60)
        return find(request)

    async def start(service):
        monkeypatch.setattr(model_names, "find_model_name", find_slowly_once)
        asking = asyncio.create_task(service.list_creatures())
        asking.add_done_callback(lambda _: go_on.set())
        await wait_until(asked.is_set)
        return asking

    start.finish = go_on.set
    return start


async def end_process_of_w1(service, engines, *, silent=False):
    """w1 comes back as another process, which runs nothing yet.

    What a ``silent`` one runs is heard after a list of the other machine.
    """
    await service.leave()
    for one in list(engines["w1"].list_creatures()):
        await engines["w1"].remove_creature(one.creature_id)
    service._record.processes["w1"] = "the one before"
    await service.come_back()
    if silent:
        service.wire.moving.clear()
        await service.list_creatures(nodes=("w2",))
        service.wire.moving.set()
    await settled(service)


async def resume_on_w1(engines, old, parent_id):
    """What a resume of the session of ``old`` brings back."""
    engines["w1"]._create_restore_graph(old.graph_id)
    return await engines["w1"].add_creature(
        AgentConfig(name=old.name),
        graph=old.graph_id,
        creature_id=old.creature_id,
        parent_creature_id=parent_id,
        start=False,
    )


@pytest.mark.parametrize("end", ["resumed", "deleted"])
async def test_a_team_waits_for_a_child_of_a_worker_that_was_started_again(scout, end):
    async with two_workers() as (service, engines, _w1, _w2):
        info = await service.add_creature(
            AgentConfig(name="lead"), on_node="w2", is_privileged=True
        )
        lead = engines["w2"].get_creature(info.creature_id)
        child = await child_of(engines, lead, "w1", scout, name="far")
        [link] = service._cluster_links
        await end_process_of_w1(service, engines)
        for _ in range(2):
            await settled(service)
            assert link in service._record.links and not service._cluster_links
            assert machine_links(engines["w2"], lead.graph_id) == {"w1": []}
            assert "## Your team" in build_runtime_graph_section(engines["w2"], lead)
            assert may_return(service, lead.graph_id)
        assert "Creatures below you: 0" in (await run(lead, GroupStatusTool())).output

        if end == "deleted":
            forget_graphs(service, awaited_graphs(service))
            await settled(service)
            assert machine_links(engines["w2"], lead.graph_id) == {}
            assert not may_return(service, lead.graph_id)
            return
        back = await resume_on_w1(engines, child, lead.creature_id)
        await settled(service)
        assert service._cluster_links == {link} and not service._record.links
        assert machine_links(engines["w1"], back.graph_id) == {"w2": []}
        await use(lead, GroupRemoveNodeTool(), creature_id="far")
        assert not service._cluster_links


async def test_a_list_keeps_a_creature_that_was_started_since_it_was_asked(slow_list):
    async with lead_on_w1() as (service, engines, _lead):
        asking = await slow_list(service)
        assert not await service.service_for("w2").list_creatures()
        new = await engines["w2"].add_creature(AgentConfig(name="new"), start=False)
        service.take_in(creature_to_info(new), "w2")
        slow_list.finish()
        assert new.creature_id in {one.creature_id for one in await asking}


@pytest.mark.parametrize("overtaken", [False, True])
async def test_a_list_leaves_out_a_member_expected_back_since_it_was_asked(
    slow_list, overtaken
):
    async with lead_on_w1() as (service, _engines, lead):
        far = replace(creature_to_info(lead), creature_id="far", graph_id="far")
        asking = await slow_list(service)
        if overtaken:
            assert not await service.list_creatures(nodes=("w2",))
        assert expect_back(service, "far", [far], "w2", ("w1", lead.graph_id))
        slow_list.finish()
        assert [one.creature_id for one in await asking] == [lead.creature_id]


@pytest.mark.parametrize("lists", ["in order", "an older one last", "w2 before w1"])
async def test_a_child_waits_for_its_creator_of_a_worker_that_was_started_again(
    scout, slow_list, lists
):
    async with lead_on_w1() as (service, engines, lead):
        late = lists == "an older one last"
        older = await slow_list(service) if late else None
        child = await child_of(engines, lead, "w2", scout, name="far", spawn_limit=0)
        [link] = service._cluster_links
        told = build_runtime_graph_section(engines["w2"], child)
        await end_process_of_w1(service, engines, silent=lists == "w2 before w1")
        assert older is None or older.done()
        assert machine_links(engines["w2"], child.graph_id) == {"w1": []}
        assert build_runtime_graph_section(engines["w2"], child) == told
        assert child.parent_creature_id == lead.creature_id
        await resume_on_w1(engines, lead, None)
        await settled(service)
        assert service._cluster_links == {link}


@pytest.mark.parametrize("ended", [False, True])
async def test_a_child_out_of_reach_goes_to_the_creator_above_later(scout, ended):
    async with lead_on_host() as (service, engines, lead):
        above = await child_of(engines, lead, "w2", scout, name="above")
        middle = await child_of(engines, above, "w2", scout, name="middle")
        last = await child_of(engines, middle, "w1", scout, name="last")
        if ended:
            await end_process_of_w1(service, engines)
        else:
            await service.leave()
        await use(lead, GroupRemoveNodeTool(), creature_id="middle")
        await service.remove_creature(above.creature_id)
        assert last.parent_creature_id == middle.creature_id
        if ended:
            last = await resume_on_w1(engines, last, middle.creature_id)
        else:
            await service.come_back()
        await settled(service)
        assert last.parent_creature_id == lead.creature_id
        assert service._cluster_links == {
            frozenset({("_host", lead.graph_id), ("w1", last.graph_id)})
        }
        assert "Creatures below you: 1." in (await run(lead, GroupStatusTool())).output
        await use(lead, GroupRemoveNodeTool(), creature_id="last")

        # Without a creator above, the child has none.
        alone = await child_of(engines, lead, "w1", scout, name="alone")
        await service.leave()
        await service.remove_creature(lead.creature_id)
        await service.come_back()
        await settled(service)
        assert alone.parent_creature_id is None and not service._cluster_links


@pytest.mark.parametrize("fails", ["its first list", "the first telling"])
async def test_a_machine_that_is_back_is_told_again_by_itself(
    scout, monkeypatch, fails
):
    """Fault: what a machine did not hear the first time, a new creator or new limits,
    it heard with the next list, and nobody asked for one while no page was open."""
    monkeypatch.setattr(looking, "RETRY_SECONDS", 0.05)
    async with lead_on_host() as (service, engines, lead):
        middle = await child_of(engines, lead, "w2", scout, name="middle")
        last = await child_of(engines, middle, "w1", scout, name="last")
        await service.leave()
        await service.set_spawn_budget(lead.creature_id, first=4, ratio=0.5)
        await use(lead, GroupRemoveNodeTool(), creature_id="middle")
        node_call, failed = service.node_call, []

        async def call_fails_once(name, *args, **how):
            if fails == "the first telling" and name == CHANGE and not failed:
                failed.append(name)
                raise RequestTimeoutError("too slow", node="w1")
            return await node_call(name, *args, **how)

        monkeypatch.setattr(service, "node_call", call_fails_once)
        ask = RemoteTerrariumService.list_creatures

        async def list_fails_once(remote):
            is_first = remote._target_node == "w1" and not failed
            if fails == "its first list" and is_first:
                failed.append("list")
                raise RequestTimeoutError("too slow", node="w1")
            return await ask(remote)

        monkeypatch.setattr(RemoteTerrariumService, "list_creatures", list_fails_once)
        await service.come_back()
        await wait_until(
            lambda: last.parent_creature_id == lead.creature_id, timeout=10
        )
        await wait_until(lambda: spawn_limit(last) == 2, timeout=10)
        assert failed


@pytest.mark.parametrize("by", ["user", "lead"])
async def test_a_child_out_of_reach_follows_when_its_heir_goes_too(scout, by):
    """All that remains of the team runs on one machine meanwhile."""
    async with two_workers() as (service, engines, _w1, _w2):
        info = await service.add_creature(
            AgentConfig(name="lead"), on_node="w2", is_privileged=True
        )
        lead = engines["w2"].get_creature(info.creature_id)
        above = await child_of(engines, lead, "w2", scout, name="above")
        middle = await child_of(engines, above, "w2", scout, name="middle")
        last = await child_of(engines, middle, "w1", scout, name="last")
        await service.leave()
        for one in (middle, above):
            if by == "user":
                await service.remove_creature(one.creature_id)
            else:
                await use(lead, GroupRemoveNodeTool(), creature_id=one.name)
        await service.come_back()
        await settled(service)
        assert last.parent_creature_id == lead.creature_id
        assert "Creatures below you: 1." in (await run(lead, GroupStatusTool())).output


async def test_a_creator_elsewhere_is_saved_and_comes_back_on_resume(tmp_path):
    lead = Place(is_privileged=False, generation=2, spawn=SpawnConfig(first=40))
    path = tmp_path / "child.kohakutr"
    async with Terrarium() as engine:
        child = await engine.add_creature(
            AgentConfig(name="child"),
            parent_creature_id="lead-elsewhere",
            session=str(path),
            _creator=lead,
        )
        await engine.add_channel(child.graph_id, "far", creator=None)
        graph = engine.get_graph(child.graph_id)
        graph.channels["far"] = replace(graph.channels["far"], creator="lead-elsewhere")
        await engine.checkpoint_graph(child.graph_id)
        [record] = capture_manifest(engine, child.graph_id).creatures
        assert (record.parent_creature_id, record.generation) == (None, 3)
        assert record.parent_elsewhere == "lead-elsewhere"
    async with Terrarium() as engine:
        graph_id = await engine.adopt_session(str(path))
        [back] = engine.list_creatures()
        assert back.parent_creature_id == "lead-elsewhere"
        assert (back.generation, back.is_privileged) == (3, False)
        assert spawn_limit(back) == 10
        channel = engine.get_graph(graph_id).channels["far"]
        assert channel.creator == "lead-elsewhere"


def test_a_creator_is_found_by_the_id_of_an_earlier_run():
    def part(machine, creature_id, **facts):
        one = {
            "creature_id": creature_id,
            "name": creature_id,
            "status": "idle",
            "is_privileged": False,
            "is_guest": False,
            "parent_id": None,
            "former_names": [],
            "former_ids": [],
            "config_name": "",
            "listen_channels": [],
            "send_channels": [],
        }
        return {
            "graph_id": f"graph_{machine}",
            "machine": machine,
            "creatures": [one | facts],
            "channels": [],
            "output_edges": [],
        }

    parts = [
        part("w1", "lead-2", former_ids=["lead-1"]),
        part("w2", "child", parent_id="lead-1"),
    ]
    gctx = joined_context(parts, "lead-2")
    assert gctx.graph.parent_links == {"child": "lead-2"}
    assert own_ids(gctx) == {"lead-2", "child"}


async def test_a_new_host_corrects_what_a_machine_was_told_before():
    async with two_workers() as (service, engines, _w1, _w2):
        info = await service.add_creature(AgentConfig(name="lead"), on_node="w1")
        stale = {"machines": ["w2"], "creator": "", "has_team": True}
        engines["w1"]._kin_elsewhere = {info.creature_id: stale}
        service.group.kin.forget("w1")
        await know_all(service)
        assert machine_links(engines["w1"], info.graph_id) == {}


async def test_a_machine_that_left_while_it_was_told_is_told_again(monkeypatch):
    async with two_workers() as (service, engines, _w1, _w2):
        info = await service.add_creature(AgentConfig(name="lead"), on_node="w1")
        await service.group.kin.settled()
        service.group.kin.forget("w1")
        stale = {"machines": ["w2"], "creator": "", "has_team": True}
        ask, restarts = service.node_call, ["w1"]

        async def restarted_meanwhile(*args, node, **kwargs):
            answer = await ask(*args, node=node, **kwargs)
            if node in restarts:
                restarts.remove(node)
                engines[node]._kin_elsewhere = {info.creature_id: stale}
                service.group.kin.forget(node)
            return answer

        monkeypatch.setattr(service, "node_call", restarted_meanwhile)
        await know_all(service)
        assert restarts == []
        assert machine_links(engines["w1"], info.graph_id) == {}


async def test_what_cannot_start_leaves_nothing(scout, tmp_path):
    async with lead_on_w1() as (service, engines, lead):
        why = await refusal(lead, ADD, config_path=scout, machine="w9")
        assert "'w9' is not a connected machine you can use" in why
        assert "Machines: w1, w2." in why
        why = await refusal(lead, ADD, config_path=scout, machine="w2", pwd="here")
        assert "must be an absolute path" in why
        why = await refusal(lead, ADD, config_path=str(tmp_path / "gone"), machine="w2")
        assert "failed to spawn creature from" in why
        (tmp_path / "bad").mkdir()
        (tmp_path / "bad" / "config.yaml").write_text(
            "name: bad\nplugins:\n  - name: no-such-plugin\n", encoding="utf-8"
        )
        why = await refusal(lead, ADD, config_path=str(tmp_path / "bad"), machine="w2")
        assert "on machine 'w2'" in why and "no-such-plugin" in why
        assert engines["w2"].list_creatures() == []
        assert engines["w2"].list_graphs() == []
        assert not service.group.spawns._places and not service._cluster_links

        # Without the host this machine goes on alone.
        service._host.unregister_app_extension(NAMESPACE)
        why = await refusal(lead, ADD, config_path=scout, machine="w2")
        assert "The host cannot be asked now" in why
        await use(lead, ADD, config_path=scout, name="here")


async def test_the_models_are_those_of_the_machine_a_child_starts_on(
    scout, monkeypatch
):
    """Faults: a creature reads its own models for every machine; an older KT spoils it."""
    save_api_key("deepseek", "k")
    far = [UsableModel("there/big", {"d": ["x"]})]
    monkeypatch.setattr(group_node, "usable_models", lambda: far)
    async with lead_on_w1() as (service, engines, lead):
        here = await service.add_creature(AgentConfig(name="near"))
        near = service.engine.get_creature(here.creature_id)
        for creature, others in ((lead, ["w2"]), (near, ["w1", "w2"])):
            text = (await run(creature, GroupStatusTool(), models="all")).output
            own, *there = text.split("## Models for llm on ")[1:]
            assert own.startswith("your machine") and "there/big" not in own
            assert [one.split("\n")[0] for one in there] == others
            # What the host lends works there too.
            assert all("- there/big [@d=x]\n- deepseek/" in one for one in there)
        args = {"config_path": scout, "machine": "w2"}
        why = await refusal(lead, ADD, **args, llm="there/bug")
        assert "Closest: there/big." in why and "on w2" in why
        assert "takes d=x." in await refusal(lead, ADD, **args, llm="there/big@d=y")
        assert engines["w2"].list_creatures() == []

        make_older(service.w2, "group.models")
        llm = usable_models()[0].selector
        child = await child_of(engines, lead, "w2", scout, llm=llm)
        assert child.agent.llm_identifier() == llm
        text = (await run(lead, GroupStatusTool(), models="all")).output
        assert (
            "llm on w2\nNot known: KohakuTerrarium on machine 'w2' is too old" in text
        )
        # A host of before knows no such request.
        del service._host.rights._rows[HOST]["terrarium.group"]["models"]
        text = (await run(lead, GroupStatusTool(), models="all")).output
        assert "- deepseek/" in text and "on the host is too old" in text


async def test_an_account_starts_creatures_only_where_it_has_a_folder(scout, tmp_path):
    there = tmp_path / "there"
    there.mkdir()
    folders = {"w2": OpenFolders(named=(str(there),))}
    async with lead_on_host() as (service, engines, lead):
        # The account of this node is gone.
        service.messages.renew = lambda _rights: None
        why = await refusal(lead, ADD, config_path=scout, machine="w2")
        assert "Machines: none." in why
        service.messages.renew = lambda _rights: CommandAuthority(
            "user:7", False, folders
        )
        assert "can use\nw2" in (await run(lead, GroupStatusTool())).output
        why = await refusal(lead, ADD, config_path=scout, machine="w1")
        assert "Machines: w2." in why
        why = await refusal(
            lead, ADD, config_path=scout, machine="w2", pwd=str(tmp_path / "team")
        )
        assert "our account cannot use this folder" in why
        child = await child_of(engines, lead, "w2", scout)
        assert child.agent.limits.refusal(str(tmp_path / "here"), "write")
        assert not child.agent.limits.refusal(str(there / "x"), "write")
        assert str(child.agent.executor._working_dir) == str(there)


async def test_the_spawn_tool_names_machines_from_the_first_worker_on(tmp_path):
    node = HostNode(Terrarium(), tmp_path)
    try:
        lead = await node.engine.add_creature(AgentConfig(name="lead"))
        tool = lead.agent.registry.get_tool("group_add_node")
        assert "machine" not in tool.get_parameters_schema()["properties"]
        assert "Machines" not in (await run(lead, GroupStatusTool())).output
        node.service.add_remote("w1")
        assert "machine" in tool.get_parameters_schema()["properties"]
        # A worker that is away may come back.
        node.service.drop_remote("w1")
        sync_group_tools(lead)
        assert "machine" in tool.get_parameters_schema()["properties"]
    finally:
        await node.stop()
