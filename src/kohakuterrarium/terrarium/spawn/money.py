"""The money of a creature and those it spawned, counted together.

A limit in money that a creature has covers every creature below it, also on another
machine, down to one that is privileged: that one has a count of its own. A bud is not
below its original: it has the limit too, and its count begins at zero. When the limit is
reached, those below end their turns with a line in their own chat, and the creature with
the limit tells the user. What it lets go on, goes on below it too.
"""

import asyncio
import time
from collections.abc import Iterator, Mapping
from contextlib import suppress
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from kohakuterrarium.core.budget import dollars
from kohakuterrarium.core.conversation.file_note import LIMIT_ABOVE
from kohakuterrarium.llm.cost import add_cost, cost_fields, no_cost, paid_usd
from kohakuterrarium.modules.plugin.calls import StopTurn
from kohakuterrarium.terrarium.budding.descent import bud_of
from kohakuterrarium.terrarium.creature.naming import graph_members, record_key
from kohakuterrarium.terrarium.graph.ownership import kin_elsewhere
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.creature.host import Creature
    from kohakuterrarium.terrarium.engine.engine import Terrarium

logger = get_logger(__name__)

# How old what other machines told may be before they are asked again, and how long a
# request to the model waits for their answer.
FRESH_SECONDS = 2.0
ASK_SECONDS = 3.0
# How long to wait before a word to another machine is sent again.
AGAIN_SECONDS = 5.0
SELDOM_SECONDS = 60.0
_LOOK_SECONDS = 0.5

# What one machine tells another of the money of a team.
HELD, GONE, GO_ON = "held", "gone", "go_on"
# The name of the creature above whose limit ended the last turn.
HELD_BY = "held_by"


@dataclass
class Spender:
    """One creature of a team; ``cost`` has what those removed below it cost, and
    ``gone`` who they are."""

    creature_id: str
    name: str
    parent_id: str | None
    is_privileged: bool
    cost: dict[str, float] = field(default_factory=no_cost)
    limit: dict[str, float] | None = None
    former_ids: tuple[str, ...] = ()
    gone: dict[str, Any] = field(default_factory=dict)


