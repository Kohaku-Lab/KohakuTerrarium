"""Unit tests for :mod:`kohakuterrarium.terrarium.spawn.budget`."""

import pytest

from kohakuterrarium.core.config.types import AgentConfig, SpawnConfig
from kohakuterrarium.errors import InvalidRequestError
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.spawn import budget
from kohakuterrarium.terrarium.spawn.settings import save_settings
from kohakuterrarium.testing.llm import ScriptedLLM


async def _add(engine, name, parent=None, config=None, **kwargs):
    spawn = SpawnConfig(**kwargs.pop("spawn", {}))
    return await engine.add_creature(
        config or AgentConfig(name=name, spawn=spawn),
        creature_id=name,
        llm=ScriptedLLM(["ok"]),
        graph=engine.get_creature(parent).graph_id if parent else None,
        parent_creature_id=parent,
        io="none",
        start=False,
        **kwargs,
    )


async def _line(engine, *names):
    """Creatures that each spawned the next one, the first a privileged one."""
    made = []
    for name, parent in zip(names, (None, *names)):
        made.append(await _add(engine, name, parent))
    return made


def _has_spawn_tool(creature):
    return creature.agent.registry.get_tool("group_add_node") is not None


async def test_each_generation_gets_half_until_none_is_left():
    async with Terrarium() as engine:
        made = await _line(engine, "user", "a", "b", "c", "d", "e", "f")
        assert [budget.generation_of(c) for c in made] == [0, 1, 2, 3, 4, 5, 6]
        assert [budget.spawn_limit(c) for c in made] == [None, 16, 8, 4, 2, 1, 0]
        assert [_has_spawn_tool(c) for c in made] == [True] * 6 + [False]
        assert [budget.child_limit(c) for c in made[:2]] == [16, 8]
        refusal = budget.spawn_refusal(engine, made[6])
        assert "Ask `e` or the user" in refusal


@pytest.mark.parametrize(
    ("first", "ratio", "limits"),
    [
        (10, 0.1, [10, 1, 0]),
        (16, 1, [16, 16, 16]),
        (16, 0, [16, 0, 0]),
        (5, 0.5, [5, 2, 1]),
        ("unlimited", 0.5, [None, None, None]),
    ],
)
async def test_the_topmost_config_sets_the_rule_of_its_line(first, ratio, limits):
    async with Terrarium() as engine:
        await _add(engine, "user", spawn={"first": first, "ratio": ratio})
        made = [
            await _add(engine, name, parent)
            for name, parent in (("a", "user"), ("b", "a"), ("c", "b"))
        ]
        assert [budget.spawn_limit(c) for c in made] == limits


async def test_a_recipe_member_is_of_the_first_generation():
    async with Terrarium() as engine:
        member = await _add(engine, "member", is_privileged=False)
        own = await _add(engine, "own", is_privileged=False, spawn={"limit": 40})
        assert [budget.spawn_limit(c) for c in (member, own)] == [16, 40]


async def test_a_spawned_ones_config_and_the_argument_only_lower():
    async with Terrarium() as engine:
        await _add(engine, "user")
        config = AgentConfig(name="shared")
        made = [
            await _add(engine, "more", "user", spawn={"limit": 90, "first": 90}),
            await _add(engine, "less", "user", spawn={"limit": 3}),
            await _add(engine, "none", "user", config, spawn_limit=0),
            await _add(engine, "greedy", "user", spawn_limit=70),
            await _add(engine, "both", "user", spawn={"limit": 3}, spawn_limit=2),
        ]
        assert [budget.spawn_limit(c) for c in made] == [16, 3, 0, 16, 2]
        assert config.spawn == SpawnConfig()


async def test_a_limit_counts_everything_below_and_lies_inside_the_ones_above():
    async with Terrarium() as engine:
        user, a, b = await _line(engine, "user", "a", "b")
        a.spawn = SpawnConfig(limit=3)
        await _add(engine, "b1", "b")
        assert budget.room_below(engine, b) == budget.Room(1, 8, 1)
        assert budget.spawn_refusal(engine, b) == ""
        await _add(engine, "b2", "b")
        assert budget.room_below(engine, a) == budget.Room(3, 3, 0)
        assert "3 of 3 creatures below you" in budget.spawn_refusal(engine, a)
        refusal = budget.spawn_refusal(engine, b)
        assert "`a` has 3 of 3 creatures below it" in refusal
        assert "ask `a` or the user for more and say how many" in refusal
        # The line above is never held up by one that is full.
        assert budget.spawn_refusal(engine, user) == ""
        assert budget.room_below(engine, user) == budget.Room(4, None, None)


