"""Unit tests for :mod:`kohakuterrarium.terrarium.spawn.budget`."""

import pytest

from kohakuterrarium.core.config.types import AgentConfig, SpawnConfig
from kohakuterrarium.errors import InvalidRequestError
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.spawn import budget
from kohakuterrarium.testing.llm import ScriptedLLM


async def _add(engine, name, parent=None, **kwargs):
    spawn = SpawnConfig(**kwargs.pop("spawn", {}))
    return await engine.add_creature(
        AgentConfig(name=name, spawn=spawn),
        creature_id=name,
        llm=ScriptedLLM(["ok"]),
        graph=engine.get_creature(parent).graph_id if parent else None,
        parent_creature_id=parent,
        io="none",
        start=False,
        **kwargs,
    )


def _has_spawn_tool(creature):
    return creature.agent.registry.get_tool("group_add_node") is not None


async def test_each_generation_gets_one_less_until_none_is_left():
    async with Terrarium() as engine:
        made = [await _add(engine, "user")]
        for name, parent in (("a", "user"), ("b", "a"), ("c", "b")):
            made.append(await _add(engine, name, parent))
        assert [budget.generations_left(c) for c in made] == [None, 2, 1, 0]
        assert [_has_spawn_tool(c) for c in made] == [True, True, True, False]
        assert budget.spawn_refusal(engine, made[2]) == ""
        refusal = budget.spawn_refusal(engine, made[3])
        assert "You may not spawn" in refusal and "`b`" in refusal


async def test_a_recipe_member_has_the_default_budget():
    async with Terrarium() as engine:
        member = await _add(engine, "member", is_privileged=False)
        assert budget.generations_left(member) == budget.DEFAULT_GENERATIONS


async def test_a_childs_own_config_and_the_argument_only_lower():
    async with Terrarium() as engine:
        await _add(engine, "user")
        more = await _add(engine, "more", "user", spawn={"generations": 9})
        less = await _add(engine, "less", "user", spawn={"generations": 1})
        none = await _add(engine, "none", "user", generations=0)
        greedy = await _add(engine, "greedy", "user", generations=7)
        assert [c.generations for c in (more, less, none, greedy)] == [2, 1, 0, 2]


async def test_the_creators_config_sets_what_its_children_start_with():
    async with Terrarium() as engine:
        await _add(engine, "user", spawn={"generations": "unlimited", "total": 1})
        free = await _add(engine, "free", "user")
        assert free.generations is None
        assert budget.child_generations(free) is None
        used, limit = budget.team_room(engine, free)
        assert (used, limit) == (1, 1)
        assert "No room: 1 of 1 creatures." in budget.spawn_refusal(engine, free)


async def test_a_total_on_a_creature_in_the_line_limits_what_is_below_it():
    async with Terrarium() as engine:
        user = await _add(engine, "user")
        a = await _add(engine, "a", "user", spawn={"total": 1})
        await _add(engine, "b", "a")
        assert "1 of 1 creatures below `a`" in budget.spawn_refusal(engine, a)
        assert budget.spawn_refusal(engine, user) == ""


async def test_the_groups_cap_counts_for_privileged_ones_too():
    async with Terrarium() as engine:
        user = await _add(engine, "user")
        await _add(engine, "a", "user")
        engine.get_graph(user.graph_id).max_creatures = 2
        assert "2 of 2 creatures in the group" in budget.spawn_refusal(engine, user)


async def test_lowering_a_budget_lowers_the_line_and_takes_the_tool():
    async with Terrarium() as engine:
        await _add(engine, "user")
        a = await _add(engine, "a", "user")
        b = await _add(engine, "b", "a")
        await engine.set_spawn_budget("a", generations=1)
        assert (a.generations, b.generations) == (1, 0)
        assert _has_spawn_tool(a) and not _has_spawn_tool(b)
        # A higher budget is not handed on: each one is raised by itself.
        await engine.set_spawn_budget("a", generations="unlimited", total=3)
        assert (a.generations, b.generations) == (None, 0)
        assert budget.spawn_limits(a) == {"child_generations": None, "total": 3}


async def test_a_privileged_budget_is_what_new_children_start_with():
    async with Terrarium() as engine:
        user = await _add(engine, "user")
        old = await _add(engine, "old", "user")
        await engine.set_spawn_budget("user", generations=0)
        new = await _add(engine, "new", "user")
        assert (old.generations, new.generations) == (2, 0)
        assert budget.generations_left(user) is None and _has_spawn_tool(user)


@pytest.mark.parametrize(
    "limits", [{"generations": -1}, {"total": True}, {"total": "many"}, {"depth": 1}]
)
async def test_a_bad_limit_changes_nothing(limits):
    async with Terrarium() as engine:
        await _add(engine, "user")
        a = await _add(engine, "a", "user")
        with pytest.raises(InvalidRequestError):
            await engine.set_spawn_budget("a", **limits)
        assert a.generations == 2 and a.agent.config.spawn == SpawnConfig()


async def test_restored_creatures_without_a_record_get_what_their_place_gives():
    async with Terrarium() as engine:
        made = {}
        for name, parent in (("user", None), ("a", "user"), ("b", "a"), ("c", "b")):
            made[name] = await _add(engine, name, parent)
        for creature in made.values():
            creature.generations = 99
        saved = {"user": None, "a": None, "b": "unlimited", "c": 5}
        # Children may come before their parents.
        budget.restore_generations(dict(reversed(made.items())), saved)
        assert [made[n].generations for n in ("a", "b", "c")] == [2, None, 5]
