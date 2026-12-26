"""What a user is told of a node that still runs the former code of updated packages."""

from dataclasses import dataclass, field
from typing import Any


@dataclass
class OldCode:
    """``packages`` come into use when the creatures start again, which waits for
    ``losses``, rows of ``node.losses``, and with ``by_hand`` for the user in any
    case; ``at_next_start`` needs a start of KT itself."""

    packages: list[str] = field(default_factory=list)
    losses: list[dict[str, Any]] = field(default_factory=list)
    at_next_start: list[str] = field(default_factory=list)
    by_hand: bool = False

    def __bool__(self) -> bool:
        return bool(self.packages or self.at_next_start)


__all__ = ["OldCode"]
