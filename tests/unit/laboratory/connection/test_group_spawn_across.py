"""``group_add_node`` with a machine: a child that runs on another worker."""

import asyncio
import json
from contextlib import asynccontextmanager
from dataclasses import replace

import pytest

from kohakuterrarium.core.config.types import AgentConfig, SpawnConfig
from kohakuterrarium.errors import ConflictError
from kohakuterrarium.laboratory.adapters.terrarium.group import NAMESPACE
from kohakuterrarium.modules.tool.base import ToolContext
from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.terrarium.creature.authority import CommandAuthority
from kohakuterrarium.terrarium.graph.manifest import capture_manifest
from kohakuterrarium.terrarium.multi_node.group.joined import joined_context
from kohakuterrarium.terrarium.runtime_prompt import build_runtime_graph_section
from kohakuterrarium.terrarium.service.open_folders import OpenFolders
from kohakuterrarium.terrarium.spawn.budget import Place, spawn_limit
from kohakuterrarium.terrarium.tools.context import machine_links
from kohakuterrarium.terrarium.tools.lifecycle import (
    GroupControlNodeTool,
    GroupRemoveNodeTool,
)
from kohakuterrarium.terrarium.tools.permission import own_ids
from kohakuterrarium.terrarium.tools.send import GroupSendTool
from kohakuterrarium.terrarium.tools.spawn import GroupAddNodeTool
from kohakuterrarium.terrarium.tools.status import GroupStatusTool
from kohakuterrarium.utils.file.scope import FolderScope
from kohakuterrarium.utils.limits import Limits
from tests.helpers.two_workers import read_by, team_of_two, two_workers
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
def scout(tmp_path):
    """A creature's folder that builds on another folder beside it."""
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
        await service.list_creatures()
        await service.group.kin.settled()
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
        with pytest.raises((ConflictError, KeyError)):
            await service.remove_creature(lead.creature_id, subtree=True)
        await service.come_back()
        await service.list_creatures()
        await service.remove_creature(lead.creature_id, subtree=True)
        assert far.creature_id not in engines["w2"]._creatures
        assert lead.creature_id not in engines["w1"]._creatures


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
        await service.list_creatures()
        await service.group.kin.settled()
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


async def test_an_account_starts_creatures_only_where_it_has_a_folder(scout, tmp_path):
    here, there = tmp_path / "here", tmp_path / "there"
    here.mkdir()
    there.mkdir()
    folders = {"w2": OpenFolders(named=(str(there),))}

    async def rights(principal):
        return CommandAuthority(principal, folders=folders)

    async with lead_on_w1() as (service, engines, lead):
        named = [str(here), str(tmp_path / "team")]
        lead.agent.limits = Limits(lambda: FolderScope(named), "user:7")
        # An account nobody knows has no machine.
        why = await refusal(lead, ADD, config_path=scout, machine="w2")
        assert "Machines: none." in why
        service.group.rights = rights
        assert "can use\nw2" in (await run(lead, GroupStatusTool())).output
        why = await refusal(lead, ADD, config_path=scout, machine="w1x")
        assert "Machines: w2." in why
        why = await refusal(
            lead, ADD, config_path=scout, machine="w2", pwd=str(tmp_path / "team")
        )
        assert "not open to your account" in why
        child = await child_of(engines, lead, "w2", scout)
        assert child.agent.limits.principal == "user:7"
        assert child.agent.limits.refusal(str(here), "write")
        assert not child.agent.limits.refusal(str(there / "x"), "write")
        assert str(child.agent.executor._working_dir) == str(there)


async def test_machines_are_offered_only_where_a_host_connects_them():
    async with lead_on_w1() as (_service, _engines, lead):
        tool = lead.agent.registry.get_tool("group_add_node")
        assert "machine" in tool.get_parameters_schema()["properties"]
