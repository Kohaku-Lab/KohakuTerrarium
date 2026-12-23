"""How far a creature's team may grow: read from it, in words, and as the fields of a form."""

from dataclasses import dataclass
from typing import Any

from kohakuterrarium.core.config.types import UNLIMITED
from kohakuterrarium.terrarium.spawn.budget import generations_left, spawn_limits

GENERATIONS = (0, 1, 2, 3, 5)
TOTALS = (5, 10, 20, 50, 100)


@dataclass(frozen=True)
class Growth:
    """The limits of one creature; None is unlimited."""

    privileged: bool
    # generations that may still grow below it, for a privileged one below each new creature
    generations: int | None
    # how many may be alive below it, when nobody is above it
    total: int | None


def growth(creature: Any) -> Growth | None:
    """None for a creature in a server that does not say."""
    if hasattr(creature, "growth"):
        told = creature.growth
        if not told:
            return None
        left, limits = told["generations_left"], told["spawn"]
    else:
        left, limits = generations_left(creature), spawn_limits(creature)
    privileged = bool(creature.is_privileged)
    return Growth(
        privileged,
        limits["child_generations"] if privileged else left,
        limits["total"],
    )


def rows(limits: Growth, alive: int, topmost: bool) -> list[tuple[str, str]]:
    """What the page says; ``alive``: how many are below it, ``topmost``: nobody is above."""
    count = limits.generations
    if count is None:
        said = "any number of generations"
    elif count == 0:
        said = "nobody"
    else:
        said = f"{count} generation{'' if count == 1 else 's'}"
    found = [("may spawn", said)]
    if limits.privileged:
        # it has no limit of its own; what follows is each new creature's
        found = [("may spawn", "anybody"), ("new ones", said)]
    if topmost:
        most = "no limit" if limits.total is None else f"at most {limits.total}"
        found.append(("below it", f"{alive} alive, {most}"))
    elif alive:
        found.append(("below it", f"{alive} alive"))
    return found


def fields(limits: Growth, alive: int, topmost: bool) -> list[dict]:
    """The limits as form fields, named as ``set_spawn_budget`` takes them."""
    whose = "each new creature" if limits.privileged else "it"
    found = [
        _field(
            "generations",
            "Generations",
            GENERATIONS,
            limits.generations,
            f"how many generations {whose} may still spawn",
        )
    ]
    if topmost:
        about = f"how many may be alive below it, now {alive}"
        found.append(_field("total", "Creatures", TOTALS, limits.total, about))
    return found


def _field(name: str, label: str, offered: tuple, limit: int | None, hint: str) -> dict:
    numbers = {*offered, *(() if limit is None else (limit,))}
    return {
        "name": name,
        "label": label,
        "control": "select",
        "value": UNLIMITED if limit is None else str(limit),
        "options": [*map(str, sorted(numbers)), UNLIMITED],
        "hint": hint,
    }


def changed(before: list[dict], values: dict[str, str]) -> dict[str, int | str]:
    """The limits that are not what they were."""
    return {
        f["name"]: value if value == UNLIMITED else int(value)
        for f in before
        if (value := values[f["name"]]) != f["value"]
    }
