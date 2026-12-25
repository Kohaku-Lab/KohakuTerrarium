"""A team in a recipe: who created whom, whose channel it is, and the way back.

What a creature may do is asked of the real group tools, and what is written of a
live graph is compared with a recipe written by hand.
"""

import json
from pathlib import Path

import yaml

from kohakuterrarium.modules.tool.base import ToolContext
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.graph.manifest import capture_manifest
from kohakuterrarium.terrarium.recipe.written.graph import written_recipe
from kohakuterrarium.terrarium.recipe.written.own import own_configs
from kohakuterrarium.terrarium.tools.channel import GroupChannelTool
from kohakuterrarium.terrarium.tools.lifecycle import GroupRemoveNodeTool
from kohakuterrarium.terrarium.tools.spawn.spawn import GroupAddNodeTool
from kohakuterrarium.terrarium.tools.wire import GroupWireTool

PLAIN = "input: {type: none}\noutput: {type: none}\ntool_format: bracket\n"

TEAM = """
terrarium:
  name: shop
  max_creatures: 9
  creatures:
    - name: kid
      base_config: ./creatures/kid
      parent: lead
      channels: {listen: [notes], can_send: [notes]}
      system_prompt: You sweep.
      tools: [{name: bash, options: {timeout: 5}}, glob]
      output_wiring: [lead]
    - name: boss
      base_config: ./creatures/boss
      privileged: true
    - name: lead
      base_config: ./creatures/lead
      parent: boss
      channels: {listen: [tasks, notes], can_send: [tasks]}
      spawn: {first: 6}
    - name: guest
      base_config: ./creatures/kid
      channels: {listen: [tasks]}
  channels:
    tasks: What is to do
    notes: {creator: lead, closed: true}
"""


def _folder(root: Path) -> Path:
    for name in ("boss", "lead", "kid"):
        folder = root / "creatures" / name
        folder.mkdir(parents=True)
        (folder / "prompt.md").write_text(f"You are {name}.", encoding="utf-8")
        own = f"name: {name}\nsystem_prompt_file: prompt.md\n{PLAIN}"
        own += "tools: [read, {name: bash, options: {timeout: 30}}]\n"
        (folder / "config.yaml").write_text(own, encoding="utf-8")
    return root


def _start(folder: Path, text: str) -> str:
    (folder / "terrarium.yaml").write_text(text, encoding="utf-8")
    return str(folder / "terrarium.yaml")


async def _use(engine, name, tool, **args):
    """What the creature ``name`` gets for a call of a group tool."""
    caller = next(c for c in engine.list_creatures() if c.name == name)
    context = ToolContext(
        agent_name=caller.name,
        creature_id=caller.creature_id,
        session=None,
        working_dir=Path("."),
        environment=caller.agent.environment,
    )
    result = await tool()._execute(args, context=context)
    return result.error or json.loads(result.output)


async def _do(engine, name, tool, **args) -> dict:
    """:func:`_use` for a call that must go through."""
    done = await _use(engine, name, tool, **args)
    assert isinstance(done, dict), done
    return done


async def _may_do_what_the_team_says(engine) -> None:
    """The rights of each creature of ``TEAM``, whoever started it."""
    by_name = {c.name: c for c in engine.list_creatures()}
    kid, lead, guest = by_name["kid"], by_name["lead"], by_name["guest"]
    channel = GroupChannelTool

    join = {"action": "wire", "channel": "notes", "direction": "listen"}
    refused = await _use(engine, "guest", channel, **join)
    assert "is closed. Ask `lead`" in refused
    opened = {"action": "update", "channel": "notes", "closed": False}
    assert "not your team's to change" in await _use(engine, "guest", channel, **opened)
    await _do(engine, "lead", channel, **opened)

    refused = await _use(
        engine, "lead", GroupRemoveNodeTool, creature_id=guest.creature_id
    )
    assert "not in your team" in refused
    # The line of the lead has room for 6, then 3; a creature of nobody for 16.
    limits = {c.name: c.get_status()["spawn"]["limit"] for c in (lead, kid, guest)}
    assert limits == {"lead": 6, "kid": 3, "guest": 16}
    await _do(engine, "lead", GroupRemoveNodeTool, creature_id=kid.creature_id)
    assert kid.creature_id not in engine


