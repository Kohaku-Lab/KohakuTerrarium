"""How many creatures may live below a creature.

A privileged creature has no limit. The ones it spawns are the first
generation, theirs the second and so on. A creature of generation n may have
``floor(first * ratio ** (n - 1))`` living creatures below it, children and
their children alike, so a child's team is always part of its creator's.
``first`` and ``ratio`` belong to a whole line; ``limit`` replaces the number
for one creature. See :class:`~kohakuterrarium.core.config.types.SpawnConfig`.
"""

from collections.abc import Mapping
from dataclasses import asdict, dataclass, fields, replace
from typing import TYPE_CHECKING, Any

from kohakuterrarium.core.config.load import check_spawn_value
from kohakuterrarium.core.config.types import UNLIMITED, SpawnConfig
from kohakuterrarium.errors import ConfigError, InvalidRequestError
from kohakuterrarium.terrarium.creature.host_resources import settings_of_host
from kohakuterrarium.terrarium.graph.ownership import (
    ancestors,
    descendants,
    kin_elsewhere,
)
from kohakuterrarium.terrarium.spawn.settings import limit_of, load_settings

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.creature.host import Creature
    from kohakuterrarium.terrarium.engine.engine import Terrarium

# Clears a stated value, so that the next wider setting holds again.
DEFAULT = "default"


@dataclass(frozen=True)
class Place:
    """Where a creature of another machine stands in its line."""

    is_privileged: bool
    generation: int
    spawn: SpawnConfig

    @classmethod
    def of(cls, creature: Any) -> "Place":
        return cls(creature.is_privileged, creature.generation, creature.spawn)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Place":
        known = {one.name for one in fields(SpawnConfig)}
        spawn = SpawnConfig(**{k: v for k, v in data["spawn"].items() if k in known})
        return cls(bool(data["is_privileged"]), int(data["generation"]), spawn)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class Room:
    """The living creatures below one, and what may still be added; None is unlimited."""

    used: int
    limit: int | None
    # What the limits of the creatures above leave as well.
    left: int | None

    @property
    def in_words(self) -> str:
        """``3 of 16``, or ``3`` without a limit."""
        return str(self.used) if self.limit is None else f"{self.used} of {self.limit}"


def privileged_by_default(parent_id: str | None) -> bool:
    """Whether a creature added without a stated privilege is privileged.

    One the user adds is; one another creature spawns is not. A recipe states
    the privilege of its members: ``root`` and ``privileged: true`` are, any
    other member is an ordinary creature of the first generation.
    """
    return parent_id is None


def configured(creature: "Creature") -> SpawnConfig:
    """The ``spawn`` block of a creature's config."""
    config = getattr(creature.agent, "config", None)
    stated = getattr(config, "spawn", None)
    return stated if isinstance(stated, SpawnConfig) else SpawnConfig()


def generation_of(creature: "Creature") -> int:
    """0 for a privileged creature, 1 for one it spawned, and so on."""
    return 0 if creature.is_privileged else creature.generation


def rule_of(creature: "Creature") -> tuple[int | None, float]:
    """The ``first`` (None is unlimited) and ``ratio`` of a creature's line."""
    stated, told = creature.spawn, settings_of_host(creature)
    general = load_settings() if told is None else told.spawn
    first = general.first if stated.first is None else stated.first
    ratio = general.ratio if stated.ratio is None else stated.ratio
    return _count(first), ratio


def spawn_limit(creature: "Creature") -> int | None:
    """How many creatures may live below ``creature``; None is unlimited."""
    if creature.is_privileged:
        return None
    if creature.spawn.limit is not None:
        return _count(creature.spawn.limit)
    return _by_rule(creature, creature.generation)


def child_limit(creature: "Creature") -> int | None:
    """How many may live below a new child of ``creature``; None is unlimited."""
    return _by_rule(creature, generation_of(creature) + 1)


def spawn_facts(creature: "Creature") -> dict[str, Any]:
    """The limits of ``creature`` for a client; None is unlimited."""
    first, ratio = rule_of(creature)
    return {
        "generation": generation_of(creature),
        "limit": spawn_limit(creature),
        "child_limit": child_limit(creature),
        "first": first,
        "ratio": ratio,
    }


def may_spawn(creature: "Creature") -> bool:
    """Whether any creature may ever live below ``creature``."""
    return spawn_limit(creature) != 0


def birth(
    creature: "Creature", parent: "Creature | Place | None", asked: int | None = None
) -> None:
    """Place a new creature in its line.

    A spawned one follows the rule of its creator's line; its own config and
    ``asked`` can only lower how many may live below it.
    """
    stated = configured(creature)
    if parent is None:
        creature.generation, creature.spawn = 1, stated
        return
    creature.generation = generation_of(parent) + 1
    line = SpawnConfig(first=parent.spawn.first, ratio=parent.spawn.ratio)
    creature.spawn = line
    most = _by_rule(creature, creature.generation)
    given = [n for n in (_count(stated.limit), asked) if n is not None]
    if given and (most is None or min(given) < most):
        creature.spawn = replace(line, limit=min(given))


