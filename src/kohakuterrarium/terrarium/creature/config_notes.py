"""What the configs of a team say and KT cannot use, as one list for a terminal."""

from collections.abc import Callable, Iterable
from typing import Any


def _all_notes(agent: Any) -> Iterable[str]:
    return getattr(agent, "config_notes", ())


def notes_of_team(
    creatures: Iterable[Any], notes_of: Callable[[Any], Iterable[str]] = _all_notes
) -> list[str]:
    """Each note once; one that not every creature has says whose config it is of.

    ``notes_of`` gives those of an agent.
    """
    creatures = list(creatures)
    told: list[str] = []
    whose: dict[str, list[str]] = {}
    for creature in creatures:
        told += getattr(creature, "recipe_notes", ())
        for note in notes_of(creature.agent):
            whose.setdefault(note, []).append(creature.name)
    for note, names in whose.items():
        if len(names) == len(creatures):
            told.append(note)
            continue
        for name in names:
            owner = f"creature {name!r}: "
            told.append(note if owner in note else owner + note)
    return list(dict.fromkeys(told))


__all__ = ["notes_of_team"]
