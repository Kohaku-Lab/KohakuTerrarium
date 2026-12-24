"""The line of creators that a recipe writes down."""

from collections.abc import Iterable
from typing import TYPE_CHECKING

from kohakuterrarium.errors import ConfigError

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.config import CreatureConfig


def generations_of(members: "Iterable[CreatureConfig]") -> dict[str, int]:
    """The generation of each member: 0 for a privileged one, 1 without a parent.

    A parent that is not among ``members`` counts as none. Raises ConfigError
    for a creature that would be its own ancestor.
    """
    known = {member.name: member for member in members}
    found: dict[str, int] = {}
    for name in known:
        line: list[str] = []
        while name in known and name not in found:
            if name in line:
                circle = " -> ".join([*line[line.index(name) :], name])
                raise ConfigError(f"`parent` leads in a circle: {circle}")
            line.append(name)
            name = known[name].parent
        above = found.get(name, 0)
        for one in reversed(line):
            member = known[one]
            above = 0 if member.is_privileged else member.generation or above + 1
            found[one] = above
    return found


__all__ = ["generations_of"]