async def test_a_recipe_says_who_created_whom(tmp_path):
    folder = _folder(tmp_path)
    async with Terrarium() as engine:
        await engine.apply_recipe(_start(folder, TEAM), start=False)
        assert [c.config_notes for c in engine.list_creatures()] == [[]] * 4
        await _may_do_what_the_team_says(engine)

    # Without the new words every member is nobody's, and the channel is open.
    plain = TEAM.replace("      parent: lead\n", "").replace("      parent: boss\n", "")
    plain = plain.replace("{creator: lead, closed: true}", "{}")
    async with Terrarium() as engine:
        await engine.apply_recipe(_start(folder, plain), start=False)
        kid = engine.get_creature("kid")
        refused = await _use(engine, "lead", GroupRemoveNodeTool, creature_id="kid")
        assert "not in your team" in refused
        assert kid.get_status()["spawn"]["limit"] == 16
        join = {"action": "wire", "channel": "notes", "direction": "listen"}
        await _do(engine, "guest", GroupChannelTool, **join)


async def test_a_live_graph_is_written_as_a_person_would(tmp_path):
    """The team of ``TEAM``, built by hand and by its own creatures, then written."""
    folder = _folder(tmp_path)
    creatures = folder / "creatures"
    async with Terrarium(pwd=str(folder)) as engine:
        boss = await engine.add_creature(creatures / "boss", start=False)
        graph = engine.get_graph(boss.graph_id)
        graph.max_creatures = 9
        await engine.add_channel(graph, "tasks", description="What is to do")
        lead = await engine.add_creature(
            creatures / "lead",
            graph=graph,
            parent_creature_id=boss.creature_id,
            is_privileged=False,
            start=False,
        )
        await engine.set_spawn_budget(lead, first=6)
        await engine.add_creature(
            creatures / "kid",
            graph=graph,
            name="guest",
            is_privileged=False,
            start=False,
        )
        for name, directions in (("lead", "both"), ("guest", "listen")):
            wired = {"action": "wire", "channel": "tasks", "direction": directions}
            cid = next(c.creature_id for c in engine.list_creatures() if c.name == name)
            await _do(engine, "boss", GroupChannelTool, creature_id=cid, **wired)
        for call in (
            {"action": "create", "channel": "notes", "closed": True},
            {"action": "unwire", "channel": "notes", "direction": "send"},
        ):
            await _do(engine, "lead", GroupChannelTool, **call)
        spawned = await _do(
            engine,
            "lead",
            GroupAddNodeTool,
            config_path=str(creatures / "kid"),
            channels=["notes"],
        )
        kid = engine.get_creature(spawned["creature_id"])
        await _do(
            engine,
            "lead",
            GroupWireTool,
            **{"action": "add", "from": kid.creature_id, "to": lead.creature_id},
        )
        config = kid.agent.config
        config.system_prompt += "\n\nYou sweep."
        config.tools[1].options["timeout"] = 5
        config.tools.append(type(config.tools[0])(name="glob"))

        manifest = capture_manifest(engine, graph.graph_id)

    written = written_recipe(manifest, own_configs(manifest, folder), name="shop")
    by_hand = yaml.safe_load(TEAM)["terrarium"]
    found = written["terrarium"]

    def in_any_order(recipe):
        """Members by name, and the channels of each as sets."""
        return {
            one["name"]: one
            | {"channels": {k: set(v) for k, v in one.get("channels", {}).items()}}
            for one in recipe["creatures"]
        }

    assert in_any_order(found) == in_any_order(by_hand)
    assert {k: v for k, v in found.items() if k != "creatures"} == {
        k: v for k, v in by_hand.items() if k != "creatures"
    }

    async with Terrarium() as engine:
        text = yaml.safe_dump(written, sort_keys=False)
        await engine.apply_recipe(_start(folder, text), start=False)
        kid = next(c for c in engine.list_creatures() if c.name == "kid")
        assert kid.agent.config.system_prompt == "You are kid.\n\nYou sweep."
        await _may_do_what_the_team_says(engine)
