"""How many creatures may live below one: read from it, in words, and as the fields of a form."""

from dataclasses import dataclass
from typing import Any

from kohakuterrarium.builtins.ktui.words import say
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
    said = say("{alive} alive, {most}") + (": full" if limits.full(alive) else "")
    below = say(said, alive=alive, most=_most(limits.limit))
    found = [(say("below it"), below)]
    if limits.privileged:
        found.append(
            (say("new ones"), say("{most} below each", most=_most(limits.child_limit)))
        )
    return found


def fields(limits: Growth, alive: int) -> list[dict]:
    """The limits as form fields, named as ``set_spawn_budget`` takes them."""
    if not limits.privileged:
        more = () if limits.limit is None else (limits.limit * 2,)
        about = say(
            "how many may be alive below it, theirs included; now {alive}", alive=alive
        )
        found = _field("limit", say("Creatures"), (*COUNTS, *more), limits.limit, about)
        return [found]
    about = say("how many may be alive below each creature it spawns")
    return line_fields(limits.first, limits.ratio, about)


def line_fields(first: int | None, ratio: float, about: str) -> list[dict]:
    """What a whole line follows as form fields; ``about``: what the first one says."""
    further = say("what each further generation may have of that; 1 is as many")
    return [
        _field("first", say("First generation"), COUNTS, first, about),
        _field("ratio", say("Further ones"), RATIOS, ratio, further),
    ]


def _most(limit: int | None) -> str:
    return say("no limit") if limit is None else say("at most {limit}", limit=limit)


def _field(
    name: str, label: str, offered: tuple, limit: int | float | None, hint: str
) -> dict:
    numbers = {*offered, *(() if limit is None else (limit,))}
    choices: list[Any] = [f"{n:g}" for n in sorted(numbers)]
    return {
        "name": name,
        "label": label,
        "control": "select",
        "value": UNLIMITED if limit is None else f"{limit:g}",
        "options": (
            choices
            if name == "ratio"
            else [*choices, {"label": say(UNLIMITED), "value": UNLIMITED}]
        ),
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