async def test_a_privileged_one_in_a_line_is_not_held_by_those_above():
    async with Terrarium() as engine:
        _, a, b = await _line(engine, "user", "a", "b")
        a.spawn = SpawnConfig(limit=1)
        b.is_privileged = True
        assert budget.spawn_refusal(engine, b) == ""
        c = await _add(engine, "c", "b")
        assert budget.spawn_refusal(engine, c) == "" and budget.spawn_limit(c) == 16
        assert budget.room_below(engine, c).left == 16


async def test_the_groups_cap_counts_for_privileged_ones_too():
    async with Terrarium() as engine:
        user = await _add(engine, "user")
        await _add(engine, "a", "user")
        engine.get_graph(user.graph_id).max_creatures = 2
        assert "The group has 2 of 2 creatures" in budget.spawn_refusal(engine, user)


async def test_a_limit_is_changed_for_one_creature_and_cleared_again():
    async with Terrarium() as engine:
        _, a, b = await _line(engine, "user", "a", "b")
        await engine.set_spawn_budget("a", limit=0)
        assert not _has_spawn_tool(a) and _has_spawn_tool(b)
        await engine.set_spawn_budget("a", limit=32)
        assert _has_spawn_tool(a)
        assert [budget.spawn_limit(c) for c in (a, b)] == [32, 8]
        await engine.set_spawn_budget("a", limit="unlimited")
        assert budget.spawn_limit(a) is None and budget.child_limit(a) == 8
        await engine.set_spawn_budget("a", limit="default")
        assert budget.spawn_limit(a) == 16


async def test_a_rule_goes_down_the_line_to_the_next_privileged_one():
    async with Terrarium() as engine:
        user, a, b, c, d = await _line(engine, "user", "a", "b", "c", "d")
        c.is_privileged = True
        b.spawn = SpawnConfig(limit=1)
        await engine.set_spawn_budget("user", first=4, ratio=0.25)
        assert [budget.spawn_limit(x) for x in (a, b, d)] == [4, 1, 2]
        late = await _add(engine, "late", "a")
        assert budget.spawn_limit(late) == 1
        await engine.set_spawn_budget("user", ratio=0)
        assert not _has_spawn_tool(late) and _has_spawn_tool(user)


async def test_the_setting_of_the_kt_holds_where_no_config_states_one():
    async with Terrarium() as engine:
        await _line(engine, "user", "a", "b")
        own = await _add(engine, "own", spawn={"first": 6})
        child = await _add(engine, "child", "own")
        a, b = engine.get_creature("a"), engine.get_creature("b")
        save_settings({"first": 1})
        assert [budget.spawn_limit(c) for c in (a, b, child)] == [1, 0, 6]
        assert _has_spawn_tool(a) and not _has_spawn_tool(b)
        save_settings({"first": None})
        assert _has_spawn_tool(b) and budget.spawn_limit(b) == 8
        assert budget.spawn_facts(own) == {
            "generation": 0,
            "limit": None,
            "child_limit": 6,
            "first": 6,
            "ratio": 0.5,
        }


@pytest.mark.parametrize(
    "limits",
    [
        {"limit": -1},
        {"limit": True},
        {"first": "many"},
        {"ratio": 1.5},
        {"ratio": "unlimited"},
        {"limit": None, "depth": 1},
        {"first": 3, "ratio": -1},
    ],
)
async def test_a_bad_limit_changes_nothing(limits):
    async with Terrarium() as engine:
        _, a = await _line(engine, "user", "a")
        with pytest.raises(InvalidRequestError):
            await engine.set_spawn_budget("a", **limits)
        assert a.spawn == SpawnConfig()


async def test_a_privileged_one_has_no_limit_to_set():
    async with Terrarium() as engine:
        user = await _add(engine, "user")
        with pytest.raises(InvalidRequestError, match="has no limit"):
            await engine.set_spawn_budget("user", limit=3)
        assert user.spawn == SpawnConfig()
