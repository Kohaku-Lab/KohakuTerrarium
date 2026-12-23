"""How many generations and creatures a creature may still spawn.

A limited creature holds the number of generations that may grow below it; each
child gets one less. A privileged creature has no such number: its children
start with its configured ``spawn.generations``. The living creatures below the
topmost creature of a line are counted against that one's ``spawn.total``.
"""

from dataclasses import replace
from typing import TYPE_CHECKING, Any

from kohakuterrarium.core.config.types import UNLIMITED, SpawnConfig
from kohakuterrarium.errors import InvalidRequestError
from kohakuterrarium.terrarium.graph.ownership import ancestors, descendants

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.creature.host import Creature
    from kohakuterrarium.terrarium.engine.engine import Terrarium

DEFAULT_GENERATIONS = 2
DEFAULT_TOTAL = 20


def privileged_by_default(parent_id: str | None) -> bool:
    """Whether a creature added without a stated privilege is privileged.

    One the user adds is; one another creature spawns is not. A recipe states
    the privilege of its members: ``root`` and ``privileged: true`` are, any
    other member is an ordinary creature with the default budget.
    """
    return parent_id is None


def _settings(creature: "Creature") -> SpawnConfig:
    config = getattr(creature.agent, "config", None)
    settings = getattr(config, "spawn", None)
    return settings if isinstance(settings, SpawnConfig) else SpawnConfig()


def _limit(value: int | str | None, default: int) -> int | None:
    """A configured limit as a number; None when it is unlimited."""
    if value is None:
        return default
    return None if value == UNLIMITED else int(value)


def _stricter(first: int | None, second: int | None) -> int | None:
    given = [value for value in (first, second) if value is not None]
    return min(given) if given else None


def generations_left(creature: "Creature") -> int | None:
    """Generations that may still grow below ``creature``; None is unlimited."""
    return None if creature.is_privileged else creature.generations


def child_generations(creature: "Creature") -> int | None:
    """The most generations a new child of ``creature`` gets; None is unlimited."""
    if creature.is_privileged:
        return _limit(_settings(creature).generations, DEFAULT_GENERATIONS)
    left = creature.generations
    return None if left is None else max(left - 1, 0)


def spawn_limits(creature: "Creature") -> dict[str, int | None]:
    """What a child of ``creature`` starts with, and how many may live below it.

    ``total`` applies when no other creature is above this one, or when its own
    config sets it.
    """
    return {
        "child_generations": child_generations(creature),
        "total": _limit(_settings(creature).total, DEFAULT_TOTAL),
    }


def may_spawn(creature: "Creature") -> bool:
    """Whether ``creature`` has a generation left to spawn."""
    return generations_left(creature) != 0


def birth_generations(
    creature: "Creature", parent: "Creature | None", asked: int | None = None
) -> int | None:
    """The generations ``creature`` starts with; ``asked`` can only lower them."""
    own = _settings(creature).generations
    if parent is None:
        given = _limit(own, DEFAULT_GENERATIONS)
    else:
        given = child_generations(parent)
        if own is not None:
            given = _stricter(given, _limit(own, DEFAULT_GENERATIONS))
    return _stricter(given, asked)


def team_room(engine: "Terrarium", creature: "Creature") -> tuple[int, int | None]:
    """The living creatures below ``creature``'s source, and how many may live."""
    graph = engine.get_graph(creature.graph_id)
    source = _source(engine, creature)
    limit = _limit(_settings(source).total, DEFAULT_TOTAL)
    return len(descendants(graph, source.creature_id)), limit


def _source(engine: "Terrarium", creature: "Creature") -> "Creature":
    above = ancestors(engine.get_graph(creature.graph_id), creature.creature_id)
    return engine.get_creature(above[-1]) if above else creature


def spawn_refusal(
    engine: "Terrarium", parent: "Creature", asked: int | None = None
) -> str:
    """Why ``parent`` may not spawn a creature now; empty when it may."""
    if not may_spawn(parent):
        creator = engine._creatures.get(parent.parent_creature_id or "")
        whom = f"`{creator.name}`" if creator is not None else "the user"
        return (
            "You may not spawn: no generation is left for your team. Ask "
            f"{whom} when the work needs another creature."
        )
    most = child_generations(parent)
    if asked is not None and most is not None and asked > most:
        return f"A child of yours gets at most {most} generations, not {asked}."
    graph = engine.get_graph(parent.graph_id)
    cap = graph.max_creatures
    living = len(graph.resident_ids)
    if cap and living >= cap:
        return _no_room(living, cap, "in the group")
    used, limit = team_room(engine, parent)
    if limit is not None and used >= limit:
        return _no_room(used, limit)
    line = [parent.creature_id, *ancestors(graph, parent.creature_id)]
    for holder in (engine.get_creature(cid) for cid in line[:-1]):
        own = _settings(holder).total
        limit = _limit(own, DEFAULT_TOTAL) if own is not None else None
        used = len(descendants(graph, holder.creature_id))
        if limit is not None and used >= limit:
            return _no_room(used, limit, f"below `{holder.name}`")
    return ""


def _no_room(used: int, limit: int, where: str = "") -> str:
    place = f" {where}" if where else ""
    return (
        f"No room: {used} of {limit} creatures{place}. Remove one whose work is "
        "done, or ask the user."
    )


def restore_generations(
    creatures: "dict[str, Creature]", saved: dict[str, int | str | None]
) -> None:
    """Give restored creatures their saved generations.

    ``None`` in ``saved`` marks a creature from a session without the record;
    it gets what a creature in its place would be given.
    """
    waiting = dict(creatures)
    while waiting:
        ready = [
            c for c in waiting.values() if c.parent_creature_id not in waiting
        ] or list(waiting.values())
        for creature in ready:
            del waiting[creature.creature_id]
            value = saved.get(creature.creature_id)
            creature.generations = (
                birth_generations(
                    creature, creatures.get(creature.parent_creature_id or "")
                )
                if value is None
                else _limit(value, DEFAULT_GENERATIONS)
            )


def set_budget(
    engine: "Terrarium", creature: "Creature", limits: dict[str, Any]
) -> list["Creature"]:
    """Change a creature's ``generations`` and/or ``total`` limits.

    On a privileged creature ``generations`` is what each new child starts with.
    Lowering a limited creature's generations lowers those below it as far as
    needed. Returns the creatures whose generations changed.
    """
    for key, value in limits.items():
        valid = value == UNLIMITED or (type(value) is int and value >= 0)
        if key not in ("generations", "total") or not valid:
            raise InvalidRequestError(
                f"{key} must be a whole number from 0 or {UNLIMITED!r}, got {value!r}"
            )
    config = creature.agent.config
    changed: list["Creature"] = []
    config.spawn = replace(config.spawn, **limits)
    if "generations" in limits:
        if not creature.is_privileged:
            creature.generations = _limit(limits["generations"], DEFAULT_GENERATIONS)
            changed.append(creature)
            graph = engine.get_graph(creature.graph_id)
            for cid in descendants(graph, creature.creature_id):
                below = engine.get_creature(cid)
                parent = engine.get_creature(graph.parent_links[cid])
                kept = _stricter(below.generations, child_generations(parent))
                if not below.is_privileged and kept != below.generations:
                    below.generations = kept
                    changed.append(below)
    return changed