def restore(creature: "Creature", generation: int) -> None:
    """Take up a saved place in a line; the saved config holds its limits."""
    creature.generation, creature.spawn = generation, configured(creature)


def in_line(stated: SpawnConfig, above: SpawnConfig) -> SpawnConfig:
    """``stated`` with ``first`` and ``ratio`` of the creator where it leaves them open."""
    return replace(
        stated,
        first=above.first if stated.first is None else stated.first,
        ratio=above.ratio if stated.ratio is None else stated.ratio,
    )


def follow_line(creature: "Creature", above: SpawnConfig) -> bool:
    """Take the open limits of ``creature`` from its creator; whether any changed."""
    before, creature.spawn = creature.spawn, in_line(creature.spawn, above)
    return creature.spawn != before


def room_below(engine: "Terrarium", creature: "Creature") -> Room:
    """How full the team of ``creature`` is."""
    line = _line(engine, creature)
    used, limit = line[0][1:]
    free = [max(most - n, 0) for _, n, most in line if most is not None]
    return Room(used, limit, min(free) if free else None)


def spawn_refusal(engine: "Terrarium", parent: "Creature") -> str:
    """Why ``parent`` may not spawn a creature now; empty when it may."""
    creator = engine._creatures.get(parent.parent_creature_id or "")
    named = kin_elsewhere(engine, parent.creature_id).get("creator")
    named = creator.name if creator is not None else named
    whom = f"`{named}` or the user" if named else "the user"
    if not may_spawn(parent):
        return f"You may not have creatures below you. Ask {whom} for one."
    graph = engine.get_graph(parent.graph_id)
    cap = graph.max_creatures
    living = len(graph.resident_ids)
    if cap and living >= cap:
        return (
            f"The group has {living} of {cap} creatures: remove one "
            "whose work is done, or ask the user for more."
        )
    for holder, used, limit in _line(engine, parent):
        if limit is not None and used >= limit:
            own = holder is parent
            has = "You have" if own else f"`{holder.name}` has"
            return (
                f"{has} {used} of {limit} creatures below {'you' if own else 'it'}: "
                f"remove one whose work is done, or ask {whom} for more and say "
                "how many."
            )
    return ""


def set_budget(
    engine: "Terrarium", creature: "Creature", values: dict[str, Any]
) -> list["Creature"]:
    """Change ``limit``, ``first`` or ``ratio``; ``"default"`` clears one.

    ``limit`` is about ``creature`` alone. ``first`` and ``ratio`` go to its
    whole line, down to the next privileged creature. Returns the creatures
    whose limits may have changed.
    """
    stated = {key: _stated(key, value) for key, value in values.items()}
    if stated.get("limit") is not None and creature.is_privileged:
        raise InvalidRequestError(f"{creature.name!r} is privileged and has no limit")
    creature.spawn = replace(creature.spawn, **stated)
    changed = [creature]
    rule = {key: stated[key] for key in ("first", "ratio") if key in stated}
    if rule:
        links = engine.get_graph(creature.graph_id).parent_links
        line = {creature.creature_id}
        for below in _below(engine, creature):
            if below.is_privileged or links[below.creature_id] not in line:
                continue
            line.add(below.creature_id)
            below.spawn = replace(below.spawn, **rule)
            changed.append(below)
    return changed


def _stated(key: str, value: Any) -> int | float | str | None:
    if value == DEFAULT:
        return None
    try:
        return check_spawn_value(key, value)
    except ConfigError as exc:
        raise InvalidRequestError(str(exc)) from exc


def _count(value: int | str | None) -> int | None:
    return None if value in (None, UNLIMITED) else int(value)


def _by_rule(creature: "Creature", generation: int) -> int | None:
    first, ratio = rule_of(creature)
    if first is None:
        return None
    return limit_of(first, ratio, generation)


def _below(engine: "Terrarium", creature: "Creature") -> list["Creature"]:
    graph = engine.get_graph(creature.graph_id)
    return [engine.get_creature(c) for c in descendants(graph, creature.creature_id)]


def _line(
    engine: "Terrarium", creature: "Creature"
) -> list[tuple["Creature", int, int | None]]:
    """``creature`` and those above it up to a privileged one: used and limit of each."""
    graph = engine.get_graph(creature.graph_id)
    found = []
    for cid in (creature.creature_id, *ancestors(graph, creature.creature_id)):
        holder = engine.get_creature(cid)
        found.append((holder, len(descendants(graph, cid)), spawn_limit(holder)))
        if holder.is_privileged:
            break
    return found