class MoneyOfTeams:
    """Counts for every creature of one engine."""

    def __init__(self, engine: "Terrarium") -> None:
        self._engine = engine
        # By creature here: its relatives on other machines, and when they were asked.
        self._elsewhere: dict[str, dict[str, Spender]] = {}
        self._asked_at: dict[str, float] = {}
        self._asking: dict[str, asyncio.Task[None]] = {}
        self._tasks: set[asyncio.Task[Any]] = set()
        self._telling: set[str] = set()
        # What is to be told, by the word and the one below whom it is about: the target,
        # what goes with it and who tells it. A newer one takes the place.
        self._words: dict[tuple[str, str], tuple[str, Any, str]] = {}
        self._on_way: set[tuple[str, str]] = set()
        self._back = asyncio.Event()

    def follow(self, creature: "Creature") -> None:
        """Have the agent of ``creature`` ask for the money of its team."""
        creature.agent.team_money = one = MoneyOfOne(self, creature)
        if (plugins := getattr(creature.agent, "plugins", None)) is not None:
            plugins.asks_above = one.stopped

    def close(self) -> None:
        for task in [*self._tasks, *self._asking.values()]:
            task.cancel()

    # ── what is known ────────────────────────────────────────────────

    def _here(self, creature: "Creature") -> Spender:
        plugins = getattr(creature.agent, "plugins", None)
        limit = plugins.money_limit() if plugins is not None else None
        return Spender(
            creature.creature_id,
            creature.name,
            creature.parent_creature_id,
            creature.is_privileged,
            limit=limit,
            former_ids=tuple(creature.former_ids),
            gone=_gone(creature),
        )

    def _known(self, creature: "Creature") -> "Team":
        """The team as last known, without what those here cost."""
        here = self._engine._creatures.values()
        # Removed, or here by now under another id: an old list may still have them.
        past = {cid for one in here for cid in _gone_ids(_gone(one))}
        past.update(cid for one in here for cid in one.former_ids)
        relatives = self._relatives(creature).items()
        members = {cid: one for cid, one in relatives if cid not in past}
        for one in here:
            members[one.creature_id] = self._here(one)
        return Team(members)

    def _relatives(self, creature: "Creature") -> dict[str, Spender]:
        """Those on other machines as last told, also before KT started again."""
        cid = creature.creature_id
        if cid not in self._elsewhere:
            rows = _saved(creature).get("elsewhere")
            if not rows:
                return {}
            self._elsewhere[cid] = _spenders(rows)
        return self._elsewhere[cid]

    async def team(self, creature: "Creature") -> "Team":
        """The team with what everyone cost."""
        await self._ask(creature)
        team = self._known(creature)
        top = [*team.above(creature.creature_id), team.members[creature.creature_id]]
        line = {one.creature_id for member in top for one in team.below(member)}
        line |= {one.creature_id for one in top}
        for cid in line:
            if (one := self._engine._creatures.get(cid)) is not None:
                team.members[cid].cost = await self.cost_of(one)
        return team

    async def cost_of(self, creature: "Creature") -> dict[str, float]:
        """What ``creature`` cost with its sub-agents, and those removed below it."""
        total = no_cost()
        add_cost(total, await creature.agent.whole_cost())
        add_cost(total, _cost_gone(creature))
        return total

    async def told(self, creature: "Creature") -> dict[str, Any]:
        """What other machines are told of a creature here."""
        cost = await self.cost_of(creature)
        here = self._here(creature)
        return {"cost": cost, "limit": here.limit, "gone": here.gone}

    async def _ask(self, creature: "Creature") -> None:
        """Ask the other machines of the team, unless that was done just now."""
        cid, engine = creature.creature_id, self._engine
        if getattr(engine, "_group_link", None) is None or not self._has_kin(creature):
            return
        if time.monotonic() - self._asked_at.get(cid, -FRESH_SECONDS) < FRESH_SECONDS:
            return
        task = self._asking.get(cid)
        if task is None or task.done():
            task = self._asking[cid] = asyncio.create_task(self._take(creature))
        await asyncio.wait({task}, timeout=ASK_SECONDS)

    def _has_kin(self, creature: "Creature") -> bool:
        """Whether somebody of its line here has a creator or children elsewhere."""
        members = {c: self._here(o) for c, o in self._engine._creatures.items()}
        team = Team(members)
        top = [*team.above(creature.creature_id), members[creature.creature_id]]
        line = {one.creature_id for member in top for one in team.below(member)}
        line |= {one.creature_id for one in top}
        return any(kin_elsewhere(self._engine, cid) for cid in line)

    async def _take(self, creature: "Creature") -> None:
        parts = await self._engine._group_link.parts(creature.creature_id)
        if parts is None:
            return
        cid = creature.creature_id
        before = self._relatives(creature)
        known = {}
        for one in (one for part in parts for one in part["creatures"]):
            member = Spender(
                one["creature_id"],
                one["name"],
                one["parent_id"],
                bool(one["is_privileged"]),
                former_ids=tuple(one["former_ids"]),
            )
            if money := one.get("money"):
                member.cost = cost_fields(money["cost"])
                member.limit, member.gone = money["limit"], money.get("gone") or {}
            elif last := before.get(member.creature_id):
                member.cost, member.limit, member.gone = (
                    last.cost,
                    last.limit,
                    last.gone,
                )
            known[member.creature_id] = member
        self._count_removed(before, known)
        self._elsewhere[cid] = known
        self._asked_at[cid] = time.monotonic()
        rows = {one: dict(vars(member)) for one, member in known.items()}
        _save(creature, "elsewhere", rows)

    def _count_removed(
        self, before: dict[str, Spender], known: dict[str, Spender]
    ) -> None:
        """Leave to a creator here what those cost that are gone from other machines."""
        here = {cid: self._here(one) for cid, one in self._engine._creatures.items()}
        # Those that came here since are no others under their former ids.
        former = {cid for one in here.values() for cid in one.former_ids}
        before = {cid: one for cid, one in before.items() if cid not in former}
        present = Team({**known, **here})
        for one in self._engine._creatures.values():
            gone = _gone(one)
            left = {cid: cost for cid, cost in gone.items() if not present.knows(cid)}
            _save(one, GONE, left)
        for cid, one in before.items():
            if present.knows(cid):
                continue
            above = Team({**before, **here}).above(cid)
            heir = next((up for up in above if present.knows(up.creature_id)), None)
            if heir is not None and heir.creature_id in here:
                row = {**one.cost, "name": one.name, "gone": one.gone}
                row["former_ids"] = one.former_ids
                _add_gone(self._engine._creatures[heir.creature_id], {cid: row})

    def buds_apart(self, creature: "Creature") -> list[str]:
        """The names of the buds of ``creature`` whose money it does not count."""
        buds = [
            one
            for one in graph_members(self._engine, creature.graph_id)
            if one is not creature
            and one.descent is not None
            and one.descent.of == record_key(creature)
        ]
        if not buds:
            return []
        team = self._known(creature)
        below = {
            one.creature_id for one in team.below(team.members[creature.creature_id])
        }
        return sorted(one.name for one in buds if one.creature_id not in below)

    # ── a limit that is reached ──────────────────────────────────────

    async def stopped(self, creature: "Creature") -> StopTurn | None:
        """The end of the turn of ``creature`` when a limit above it is reached."""
        cid, top = creature.creature_id, await self._holder(creature)
        _save(creature, HELD_BY, top.name if top is not None else "")
        if top is None:
            self._words.pop((HELD, cid), None)
            return None
        self._tell(top.creature_id, HELD, cid, cid, sender=cid)
        limit = dollars(top.limit["hard"])
        return StopTurn(
            f"the money limit of ${limit} of {top.name} is reached",
            parts={"limit": limit},
            note={"kind": LIMIT_ABOVE, "name": top.name, "limit": limit},
        )

    def limits_over(self, creature: "Creature") -> list[tuple[str, str]]:
        """The name and the dollars of each limit that ``creature`` works under."""
        if creature.is_privileged:
            return []
        above = self._known(creature).above(creature.creature_id)
        return [(one.name, dollars(one.limit["hard"])) for one in above if one.limit]

    async def _holder(self, creature: "Creature") -> Spender | None:
        """The highest of those above ``creature`` whose limit is reached."""
        if creature.is_privileged or not creature.parent_creature_id:
            return None
        team = await self.team(creature)
        over = [one for one in team.above(creature.creature_id) if team.is_spent(one)]
        return over[-1] if over else None

    async def allow_above(self, creature: "Creature") -> bool:
        """Raise the limit that holds ``creature``, also on another machine.

        False when none held it. One that is no longer reached lets it go on too. Raises
        an ``UnansweredError`` when the machine with the limit cannot be asked.
        """
        cid, top = creature.creature_id, await self._holder(creature)
        if top is None:
            if not _saved(creature).get(HELD_BY):
                return False
            _save(creature, HELD_BY, "")
            creature.agent.go_on_beyond()
            return True
        if self._find(top.creature_id) is not None:
            return await self.allow(top.creature_id, cid)
        link = getattr(self._engine, "_group_link", None)
        return link is not None and await link.allow_more(cid, top.creature_id)

    async def allow(self, to: str, held: str) -> bool:
        """Raise the limit of a creature here, which holds ``held`` below it."""
        top = self._find(to)
        if top is None:
            return False
        _hold(top, held)
        self._asked_at.clear()
        await top.agent.plugins.before_request()
        return await top.agent.allow_more()

    def release(self, top: "Creature") -> bool:
        """Have everyone go on that the limit of ``top`` held."""
        held = list(_saved(top).get(HELD) or ())
        if not held:
            return False
        _save(top, HELD, [])
        self._keep(self._release(top, held))
        return True

    def allowed(self, creature: "Creature") -> None:
        """The drives of ``creature`` that rested at a limit go on."""
        drives = getattr(self._engine, "_drive_runtime", None)
        if drives is not None:
            drives.on_more_allowed(creature.creature_id)

    async def _release(self, top: "Creature", held: list[str]) -> None:
        team = await self.team(top)
        below = {one.creature_id for one in team.below(team.members[top.creature_id])}
        for cid in below | set(held):
            self._tell(cid, GO_ON, cid, cid in held, sender=top.creature_id)

    # ── a word to a creature, here or on another machine ─────────────

    def _tell(self, to: str, word: str, below: str, value: Any, *, sender: str) -> None:
        """Have ``to`` hear the word about ``below``, instead of one still on its way."""
        key = (word, below)
        self._words[key] = (to, value, sender)
        if key not in self._on_way:
            self._on_way.add(key)
            self._keep(self._bring(key))

    async def _bring(self, key: tuple[str, str]) -> None:
        """Hand a word over, as it is by then; one for a machine that is away waits."""
        wait = AGAIN_SECONDS
        try:
            while (now := self._words.get(key)) is not None:
                if not await self._hand_over(key[0], *now):
                    with suppress(asyncio.TimeoutError):
                        await asyncio.wait_for(self._back.wait(), wait)
                    wait = min(wait * 2, SELDOM_SECONDS)
                elif self._words.get(key) == now:
                    return
        finally:
            self._on_way.discard(key)
            self._words.pop(key, None)

    async def _hand_over(self, word: str, to: str, value: Any, sender: str) -> bool:
        if await self.hear(to, word, value):
            return True
        link = getattr(self._engine, "_group_link", None)
        return link is None or await link.money(sender, to, word, value)

    def try_now(self) -> None:
        """Try again at once what waits: a machine may be back."""
        back, self._back = self._back, asyncio.Event()
        back.set()

    def _find(self, creature_id: str) -> "Creature | None":
        """A creature here, also by an earlier id."""
        here = self._engine._creatures
        return here.get(creature_id) or next(
            (one for one in here.values() if creature_id in one.former_ids), None
        )

    async def hear(self, to: str, word: str, value: Any) -> bool:
        """Take a word for a creature here; False when it is not here."""
        creature = self._find(to)
        if creature is None:
            return False
        agent = creature.agent
        match word:
            case "held":
                _hold(creature, value)
                if to not in self._telling:
                    self._telling.add(to)
                    self._keep(self._tell_user(creature, to))
            case "gone":
                _add_gone(creature, value)
            case "go_on":
                self._asked_at.clear()
                waits = bool(value or _saved(creature).get(HELD_BY))
                await agent.plugins.before_request()
                if agent.plugins.allow_more() or waits:
                    agent.go_on_beyond()
        return True

    async def _tell_user(self, top: "Creature", key: str) -> None:
        """Have ``top`` say once that the limit is reached, when no turn of it does."""
        try:
            while not top.agent.turn_over:
                await asyncio.sleep(_LOOK_SECONDS)
            if not await top.agent.tell_limit():
                self.release(top)
        finally:
            self._telling.discard(key)

    async def spent(self, creature: "Creature") -> dict[str, Any] | None:
        """What stays with its creator when ``creature`` goes; None for one with a count
        of its own. A creator on another machine is told at once."""
        creator, link = creature.parent_creature_id, None
        if creature.is_privileged or not creator:
            return None
        cost = {**await self.cost_of(creature), "name": creature.name}
        cost |= {"former_ids": list(creature.former_ids), "gone": _gone(creature)}
        if creator not in self._engine._creatures:
            link = getattr(self._engine, "_group_link", None)
        if link is not None:
            value = {creature.creature_id: cost}
            told = link.money(creature.creature_id, creator, GONE, value)
            with suppress(asyncio.TimeoutError):
                await asyncio.wait_for(told, ASK_SECONDS)
        return cost

    def left(
        self, creature: "Creature", heir: str | None, spent: dict[str, Any] | None
    ) -> None:
        """``creature`` was removed, and the ``heir`` of its children counts it."""
        above = self._engine._creatures.get(heir or "")
        if above is not None and spent is not None:
            _add_gone(above, {creature.creature_id: spent})

    def _keep(self, work: Any) -> None:
        task = asyncio.get_running_loop().create_task(work)
        self._tasks.add(task)
        task.add_done_callback(self._ended)

    def _ended(self, task: asyncio.Task[Any]) -> None:
        self._tasks.discard(task)
        if not task.cancelled() and (error := task.exception()) is not None:
            logger.warning("Money of a team not settled", error=str(error))


