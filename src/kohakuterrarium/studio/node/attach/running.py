"""What a user has open at the creatures of an engine: terminals and ``!`` lines."""

from collections import Counter
from typing import Any
from weakref import WeakKeyDictionary

# By engine, how many shells are open for each creature.
terminals: WeakKeyDictionary[Any, Counter[str]] = WeakKeyDictionary()
# By engine, then by id: ``creature_id`` and ``line`` of each line, also of ended ones.
lines: WeakKeyDictionary[Any, dict[str, Any]] = WeakKeyDictionary()


def open_terminals(engine: Any) -> list[str]:
    """The name of the creature of each open terminal, also of one where nothing runs."""
    names, known = _names(engine), terminals.get(engine, Counter())
    return [names[one] for one in known.elements() if one in names]


def running_lines(engine: Any) -> list[tuple[str, str]]:
    """The creature and the text of each line that still runs, or left something open."""
    names = _names(engine)
    return [
        (names[held.creature_id], held.line.text)
        for held in lines.get(engine, {}).values()
        if held.line.is_running and held.creature_id in names
    ]


def _names(engine: Any) -> dict[str, str]:
    return {one.creature_id: one.name for one in engine.list_creatures()}


__all__ = ["lines", "open_terminals", "running_lines", "terminals"]
