"""Whom a limit in dollars holds, in teams of every shape: the count that is used beside
one so plain that it can be read."""

import asyncio
import random
from dataclasses import dataclass, field
from types import SimpleNamespace

import pytest

from kohakuterrarium.llm.cost import no_cost, paid_usd
from kohakuterrarium.terrarium.spawn.money import MoneyOfTeams

TEAMS = 3000


@dataclass
class _One:
    """A creature as it really is, wherever it runs."""

    name: str
    is_here: bool
    creator: "_One | None"
    is_privileged: bool
    dollars: int
    limit: int | None
    former_ids: tuple[str, ...]
    # Removed below it: what they cost, by id.
    gone: dict[str, int]
    # What one below it cost that was removed on another machine, which nobody told.
    lost: int = 0
    # The id under which it knows its creator, perhaps one of an earlier run.
    parent_id: str | None = None
    above: list["_One"] = field(default_factory=list)


def _team(rng: random.Random) -> list[_One]:
    found: list[_One] = []
    machines = rng.choice([[True], [True, True, False]])
    for number in range(rng.randint(1, 10)):
        creator = rng.choice(found) if found and rng.random() < 0.9 else None
        one = _One(
            f"c{number}",
            number == 0 or rng.choice(machines),
            creator,
            rng.random() < 0.15,
            rng.randint(0, 5),
            rng.choice([0, 3, 6, 12, 25]) if rng.random() < 0.4 else None,
            tuple(f"c{number}-{run}" for run in range(rng.randint(0, 2))),
            {f"c{number}-below": rng.randint(1, 4)} if rng.random() < 0.15 else {},
        )
        if creator is not None:
            one.parent_id = rng.choice((creator.name, *creator.former_ids))
        if one.is_here and rng.random() < 0.15:
            one.lost = rng.randint(1, 4)
        found.append(one)
    return found


def _plain_count(team: list[_One]) -> None:
    """Who stands above whom; a privileged one has a count of its own."""
    for one in team:
        above = one
        while not above.is_privileged and above.creator is not None:
            above = above.creator
            one.above.append(above)


def _spent_below(team: list[_One], top: _One) -> int:
    below = [one for one in team if top in one.above]
    removed = sum(one.lost + sum(one.gone.values()) for one in (top, *below))
    return sum(one.dollars for one in below) + removed


def _holder(team: list[_One], one: _One) -> str | None:
    """The highest above ``one`` whose limit is reached."""
    reached = [
        top.name
        for top in one.above
        if top.limit and top.dollars + _spent_below(team, top) >= top.limit
    ]
    return reached[-1] if reached else None


def _cost(dollars: int) -> dict[str, float]:
    return {**no_cost(), "cost_usd": float(dollars)}


def _row(one: _One) -> dict:
    """What its machine tells of a creature."""
    cost = one.dollars + sum(one.gone.values())
    limit = None if one.limit is None else {"hard": float(one.limit), "soft": 0.0}
    return {
        "creature_id": one.name,
        "name": one.name,
        "parent_id": one.parent_id,
        "is_privileged": one.is_privileged,
        "former_ids": list(one.former_ids),
        "money": {"cost": _cost(cost), "limit": limit, "gone": {}},
    }


def _creature(one: _One, listed: dict[str, dict]) -> SimpleNamespace:
    """One of this computer, which has ``listed`` from other machines since before."""
    limit = _row(one)["money"]["limit"]

    async def whole_cost():
        return _cost(one.dollars)

    gone = {
        cid: {**_cost(dollars), "name": cid, "former_ids": []}
        for cid, dollars in one.gone.items()
    }
    plugins = SimpleNamespace(money_limit=lambda: limit)
    return SimpleNamespace(
        creature_id=one.name,
        name=one.name,
        graph_id="graph",
        parent_creature_id=one.parent_id,
        is_privileged=one.is_privileged,
        former_ids=list(one.former_ids),
        descent=None,
        money_kept={"gone": gone, "elsewhere": listed},
        money_store=None,
        agent=SimpleNamespace(
            config=SimpleNamespace(name=one.name),
            whole_cost=whole_cost,
            plugins=plugins,
        ),
    )


def _engine(rng: random.Random, team: list[_One]) -> SimpleNamespace:
    """``team`` as the engine of this computer has it, with a list of the others that may
    be old: one that came here since is still in it under its id there, and so is one
    that was removed."""
    others = [_row(one) for one in team if not one.is_here]
    old = [dict(row) for row in others]
    for one in team:
        if one.is_here and one.former_ids and rng.random() < 0.3:
            there = {**_row(one), "creature_id": one.former_ids[0], "former_ids": []}
            if rng.random() < 0.5:
                there |= {"is_privileged": True, "parent_id": None}
            old.append(there)
        if one.lost:
            creator = rng.choice((one.name, *one.former_ids))
            lost = _One(f"{one.name}-lost", False, one, False, one.lost, None, (), {})
            old.append({**_row(lost), "parent_id": creator})
    listed = {
        row["creature_id"]: {
            **{key: value for key, value in row.items() if key != "money"},
            **row["money"],
        }
        for row in old
    }
    kin = {
        one.name: {"machines": ["w1"]}
        for one in team
        if one.lost
        or one.is_here
        and any(
            not other.is_here and (other.creator is one or one.creator is other)
            for other in team
        )
    }

    async def parts(_creature_id):
        return [{"creatures": others}]

    return SimpleNamespace(
        _creatures={o.name: _creature(o, dict(listed)) for o in team if o.is_here},
        _kin_elsewhere=kin,
        _topology=SimpleNamespace(graphs={"graph": None}),
        _group_link=SimpleNamespace(parts=parts),
    )


@pytest.mark.parametrize("first", range(0, TEAMS, TEAMS // 4))
def test_a_limit_holds_whom_a_plain_count_says(first):
    """A faster count once left out what the others below the same limit had spent."""

    async def compare(seed: int) -> int:
        rng, held = random.Random(seed), 0
        team = _team(rng)
        _plain_count(team)
        engine = _engine(rng, team)
        money = MoneyOfTeams(engine)
        for one in team:
            if not one.is_here:
                continue
            creature = engine._creatures[one.name]
            money.follow(creature)
            asked, holder = creature.agent.team_money, _holder(team, one)
            ended = await asked.stopped()
            said = f"seed {seed}, {one.name}: {ended} instead of {holder}"
            assert (f" of {holder} is reached" in str(ended)) == bool(holder), said
            assert bool(ended) == bool(holder), said
            costs = sum(paid_usd(cost) for _name, cost in await asked.costs())
            assert costs == _spent_below(team, one), f"seed {seed}, {one.name}"
            held += bool(holder)
        money.close()
        return held

    async def all_of_them() -> int:
        return sum([await compare(s) for s in range(first, first + TEAMS // 4)])

    assert asyncio.run(all_of_them()) > 100