class Team:
    """Who is above and below whom, by id, over all machines."""

    def __init__(self, members: dict[str, Spender]) -> None:
        self.members = members
        self._now = {old: c for c, one in members.items() for old in one.former_ids}

    def knows(self, creature_id: str) -> bool:
        """Whether it is here, perhaps under a new id."""
        return creature_id in self.members or creature_id in self._now

    def _parent(self, one: Spender) -> Spender | None:
        """The creator that counts what ``one`` costs."""
        if one.is_privileged or not one.parent_id:
            return None
        parent_id = self._now.get(one.parent_id, one.parent_id)
        return self.members.get(one.parent_id) or self.members.get(parent_id)

    def above(self, creature_id: str) -> list[Spender]:
        """The creators above, the nearest first."""
        found: list[Spender] = []
        one = self._parent(self.members[creature_id])
        while one is not None and one not in found:
            found.append(one)
            one = self._parent(one)
        return found

    def below(self, top: Spender) -> Iterator[Spender]:
        """Everyone whose cost ``top`` counts."""
        for cid, one in self.members.items():
            if one is not top and any(up is top for up in self.above(cid)):
                yield one

    def cost_below(self, top: Spender) -> dict[str, float]:
        total = no_cost()
        for one in self.below(top):
            add_cost(total, one.cost)
        return total

    def is_spent(self, top: Spender) -> bool:
        """Whether ``top`` has a limit and its team reached it."""
        if not top.limit or top.limit["hard"] <= 0:
            return False
        used = paid_usd(top.cost) + paid_usd(self.cost_below(top))
        return used >= top.limit["hard"]


