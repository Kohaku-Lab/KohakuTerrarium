"""What a user is told of a node that still runs the former code of updated packages."""

from dataclasses import dataclass, field
from typing import Any


@dataclass
class OldCode:
    """``packages`` come into use when the creatures start again, which waits for
    ``losses``, rows of ``node.losses``; ``at_next_start`` needs a start of KT itself.
    """

    packages: list[str] = field(default_factory=list)
    losses: list[dict[str, Any]] = field(default_factory=list)
    at_next_start: list[str] = field(default_factory=list)

    def __bool__(self) -> bool:
        return bool(self.packages or self.at_next_start)


__all__ = ["OldCode"]
