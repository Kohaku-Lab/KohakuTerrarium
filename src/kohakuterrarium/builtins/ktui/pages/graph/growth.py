"""How many creatures may live below one: read from it, in words, and as the fields of a form."""

from dataclasses import dataclass
from typing import Any

from kohakuterrarium.core.config.types import UNLIMITED
from kohakuterrarium.terrarium.spawn.budget import spawn_facts

COUNTS = (0, 4, 8, 16, 32, 64)
RATIOS = (0, 0.25, 0.5, 0.75, 1)


@dataclass(frozen=True)
class Growth:
    """The limits of one creature; None is unlimited."""

    privileged: bool
    # how many may live below it, and below each new creature of its own
    limit: int | None
    child_limit: int | None
    # what its whole line follows: the first generation, and what each further one keeps
    first: int | None
    ratio: float

    def full(self, alive: int) -> bool:
        """Whether its own limit is reached; one that may have nobody is not full."""
        return bool(self.limit) and alive >= self.limit


def growth(creature: Any) -> Growth | None:
    """None for a creature in a server that does not say."""
    told = creature.growth if hasattr(creature, "growth") else spawn_facts(creature)
    if not told or "limit" not in told:
        return None
    named = {k: told[k] for k in ("limit", "child_limit", "first", "ratio")}
    return Growth(bool(creature.is_privileged), **named)


def rows(limits: Growth, alive: int) -> list[tuple[str, str]]:
    """What the page says; ``alive``: how many are below it."""
    below = f"{alive} alive, {_most(limits.limit)}"
    if limits.full(alive):
        below += ": full"
    found = [("below it", below)]
    if limits.privileged:
        found.append(("new ones", f"{_most(limits.child_limit)} below each"))
    return found


def fields(limits: Growth, alive: int) -> list[dict]:
    """The limits as form fields, named as ``set_spawn_budget`` takes them."""
    if not limits.privileged:
        more = () if limits.limit is None else (limits.limit * 2,)
        about = f"how many may be alive below it, theirs included; now {alive}"
        found = _field("limit", "Creatures", (*COUNTS, *more), limits.limit, about)
        return [found]
    return line_fields(limits.first, limits.ratio, "creature it spawns")


def line_fields(first: int | None, ratio: float, whose: str) -> list[dict]:
    """What a whole line follows as form fields; ``whose`` the first generation is."""
    about = f"how many may be alive below each {whose}"
    further = "what each further generation may have of that; 1 is as many"
    return [
        _field("first", "First generation", COUNTS, first, about),
        _field("ratio", "Further ones", RATIOS, ratio, further),
    ]


def _most(limit: int | None) -> str:
    return "no limit" if limit is None else f"at most {limit}"


def _field(
    name: str, label: str, offered: tuple, limit: int | float | None, hint: str
) -> dict:
    numbers = {*offered, *(() if limit is None else (limit,))}
    choices = [f"{n:g}" for n in sorted(numbers)]
    return {
        "name": name,
        "label": label,
        "control": "select",
        "value": UNLIMITED if limit is None else f"{limit:g}",
        "options": choices if name == "ratio" else [*choices, UNLIMITED],
        "hint": hint,
    }


def changed(before: list[dict], values: dict[str, str]) -> dict[str, int | float | str]:
    """The limits that are not what they were."""
    return {
        f["name"]: _number(f["name"], value)
        for f in before
        if (value := values[f["name"]]) != f["value"]
    }


def _number(name: str, value: str) -> int | float | str:
    if value == UNLIMITED:
        return value
    return float(value) if name == "ratio" else int(value)