class MoneyOfOne:
    """The ``team_money`` of one agent."""

    def __init__(self, teams: MoneyOfTeams, creature: "Creature") -> None:
        self._teams, self._creature = teams, creature

    async def costs(self) -> list[tuple[str, dict[str, float]]]:
        team = await self._teams.team(self._creature)
        below = team.below(team.members[self._creature.creature_id])
        found = [part for one in below for part in _parts(one.name, one.cost, one.gone)]
        return found + _parts_gone(_gone(self._creature))

    async def stopped(self) -> StopTurn | None:
        return await self._teams.stopped(self._creature)

    async def allow_above(self) -> bool:
        return await self._teams.allow_above(self._creature)

    def held_by(self) -> str:
        return _saved(self._creature).get(HELD_BY) or ""

    def release(self) -> bool:
        return self._teams.release(self._creature)

    def allowed(self) -> None:
        self._teams.allowed(self._creature)

    def bud_of(self) -> str:
        return (bud_of(self._creature) or {}).get("name", "")

    def buds_apart(self) -> list[str]:
        return self._teams.buds_apart(self._creature)


def _hold(top: "Creature", below: str) -> None:
    """Note that the limit of ``top`` holds one below it."""
    held = _saved(top).get(HELD) or []
    if below not in held:
        _save(top, HELD, [*held, below])


def _row(creature: "Creature") -> str:
    return f"{creature.agent.config.name}:team_money"


def _saved(creature: "Creature") -> dict[str, Any]:
    """What the session keeps: ``held``, those it holds back, ``held_by``, who holds it,
    ``gone``, what removed ones cost by id, and ``elsewhere``, its relatives on other
    machines as last known."""
    store = getattr(creature.agent, "session_store", None)
    if store is not None and creature.money_store is not store:
        saved = store.state.get(_row(creature))
        saved = saved if isinstance(saved, Mapping) else {}
        news = {name: value for name, value in creature.money_kept.items() if value}
        creature.money_kept, creature.money_store = {**saved, **news}, store
    return creature.money_kept


def _save(creature: "Creature", name: str, value: Any) -> None:
    before = _saved(creature)
    if before.get(name) == value:
        return
    kept = {**before, name: value}
    creature.money_kept = kept
    store = getattr(creature.agent, "session_store", None)
    if store is not None:
        store.state[_row(creature)] = kept


def _gone(creature: "Creature") -> dict[str, Any]:
    """Those removed below ``creature`` by id: cost, name, and ``gone`` of their own."""
    return _saved(creature).get(GONE) or {}


def _parts(
    name: str, cost: dict[str, float], gone: Mapping[str, Mapping[str, Any]]
) -> list[tuple[str, dict[str, float]]]:
    """What ``name`` cost alone, and each of those that are ``gone`` and in ``cost``."""
    below = no_cost()
    for row in gone.values():
        add_cost(below, row)
    alone = {kind: max(0, value - below[kind]) for kind, value in cost.items()}
    return [(name, alone), *_parts_gone(gone)]


def _parts_gone(
    gone: Mapping[str, Mapping[str, Any]],
) -> list[tuple[str, dict[str, float]]]:
    return [
        part
        for row in gone.values()
        for part in _parts(row["name"], cost_fields(row), row.get("gone") or {})
    ]


def _cost_gone(creature: "Creature") -> dict[str, float]:
    """What those cost that were removed below ``creature``."""
    total = no_cost()
    for cost in _gone(creature).values():
        add_cost(total, cost)
    return total


def _gone_ids(gone: Mapping[str, Mapping[str, Any]]) -> set[str]:
    """The ids that those in ``gone`` have and had."""
    return {*gone, *(old for row in gone.values() for old in row.get("former_ids", ()))}


def _add_gone(creature: "Creature", costs: Mapping[str, Mapping[str, Any]]) -> None:
    """Count those that are gone, by id with their names, each once with the most it is
    known to cost."""
    gone = dict(_gone(creature))
    for cid, cost in costs.items():
        if not any(cost_fields(cost).values()):
            continue
        if cid not in gone and cid in _gone_ids(gone):
            continue
        former = list(cost.get("former_ids") or ())
        for old in former:
            gone.pop(old, None)
        if paid_usd(cost) >= paid_usd(gone.get(cid) or no_cost()):
            name = str(cost.get("name") or cid)
            row = {**cost_fields(cost), "name": name, "former_ids": former}
            gone[cid] = {**row, "gone": dict(cost.get("gone") or {})}
    _save(creature, GONE, gone)


def _spenders(rows: Mapping[str, Any]) -> dict[str, Spender]:
    return {
        cid: Spender(**{**row, "former_ids": tuple(row["former_ids"])})
        for cid, row in rows.items()
    }


__all__ = ["MoneyOfTeams", "Spender", "Team"]
